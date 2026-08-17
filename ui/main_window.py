# -*- coding: utf-8 -*-
"""主窗口：任务列表 + 运行控制 + 实时日志 + 全局停止热键(F12)。"""

import keyboard
from PySide6.QtCore import QObject, Signal, Qt
from PySide6.QtGui import QColor, QFont, QTextCursor
from PySide6.QtWidgets import (
    QMainWindow, QWidget, QHBoxLayout, QVBoxLayout, QListWidget, QListWidgetItem,
    QPushButton, QPlainTextEdit, QLabel, QMessageBox, QSplitter, QInputDialog,
)

from core.database import Database
from core.executor import TaskExecutor
from .task_editor import TaskEditorDialog
from .theme import LOG_LEVEL_COLORS, RUNNING_MARK_COLOR, MONO_FONT_STACK, COLORS

_LEVEL_COLORS = LOG_LEVEL_COLORS


class _Bridge(QObject):
    """跨线程信号桥：executor 线程 -> UI 主线程。"""
    log = Signal(str, str)
    finished = Signal(bool, str)
    hotkey_stop = Signal()


class MainWindow(QMainWindow):
    def __init__(self, db: Database):
        super().__init__()
        self.db = db
        self.executor: TaskExecutor | None = None
        self._running_tid: int | None = None
        self.bridge = _Bridge()
        self.bridge.log.connect(self._append_log)
        self.bridge.finished.connect(self._on_finished)
        self.bridge.hotkey_stop.connect(self.stop_task)

        self.setWindowTitle("通用自动化工具")
        self.resize(1000, 640)
        self._build_ui()
        self._reload_tasks()
        self._register_hotkey()

    # ---------------- UI ----------------
    def _build_ui(self):
        splitter = QSplitter(Qt.Horizontal)

        left = QWidget()
        left_lay = QVBoxLayout(left)
        left_lay.addWidget(QLabel("任务列表"))
        self.task_list = QListWidget()
        self.task_list.itemDoubleClicked.connect(lambda _i: self.edit_task())
        left_lay.addWidget(self.task_list, 1)

        btns = QVBoxLayout()
        for text, fn in [
            ("新建任务", self.new_task), ("编辑任务", self.edit_task),
            ("复制任务", self.duplicate_task), ("删除任务", self.delete_task),
            ("▶ 运行", self.run_task), ("■ 停止 (F12)", self.stop_task),
        ]:
            b = QPushButton(text)
            b.clicked.connect(fn)
            btns.addWidget(b)
            if text.startswith("▶"):
                self.run_btn = b
                b.setObjectName("runBtn")
            elif text.startswith("■"):
                self.stop_btn = b
                b.setObjectName("stopBtn")
                b.setEnabled(False)
        btns.addStretch(1)
        left_lay.addLayout(btns)

        right = QWidget()
        right_lay = QVBoxLayout(right)
        right_lay.addWidget(QLabel("运行日志"))
        self.log_view = QPlainTextEdit()
        self.log_view.setReadOnly(True)
        self.log_view.setStyleSheet(
            f"QPlainTextEdit{{background:#0B1120;color:{COLORS['info']};"
            f"font-family:{MONO_FONT_STACK};border:1px solid {COLORS['border']};"
            "border-radius:8px;padding:6px;}")
        right_lay.addWidget(self.log_view, 1)
        clear = QPushButton("清空日志")
        clear.clicked.connect(self.log_view.clear)
        right_lay.addWidget(clear)

        splitter.addWidget(left)
        splitter.addWidget(right)
        splitter.setStretchFactor(0, 2)
        splitter.setStretchFactor(1, 3)
        self.setCentralWidget(splitter)
        self.statusBar().showMessage("就绪")

    # ---------------- 任务管理 ----------------
    def _reload_tasks(self, select_id: int | None = None):
        """重建任务列表。默认保留当前选中；select_id 指定后改选指定任务。"""
        prev_id = select_id if select_id is not None else self._current_task_id()
        self.task_list.clear()
        select_row = -1
        for i, t in enumerate(self.db.list_tasks()):
            item = QListWidgetItem(f"{t['name']}  [{t.get('target_process') or '未绑定窗口'}]")
            item.setData(Qt.UserRole, t["id"])
            self.task_list.addItem(item)
            if prev_id is not None and t["id"] == prev_id:
                select_row = i
        if select_row >= 0:
            self.task_list.setCurrentRow(select_row)
        if self._running_tid is not None:
            self._mark_running(self._running_tid)

    def _mark_running(self, tid: int | None):
        """给运行中的任务加 ▶ 标记（加粗绿色）；tid=None 时清除所有标记。"""
        for i in range(self.task_list.count()):
            item = self.task_list.item(i)
            text = item.text()
            if text.startswith("▶ "):
                text = text[2:]
            is_running = tid is not None and item.data(Qt.UserRole) == tid
            item.setText(("▶ " if is_running else "") + text)
            font = QFont(item.font())
            font.setBold(is_running)
            item.setFont(font)
            if is_running:
                item.setForeground(QColor(RUNNING_MARK_COLOR))
            else:
                item.setData(Qt.ForegroundRole, None)

    def _current_task_id(self) -> int | None:
        item = self.task_list.currentItem()
        return item.data(Qt.UserRole) if item else None

    def new_task(self):
        dlg = TaskEditorDialog(self.db, None, self)
        dlg.saved.connect(lambda _id: self._reload_tasks(select_id=_id))
        dlg.exec()

    def edit_task(self):
        tid = self._current_task_id()
        if not tid:
            QMessageBox.information(self, "提示", "请先选择一个任务")
            return
        dlg = TaskEditorDialog(self.db, tid, self)
        dlg.saved.connect(lambda _id: self._reload_tasks(select_id=_id))
        dlg.exec()

    def duplicate_task(self):
        tid = self._current_task_id()
        if not tid:
            return
        task = self.db.get_task(tid)
        new_id = self.db.create_task(task["name"] + " - 副本", task.get("description", ""))
        self.db.update_task(
            new_id,
            target_process=task.get("target_process", ""),
            target_title=task.get("target_title", ""),
            repeat_count=task.get("repeat_count", 1),
            step_interval_ms=task.get("step_interval_ms", 0),
        )
        for s in self.db.list_steps(tid):
            self.db.add_step(new_id, s["action_type"], s.get("params") or {}, s["step_order"])
        self._reload_tasks(select_id=new_id)

    def delete_task(self):
        tid = self._current_task_id()
        if not tid:
            return
        if QMessageBox.question(self, "确认", "确定删除该任务及其所有步骤？") == QMessageBox.Yes:
            self.db.delete_task(tid)
            self._reload_tasks()

    # ---------------- 运行控制 ----------------
    def run_task(self):
        if self.executor and self.executor.is_alive():
            QMessageBox.information(self, "提示", "已有任务正在运行，请先停止")
            return
        tid = self._current_task_id()
        if not tid:
            QMessageBox.information(self, "提示", "请先选择一个任务")
            return
        task = self.db.get_task(tid)
        steps = self.db.list_steps(tid)
        if not steps:
            QMessageBox.warning(self, "提示", "该任务没有步骤，请先编辑")
            return
        self.log_view.clear()
        self.executor = TaskExecutor(
            task, steps,
            log_callback=lambda lvl, msg: self.bridge.log.emit(lvl, msg),
            finish_callback=lambda ok, msg: self.bridge.finished.emit(ok, msg),
        )
        self.executor.start()
        self._running_tid = tid
        self._mark_running(tid)
        self.run_btn.setEnabled(False)
        self.stop_btn.setEnabled(True)
        self.statusBar().showMessage(f"运行中: {task['name']}  （按 F12 停止）")

    def stop_task(self):
        if self.executor and self.executor.is_alive():
            self.executor.stop()
            self.statusBar().showMessage("正在停止...")

    def _on_finished(self, ok: bool, msg: str):
        self._running_tid = None
        self._mark_running(None)
        self.run_btn.setEnabled(True)
        self.stop_btn.setEnabled(False)
        self.statusBar().showMessage(msg)

    def _append_log(self, level: str, msg: str):
        color = _LEVEL_COLORS.get(level, "#dddddd")
        self.log_view.appendHtml(f'<span style="color:{color}">{msg}</span>')
        self.log_view.moveCursor(QTextCursor.End)

    # ---------------- 全局热键 ----------------
    def _register_hotkey(self):
        try:
            keyboard.on_press_key("f12", lambda e: self.bridge.hotkey_stop.emit(), suppress=False)
        except Exception:
            pass

    def closeEvent(self, event):
        if self.executor and self.executor.is_alive():
            self.executor.stop()
            self.executor.join(timeout=2)
        try:
            keyboard.unhook_all()
        except Exception:
            pass
        super().closeEvent(event)
