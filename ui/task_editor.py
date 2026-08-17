# -*- coding: utf-8 -*-
"""任务编辑器：任务属性 + 步骤列表编辑 + 步骤参数对话框。"""

import os

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor, QPixmap
from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QFormLayout, QLabel, QLineEdit,
    QPushButton, QComboBox, QSpinBox, QDoubleSpinBox, QCheckBox, QListWidget,
    QListWidgetItem, QMessageBox, QInputDialog, QGroupBox, QWidget, QFileDialog,
    QColorDialog,
)

from core import actions as A
from core import window_manager as wm
from core.database import Database
from .pickers import PointPicker, capture_template_from_window, ndarray_to_qpixmap
from core import image_matcher


# ---------------- 步骤参数对话框 ----------------

class StepDialog(QDialog):
    """按动作类型动态生成参数表单。结果保存在 self.params。"""

    def __init__(self, action_type: str, params: dict | None = None,
                 hwnd: int | None = None, parent=None):
        super().__init__(parent)
        self.action_type = action_type
        self.params: dict = dict(params or {})
        self.hwnd = hwnd
        self.setWindowTitle(f"编辑步骤 - {A.action_display_name(action_type)}")
        self.setModal(True)
        self.form = QFormLayout(self)
        self._build()
        btns = QHBoxLayout()
        ok = QPushButton("确定")
        cancel = QPushButton("取消")
        ok.clicked.connect(self.accept)
        cancel.clicked.connect(self.reject)
        btns.addStretch(1)
        btns.addWidget(ok)
        btns.addWidget(cancel)
        self.form.addRow(btns)

    # ---- 控件辅助 ----
    def _spin(self, key, default, minimum=-999999, maximum=999999):
        w = QSpinBox()
        w.setRange(minimum, maximum)
        w.setValue(int(self.params.get(key, default)))
        w.valueChanged.connect(lambda v: self.params.__setitem__(key, int(v)))
        self.params[key] = int(self.params.get(key, default))
        return w

    def _dspin(self, key, default, minimum=0.0, maximum=1.0):
        w = QDoubleSpinBox()
        w.setRange(minimum, maximum)
        w.setSingleStep(0.05)
        w.setValue(float(self.params.get(key, default)))
        w.valueChanged.connect(lambda v: self.params.__setitem__(key, float(v)))
        self.params[key] = float(self.params.get(key, default))
        return w

    def _text(self, key, default=""):
        w = QLineEdit(str(self.params.get(key, default)))
        w.textChanged.connect(lambda t: self.params.__setitem__(key, t))
        self.params[key] = str(self.params.get(key, default))
        return w

    def _combo(self, key, items, default=None):
        w = QComboBox()
        w.addItems(items)
        cur = self.params.get(key, default or items[0])
        w.setCurrentText(str(cur))
        w.currentTextChanged.connect(lambda t: self.params.__setitem__(key, t))
        self.params[key] = str(cur)
        return w

    def _check(self, key, default=True):
        w = QCheckBox()
        w.setChecked(bool(self.params.get(key, default)))
        w.toggled.connect(lambda v: self.params.__setitem__(key, bool(v)))
        self.params[key] = bool(self.params.get(key, default))
        return w

    _ON_FAIL_LABELS = {"stop": "停止任务", "continue": "忽略并继续", "retry": "重试本步"}

    def _fail_policy_rows(self):
        """失败策略：停止 / 继续 / 重试 N 次。"""
        labels = list(self._ON_FAIL_LABELS.values())
        keys = list(self._ON_FAIL_LABELS.keys())
        combo = QComboBox()
        combo.addItems(labels)
        cur = self.params.get("on_fail", "continue")
        combo.setCurrentIndex(keys.index(cur) if cur in keys else 0)
        combo.currentIndexChanged.connect(
            lambda i: self.params.__setitem__("on_fail", keys[i]))
        self.params["on_fail"] = cur if cur in keys else "continue"
        self.form.addRow("失败处理", combo)
        self.form.addRow("重试次数", self._spin("retry_count", 3, 0, 100))

    def _point_row(self, x_key="x", y_key="y"):
        box = QWidget()
        lay = QHBoxLayout(box)
        lay.setContentsMargins(0, 0, 0, 0)
        xw = self._spin(x_key, self.params.get(x_key, 0))
        yw = self._spin(y_key, self.params.get(y_key, 0))
        pick = QPushButton("拾取(F8)")
        pick.clicked.connect(lambda: self._pick_point(x_key, y_key))
        lay.addWidget(QLabel("X"))
        lay.addWidget(xw)
        lay.addWidget(QLabel("Y"))
        lay.addWidget(yw)
        lay.addWidget(pick)
        return box

    def _pick_point(self, x_key, y_key):
        if not self.hwnd:
            QMessageBox.warning(self, "提示", "请先在任务中选择目标窗口")
            return
        picker = PointPicker(self.hwnd, self)
        pt = picker.exec()
        if pt:
            self.params[x_key], self.params[y_key] = pt
            # 重新打开以刷新显示
            self.accept()

    def _template_row(self, key="template"):
        box = QWidget()
        lay = QHBoxLayout(box)
        lay.setContentsMargins(0, 0, 0, 0)
        path_edit = QLineEdit(self.params.get(key, ""))
        path_edit.setPlaceholderText("模板图片路径")
        path_edit.textChanged.connect(lambda t: self.params.__setitem__(key, t))
        self.params[key] = self.params.get(key, "")
        cap = QPushButton("从窗口截取")
        cap.clicked.connect(lambda: self._capture_template(path_edit))
        browse = QPushButton("浏览")
        browse.clicked.connect(lambda: self._browse_template(path_edit))
        preview = QPushButton("预览")
        preview.clicked.connect(lambda: self._preview_template(path_edit.text()))
        lay.addWidget(path_edit, 1)
        lay.addWidget(cap)
        lay.addWidget(browse)
        lay.addWidget(preview)
        return box

    def _capture_template(self, path_edit: QLineEdit):
        if not self.hwnd:
            QMessageBox.warning(self, "提示", "请先在任务中选择目标窗口")
            return
        path = capture_template_from_window(self.hwnd, "tpl", self)
        if path:
            path_edit.setText(path)

    def _browse_template(self, path_edit: QLineEdit):
        path, _ = QFileDialog.getOpenFileName(
            self, "选择模板图片", image_matcher.ensure_template_dir(), "图片 (*.png *.jpg *.bmp)")
        if path:
            path_edit.setText(path)

    def _preview_template(self, path: str):
        img = image_matcher.load_template(path)
        if img is None:
            QMessageBox.warning(self, "提示", "模板图片不存在")
            return
        dlg = QDialog(self)
        dlg.setWindowTitle(os.path.basename(path))
        lay = QVBoxLayout(dlg)
        lbl = QLabel()
        lbl.setPixmap(ndarray_to_qpixmap(img))
        lay.addWidget(lbl)
        dlg.exec()

    def _wait_row(self, timeout_default=5000):
        """'等待出现'开关 + 超时行联动：取消勾选表示只识别一次，找不到立即按失败策略处理。"""
        timeout_lbl = QLabel("超时(ms)")
        timeout_w = self._spin("timeout_ms", timeout_default, 100, 600000)
        self.form.addRow(timeout_lbl, timeout_w)
        wait_w = self._check("wait", False)
        self.form.addRow("等待出现", wait_w)
        hint = QLabel("勾选：超时时间内等待目标出现；不勾选：只识别一次，找不到立即跳过")
        self.form.addRow(hint)

        def _toggle(v):
            timeout_w.setVisible(v)
            timeout_lbl.setVisible(v)
        wait_w.toggled.connect(_toggle)
        _toggle(wait_w.isChecked())

    def _color_row(self, key="color", default="#FF0000"):
        """颜色输入行：hex 输入框 + 色块预览 + 拾色器 + 从窗口取色。"""
        box = QWidget()
        lay = QHBoxLayout(box)
        lay.setContentsMargins(0, 0, 0, 0)
        edit = QLineEdit(str(self.params.get(key, default)))
        edit.setFixedWidth(84)
        edit.setPlaceholderText("#FF0000")
        swatch = QLabel()
        swatch.setFixedSize(22, 22)
        choose_btn = QPushButton("选择")
        pick_btn = QPushButton("从窗口取色")

        def refresh():
            c = edit.text().strip()
            if c and not c.startswith("#"):
                c = "#" + c
            swatch.setStyleSheet(f"background:{c};border:1px solid #888;")
            self.params[key] = c.upper()

        def choose():
            c = QColorDialog.getColor(QColor(edit.text().strip()), self, "选择颜色")
            if c.isValid():
                edit.setText(c.name().upper())

        edit.textChanged.connect(refresh)
        choose_btn.clicked.connect(choose)
        pick_btn.clicked.connect(lambda: self._pick_color_from_window(edit))
        lay.addWidget(edit)
        lay.addWidget(swatch)
        lay.addWidget(choose_btn)
        lay.addWidget(pick_btn)
        lay.addStretch(1)
        refresh()
        return box

    def _pick_color_from_window(self, edit: QLineEdit):
        """F8 在目标窗口取一个点，读取该像素颜色填入颜色框。"""
        if not self.hwnd:
            QMessageBox.warning(self, "提示", "请先在任务中选择目标窗口")
            return
        pt = PointPicker(self.hwnd, self).exec()
        if not pt:
            return
        img = wm.capture_window(self.hwnd)
        if img is None:
            QMessageBox.warning(self, "提示", "窗口截图失败（窗口可能已最小化）")
            return
        x, y = pt
        if 0 <= y < img.shape[0] and 0 <= x < img.shape[1]:
            b, g, r = (int(v) for v in img[y, x][:3])
            edit.setText(f"#{r:02X}{g:02X}{b:02X}")

    # ---- 前置条件 ----
    _COND_LABELS = {"none": "无条件", "image": "识别到图片", "no_image": "识别不到图片",
                    "text": "识别到文字", "no_text": "识别不到文字",
                    "color": "识别到颜色", "no_color": "识别不到颜色"}
    _COND_UNMET_LABELS = {"skip": "跳过本步", "stop": "停止任务"}

    def _condition_rows(self):
        """前置条件：执行本步前判断图片/文字是否出现，不满足可跳过或停止。"""
        keys = list(self._COND_LABELS.keys())
        combo = QComboBox()
        combo.addItems(list(self._COND_LABELS.values()))
        cur = self.params.get("cond_type", "none")
        if cur not in keys:
            cur = "none"
        combo.setCurrentIndex(keys.index(cur))
        self.params["cond_type"] = cur

        self.form.addRow(QLabel("—— 前置条件（执行本步前判断）——"))
        self.form.addRow("条件", combo)

        # 图片条件参数
        tpl_lbl = QLabel("条件模板图")
        tpl_row = self._template_row("cond_template")
        self.form.addRow(tpl_lbl, tpl_row)
        thr_lbl = QLabel("条件相似度")
        thr_w = self._dspin("cond_threshold", 0.8, 0.3, 1.0)
        self.form.addRow(thr_lbl, thr_w)

        # 文字条件参数
        text_lbl = QLabel("条件文字")
        text_w = self._text("cond_text", "")
        self.form.addRow(text_lbl, text_w)
        match_lbl = QLabel("匹配方式")
        match_w = self._combo("cond_match", ["contains", "exact"])
        self.form.addRow(match_lbl, match_w)

        # 颜色条件参数
        color_lbl = QLabel("条件颜色")
        color_row = self._color_row("cond_color")
        self.form.addRow(color_lbl, color_row)
        ctol_lbl = QLabel("颜色容差")
        ctol_w = self._spin("cond_color_tol", 30, 0, 441)
        self.form.addRow(ctol_lbl, ctol_w)

        # 通用条件参数
        wait_lbl = QLabel("等待满足(ms)")
        wait_w = self._spin("cond_wait_ms", 0, 0, 600000)
        self.form.addRow(wait_lbl, wait_w)
        unmet_lbl = QLabel("不满足时")
        ukeys = list(self._COND_UNMET_LABELS.keys())
        unmet = QComboBox()
        unmet.addItems(list(self._COND_UNMET_LABELS.values()))
        ucur = self.params.get("cond_on_unmet", "skip")
        if ucur not in ukeys:
            ucur = "skip"
        unmet.setCurrentIndex(ukeys.index(ucur))
        self.params["cond_on_unmet"] = ucur
        unmet.currentIndexChanged.connect(
            lambda i: self.params.__setitem__("cond_on_unmet", ukeys[i]))
        self.form.addRow(unmet_lbl, unmet)

        def _refresh(idx):
            ct = keys[idx]
            self.params["cond_type"] = ct
            is_img = ct in ("image", "no_image")
            is_txt = ct in ("text", "no_text")
            is_clr = ct in ("color", "no_color")
            is_any = is_img or is_txt or is_clr
            for w in (tpl_row, thr_w, tpl_lbl, thr_lbl):
                w.setVisible(is_img)
            for w in (text_w, match_w, text_lbl, match_lbl):
                w.setVisible(is_txt)
            for w in (color_row, ctol_w, color_lbl, ctol_lbl):
                w.setVisible(is_clr)
            for w in (wait_w, unmet, wait_lbl, unmet_lbl):
                w.setVisible(is_any)

        combo.currentIndexChanged.connect(_refresh)
        _refresh(combo.currentIndex())

    # ---- 按类型构建表单 ----
    def _build(self):
        t = self.action_type
        if t != A.COMMENT:  # 注释步骤的 text 本身就是备注，不重复添加
            self.form.addRow("备注", self._text("note", ""))
        if t in (A.CLICK, A.DOUBLE_CLICK):
            self.form.addRow("坐标", self._point_row())
            self.form.addRow("按键", self._combo("button", ["left", "right", "middle"]))
        elif t == A.MULTI_CLICK:
            self.form.addRow("坐标", self._point_row())
            self.form.addRow("按键", self._combo("button", ["left", "right", "middle"]))
            self.form.addRow("次数", self._spin("count", 10, 1, 100000))
            self.form.addRow("间隔(ms)", self._spin("interval_ms", 50, 1, 60000))
        elif t == A.MOVE:
            self.form.addRow("坐标", self._point_row())
        elif t == A.DRAG:
            self.form.addRow("起点", self._point_row("x1", "y1"))
            self.form.addRow("终点", self._point_row("x2", "y2"))
            self.form.addRow("时长(ms)", self._spin("duration_ms", 300, 10, 60000))
        elif t == A.SCROLL:
            self.form.addRow("坐标", self._point_row())
            self.form.addRow("滚动量", self._spin("delta", -120, -12000, 12000))
            self.form.addRow(QLabel("正数向上，负数向下，120=一格"))
        elif t == A.KEY_PRESS:
            self.form.addRow("按键", self._text("key", ""))
            self.form.addRow(QLabel("如: a / enter / f5 / ctrl+c / ctrl+shift+s"))
        elif t == A.INPUT_TEXT:
            self.form.addRow("文本", self._text("text", ""))
            self.form.addRow("字间隔(ms)", self._spin("interval_ms", 20, 0, 5000))
        elif t == A.WAIT:
            self.form.addRow("等待(ms)", self._spin("ms", 1000, 0, 3600000))
            self.form.addRow("随机加(ms)", self._spin("random_ms", 0, 0, 600000))
        elif t == A.IMAGE_CLICK:
            self.form.addRow("模板图", self._template_row())
            self.form.addRow("相似度", self._dspin("threshold", 0.8, 0.3, 1.0))
            self._wait_row(5000)
            self.form.addRow("找到后点击", self._check("click", True))
            self.form.addRow("按键", self._combo("button", ["left", "right", "middle"]))
            self.form.addRow("偏移X", self._spin("offset_x", 0))
            self.form.addRow("偏移Y", self._spin("offset_y", 0))
            self._fail_policy_rows()
        elif t == A.OCR_CLICK:
            self.form.addRow("目标文字", self._text("text", ""))
            self.form.addRow("匹配方式", self._combo("match_mode", ["contains", "exact"]))
            self._wait_row(5000)
            self.form.addRow("找到后点击", self._check("click", True))
            self.form.addRow("按键", self._combo("button", ["left", "right", "middle"]))
            self.form.addRow("偏移X", self._spin("offset_x", 0))
            self.form.addRow("偏移Y", self._spin("offset_y", 0))
            self._fail_policy_rows()
        elif t == A.COLOR_CLICK:
            self.form.addRow("目标颜色", self._color_row())
            self.form.addRow("颜色容差", self._spin("tolerance", 30, 0, 441))
            self.form.addRow("最小色块(px)", self._spin("min_area", 8, 1, 1000000))
            self._wait_row(5000)
            self.form.addRow("找到后点击", self._check("click", True))
            self.form.addRow("按键", self._combo("button", ["left", "right", "middle"]))
            self.form.addRow("偏移X", self._spin("offset_x", 0))
            self.form.addRow("偏移Y", self._spin("offset_y", 0))
            self._fail_policy_rows()
        elif t == A.WAIT_IMAGE:
            self.form.addRow("模板图", self._template_row())
            self.form.addRow("相似度", self._dspin("threshold", 0.8, 0.3, 1.0))
            self.form.addRow("超时(ms)", self._spin("timeout_ms", 10000, 100, 3600000))
            self.form.addRow("等待消失", self._check("disappear", False))
            self._fail_policy_rows()
        elif t == A.WAIT_TEXT:
            self.form.addRow("目标文字", self._text("text", ""))
            self.form.addRow("匹配方式", self._combo("match_mode", ["contains", "exact"]))
            self.form.addRow("超时(ms)", self._spin("timeout_ms", 10000, 100, 3600000))
            self.form.addRow("等待消失", self._check("disappear", False))
            self._fail_policy_rows()
        elif t == A.LOOP_START:
            self.form.addRow("次数(-1无限)", self._spin("count", 1, -1, 1000000))
        elif t == A.COMMENT:
            self.form.addRow("备注", self._text("text", ""))
        # loop_end / stop_task 无参数
        # 循环开始/结束由调度器直接处理，不适用间隔与前置条件；其余动作统一追加
        if t not in (A.LOOP_START, A.LOOP_END):
            self.form.addRow("执行前等待(ms)", self._spin("delay_ms", 0, 0, 3600000))
            self._condition_rows()


