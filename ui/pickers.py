# -*- coding: utf-8 -*-
"""取点 / 框选截图工具。

- PointPicker: 全局热键(F8)取鼠标当前位置，换算为目标窗口客户区相对坐标
- RegionSelector: 在窗口截图上框选区域，用于制作找图模板
"""

import keyboard
import numpy as np
from PySide6.QtCore import Qt, QRect, QPoint, Signal
from PySide6.QtGui import QImage, QPixmap, QPainter, QPen, QColor
from PySide6.QtWidgets import QApplication, QDialog, QLabel, QVBoxLayout, QHBoxLayout, QPushButton

from core import window_manager as wm
from core import image_matcher


def ndarray_to_qpixmap(img_bgr: np.ndarray) -> QPixmap:
    h, w = img_bgr.shape[:2]
    rgb = img_bgr[:, :, ::-1].copy()
    qimg = QImage(rgb.data, w, h, w * 3, QImage.Format_RGB888)
    return QPixmap.fromImage(qimg.copy())


class PointPicker(QDialog):
    """取点对话框：移动鼠标到目标位置后按 F8 取点，Esc 取消。"""

    point_picked = Signal(int, int)  # 窗口客户区相对坐标

    def __init__(self, hwnd: int, parent=None):
        super().__init__(parent)
        self.hwnd = hwnd
        self.result_point: tuple[int, int] | None = None
        self.setWindowTitle("拾取坐标")
        self.setModal(True)
        layout = QVBoxLayout(self)
        layout.addWidget(QLabel(
            "1. 切换到目标窗口，把鼠标移到目标位置\n"
            "2. 按 F8 取点（坐标将换算为窗口相对坐标）\n"
            "3. 按 Esc 取消"
        ))
        self.info = QLabel("等待取点...")
        layout.addWidget(self.info)
        self.resize(360, 120)
        self._hook_f8 = keyboard.on_press_key("f8", lambda e: self._pick(), suppress=False)
        self._hook_esc = keyboard.on_press_key("esc", lambda e: self._cancel(), suppress=False)

    def _pick(self):
        sx, sy = wm.get_cursor_pos()
        try:
            cx, cy = wm.screen_to_client(self.hwnd, sx, sy)
        except Exception:
            cx, cy = sx, sy
        self.result_point = (cx, cy)
        # keyboard 回调在子线程，用信号回主线程
        self.point_picked.emit(cx, cy)

    def _cancel(self):
        self.point_picked.emit(-1, -1)

    def exec(self) -> tuple[int, int] | None:
        self.point_picked.connect(self._on_picked)
        super().exec()
        for hook in (self._hook_f8, self._hook_esc):
            try:
                keyboard.unhook(hook)
            except Exception:
                pass
        return self.result_point

    def _on_picked(self, x, y):
        if x >= 0:
            self.accept()
        else:
            self.reject()


class RegionSelector(QDialog):
    """在窗口截图上框选区域，返回裁剪后的 BGR 图像。

    适配高 DPI：显示位图按屏幕 DPR 生成并 1:1 物理渲染（无插值色差），
    超出屏幕时等比缩小；框选坐标换算回原图裁剪，模板始终保留原图像素。
    """

    def __init__(self, img_bgr: np.ndarray, parent=None):
        super().__init__(parent)
        self.img = img_bgr
        self.selected: np.ndarray | None = None
        self.setWindowTitle("框选模板区域（拖拽鼠标框选，松开后按 确定）")
        self.setModal(True)

        src = ndarray_to_qpixmap(img_bgr)
        img_w, img_h = src.width(), src.height()

        screen = None
        try:
            screen = self.screen() or QApplication.primaryScreen()
        except Exception:
            screen = QApplication.primaryScreen()
        dpr = screen.devicePixelRatio() if screen else 1.0
        avail = screen.availableGeometry() if screen else QRect(0, 0, 1600, 900)

        # 1:1 物理显示时的逻辑尺寸（最清晰）；超出屏幕可用区则等比缩小
        nat_w, nat_h = img_w / dpr, img_h / dpr
        max_w = int(avail.width() * 0.9)
        max_h = int(avail.height() * 0.85) - 48  # 预留按钮栏高度
        fit = min(1.0, max_w / max(nat_w, 1), max_h / max(nat_h, 1))
        disp_w = max(1, int(nat_w * fit))
        disp_h = max(1, int(nat_h * fit))

        disp = src.scaled(int(disp_w * dpr), int(disp_h * dpr),
                          Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
        disp.setDevicePixelRatio(dpr)

        self.label = _RubberLabel(disp, disp_w, disp_h)
        # 显示坐标 -> 原图坐标 的换算比例
        self._sx = img_w / disp_w
        self._sy = img_h / disp_h

        layout = QVBoxLayout(self)
        layout.setContentsMargins(4, 4, 4, 4)
        layout.addWidget(self.label)

        btns = QHBoxLayout()
        tip = QLabel(f"原图 {img_w}x{img_h}" + (f"（已缩放至 {int(fit * 100)}% 显示）" if fit < 1.0 else ""))
        ok = QPushButton("确定")
        cancel = QPushButton("取消")
        ok.setDefault(True)
        ok.clicked.connect(self._on_ok)
        cancel.clicked.connect(self.reject)
        btns.addWidget(tip)
        btns.addStretch(1)
        btns.addWidget(ok)
        btns.addWidget(cancel)
        layout.addLayout(btns)
        self.adjustSize()

    def _on_ok(self):
        rect = self.label.selected_rect()
        if rect is None or rect.width() < 2 or rect.height() < 2:
            self.reject()
            return
        ih, iw = self.img.shape[:2]
        x = max(0, min(int(rect.x() * self._sx), iw - 1))
        y = max(0, min(int(rect.y() * self._sy), ih - 1))
        w = max(1, min(int(rect.width() * self._sx), iw - x))
        h = max(1, min(int(rect.height() * self._sy), ih - y))
        self.selected = self.img[y:y + h, x:x + w].copy()
        self.accept()

    def exec(self) -> np.ndarray | None:
        super().exec()
        return self.selected


class _RubberLabel(QLabel):
    """支持拖拽框选的图片标签（工作于显示逻辑坐标）。"""

    def __init__(self, pixmap: QPixmap, width: int, height: int):
        super().__init__()
        self.base = pixmap
        self.setPixmap(pixmap)
        self.setFixedSize(width, height)
        self.origin = QPoint()
        self.current = QRect()
        self.selecting = False

    def selected_rect(self) -> QRect | None:
        return self.current.normalized() if not self.current.isNull() else None

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self.origin = e.position().toPoint()
            self.current = QRect(self.origin, self.origin)
            self.selecting = True

    def mouseMoveEvent(self, e):
        if self.selecting:
            self.current = QRect(self.origin, e.position().toPoint()).normalized()
            self._draw()

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.LeftButton:
            self.selecting = False
            self.current = self.current.normalized()
            self._draw()

    def _draw(self):
        pix = self.base.copy()
        painter = QPainter(pix)
        painter.setPen(QPen(QColor(255, 0, 0), 2))
        painter.drawRect(self.current.normalized())
        painter.end()
        self.setPixmap(pix)


def capture_template_from_window(hwnd: int, name_hint: str = "template",
                                 parent=None) -> str | None:
    """截取目标窗口 -> 用户框选 -> 保存模板图，返回模板路径。"""
    img = wm.capture_window(hwnd)
    if img is None:
        return None
    selector = RegionSelector(img, parent)
    region = selector.exec()
    if region is None:
        return None
    import time
    path = image_matcher.save_template(region, f"{name_hint}_{int(time.time())}")
    return path