def step_summary(step: dict) -> str:
    """步骤列表里的摘要文字。"""
    t = step["action_type"]
    p = step.get("params") or {}
    name = A.action_display_name(t)
    if t in (A.CLICK, A.DOUBLE_CLICK, A.MULTI_CLICK):
        extra = f"({p.get('x')}, {p.get('y')})"
        if t == A.MULTI_CLICK:
            extra += f" x{p.get('count', 10)}"
    elif t in (A.MOVE, A.SCROLL):
        extra = f"({p.get('x')}, {p.get('y')})"
    elif t == A.DRAG:
        extra = f"({p.get('x1')},{p.get('y1')})->({p.get('x2')},{p.get('y2')})"
    elif t == A.KEY_PRESS:
        extra = p.get("key", "")
    elif t in (A.INPUT_TEXT, A.COMMENT):
        extra = p.get("text", "")
    elif t == A.WAIT:
        extra = f"{p.get('ms', 0)}ms"
    elif t in (A.IMAGE_CLICK, A.WAIT_IMAGE):
        extra = os.path.basename(p.get("template", ""))
    elif t in (A.OCR_CLICK, A.WAIT_TEXT):
        extra = f"「{p.get('text', '')}」"
    elif t == A.COLOR_CLICK:
        extra = p.get("color", "")
    elif t == A.LOOP_START:
        extra = f"x{p.get('count', 1)}"
    else:
        extra = ""
    if t in (A.IMAGE_CLICK, A.OCR_CLICK, A.COLOR_CLICK) and not bool(p.get("wait", False)):
        extra = f"{extra} [即时]"
    cond = p.get("cond_type", "none")
    if cond != "none":
        clabel = {"image": "有图", "no_image": "无图",
                  "text": "有字", "no_text": "无字",
                  "color": "有色", "no_color": "无色"}.get(cond, cond)
        if "image" in cond:
            ctarget = os.path.basename(p.get("cond_template", ""))
        elif "color" in cond:
            ctarget = p.get("cond_color", "")
        else:
            ctarget = f"「{p.get('cond_text', '')}」"
        extra = f"{extra} [若{clabel}{ctarget}]"
    delay = int(p.get("delay_ms", 0) or 0)
    if delay > 0:
        extra = f"{extra} [+{delay}ms]"
    note = str(p.get("note", "")).strip()
    if note:
        extra = f"{extra} 〔{note}〕"
    return f"{name} {extra}".strip()


# ---------------- 任务编辑对话框 ----------------

class TaskEditorDialog(QDialog):
    """编辑任务：基本信息 + 步骤序列。"""

    saved = Signal(int)

    def __init__(self, db: Database, task_id: int | None = None, parent=None):
        super().__init__(parent)
        self.db = db
        self.task_id = task_id
        self.hwnd: int | None = None
        self.windows: list = []
        self.setWindowTitle("任务编辑器")
        self.resize(760, 620)

        root = QVBoxLayout(self)
        root.addWidget(self._build_info_group())
        root.addWidget(self._build_steps_group(), 1)
        root.addLayout(self._build_bottom())

        if task_id:
            self._load(task_id)
        self._refresh_windows()

    # ---- 基本信息 ----
    def _build_info_group(self) -> QGroupBox:
        group = QGroupBox("基本信息")
        form = QFormLayout(group)
        self.name_edit = QLineEdit()
        self.desc_edit = QLineEdit()
        form.addRow("任务名称", self.name_edit)
        form.addRow("描述", self.desc_edit)

        win_row = QWidget()
        win_lay = QHBoxLayout(win_row)
        win_lay.setContentsMargins(0, 0, 0, 0)
        self.window_combo = QComboBox()
        self.window_combo.currentIndexChanged.connect(self._on_window_changed)
        refresh = QPushButton("刷新窗口列表")
        refresh.clicked.connect(self._refresh_windows)
        win_lay.addWidget(self.window_combo, 1)
        win_lay.addWidget(refresh)
        form.addRow("目标窗口(进程)", win_row)

        opt_row = QWidget()
        opt_lay = QHBoxLayout(opt_row)
        opt_lay.setContentsMargins(0, 0, 0, 0)
        self.repeat_spin = QSpinBox()
        self.repeat_spin.setRange(-1, 1000000)
        self.repeat_spin.setValue(1)
        self.interval_spin = QSpinBox()
        self.interval_spin.setRange(0, 600000)
        self.interval_spin.setValue(0)
        opt_lay.addWidget(QLabel("循环次数(-1无限)"))
        opt_lay.addWidget(self.repeat_spin)
        opt_lay.addSpacing(16)
        opt_lay.addWidget(QLabel("全局步骤间隔(ms)"))
        opt_lay.addWidget(self.interval_spin)
        opt_lay.addStretch(1)
        form.addRow(opt_row)
        return group

    def _refresh_windows(self):
        self.windows = wm.list_windows()
        self.window_combo.blockSignals(True)
        self.window_combo.clear()
        for w in self.windows:
            self.window_combo.addItem(w.label, w)
        self.window_combo.blockSignals(False)
        # 恢复选中
        if self.task_id:
            task = self.db.get_task(self.task_id)
            if task:
                self._select_window(task.get("target_process", ""), task.get("target_title", ""))
        self._on_window_changed(self.window_combo.currentIndex())

    def _select_window(self, process: str, title: str):
        for i, w in enumerate(self.windows):
            if w.process_name == process and w.title == title:
                self.window_combo.setCurrentIndex(i)
                return

    def _on_window_changed(self, idx: int):
        w = self.window_combo.itemData(idx)
        self.hwnd = w.hwnd if w else None

    # ---- 步骤列表 ----
    def _build_steps_group(self) -> QGroupBox:
        group = QGroupBox("步骤列表")
        lay = QVBoxLayout(group)
        self.step_list = QListWidget()
        self.step_list.itemDoubleClicked.connect(lambda _i: self._edit_step())
        lay.addWidget(self.step_list, 1)

        btns = QHBoxLayout()
        for text, fn in [
            ("添加步骤", self._add_step), ("编辑", self._edit_step),
            ("删除", self._delete_step), ("上移", lambda: self._move_step(-1)),
            ("下移", lambda: self._move_step(1)),
        ]:
            b = QPushButton(text)
            b.clicked.connect(fn)
            btns.addWidget(b)
        btns.addStretch(1)
        lay.addLayout(btns)
        return group

    def _require_task(self) -> bool:
        if self.task_id:
            return True
        name = self.name_edit.text().strip()
        if not name:
            QMessageBox.warning(self, "提示", "请先填写任务名称")
            return False
        self._save_info()
        return True

    def _add_step(self):
        if not self._require_task():
            return
        items = [f"{A.action_display_name(t)} ({t})" for t in A.ACTION_CHOICES]
        item, ok = QInputDialog.getItem(self, "添加步骤", "选择动作类型:", items, 0, False)
        if not ok:
            return
        action_type = A.ACTION_CHOICES[items.index(item)]
        dlg = StepDialog(action_type, {}, self.hwnd, self)
        if dlg.exec():
            self.db.add_step(self.task_id, action_type, dlg.params)
            self._reload_steps()

    def _edit_step(self):
        row = self.step_list.currentRow()
        if row < 0 or not self.task_id:
            return
        steps = self.db.list_steps(self.task_id)
        step = steps[row]
        dlg = StepDialog(step["action_type"], step.get("params"), self.hwnd, self)
        if dlg.exec():
            self.db.update_step(step["id"], params=dlg.params)
            self._reload_steps()

    def _delete_step(self):
        row = self.step_list.currentRow()
        if row < 0 or not self.task_id:
            return
        steps = self.db.list_steps(self.task_id)
        self.db.delete_step(steps[row]["id"])
        self._reload_steps()

    def _move_step(self, direction: int):
        row = self.step_list.currentRow()
        if row < 0 or not self.task_id:
            return
        steps = self.db.list_steps(self.task_id)
        self.db.move_step(steps[row]["id"], direction)
        self._reload_steps()
        self.step_list.setCurrentRow(max(0, min(row + direction, self.step_list.count() - 1)))

    def _reload_steps(self):
        self.step_list.clear()
        if not self.task_id:
            return
        for i, s in enumerate(self.db.list_steps(self.task_id)):
            self.step_list.addItem(QListWidgetItem(f"{i + 1}. {step_summary(s)}"))

    # ---- 底部保存 ----
    def _build_bottom(self) -> QHBoxLayout:
        lay = QHBoxLayout()
        save = QPushButton("保存任务")
        save.clicked.connect(self._on_save)
        close = QPushButton("关闭")
        close.clicked.connect(self.reject)
        lay.addStretch(1)
        lay.addWidget(save)
        lay.addWidget(close)
        return lay

    def _save_info(self) -> bool:
        name = self.name_edit.text().strip()
        if not name:
            return False
        w = self.window_combo.currentData()
        fields = dict(
            name=name,
            description=self.desc_edit.text().strip(),
            target_process=w.process_name if w else "",
            target_title=w.title if w else "",
            repeat_count=self.repeat_spin.value(),
            step_interval_ms=self.interval_spin.value(),
        )
        if self.task_id:
            self.db.update_task(self.task_id, **fields)
        else:
            self.task_id = self.db.create_task(name, fields["description"])
            self.db.update_task(self.task_id, **fields)
        return True

    def _on_save(self):
        if not self._save_info():
            QMessageBox.warning(self, "提示", "请填写任务名称")
            return
        self.saved.emit(self.task_id)
        self.accept()

    def _load(self, task_id: int):
        task = self.db.get_task(task_id)
        if not task:
            return
        self.name_edit.setText(task.get("name", ""))
        self.desc_edit.setText(task.get("description", ""))
        self.repeat_spin.setValue(int(task.get("repeat_count", 1)))
        self.interval_spin.setValue(int(task.get("step_interval_ms", 0)))
        self._reload_steps()
