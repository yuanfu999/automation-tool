# -*- coding: utf-8 -*-
"""全局界面主题（深色）。

设计依据：ui-ux-pro-max 设计系统 "Night Indigo + Dream Violet" 配色方案——
深藏青底(#0F172A) + 靖蓝(#6366F1)/紫罗兰(#7C3AED) 强调，Linear/Vercel 风格，
字体 Fira Sans/Fira Code（缺失时优雅回退到 Segoe UI / Cascadia Code / Consolas）。
遵循无障碍：正文对比度 ≥4.5:1、交互元素可见 hover、键盘可见焦点环、控件间距≥8px。

用法：在 QApplication 创建后调用 apply_theme(app)。
"""

import os

import PySide6
from PySide6.QtCore import Qt, QPointF, QTranslator
from PySide6.QtGui import (
    QFont, QColor, QIcon, QPixmap, QPainter, QPainterPath, QPolygonF, QLinearGradient,
    QImage, QPen,
)
from PySide6.QtWidgets import QApplication, QStyleFactory

# ---------------- 设计令牌（供代码内取色，如日志/运行标记） ----------------
COLORS = {
    "bg":         "#0F172A",   # 窗口底（深藏青）
    "surface":    "#192134",   # 面板/分组
    "elevated":   "#1E2740",   # 输入框/列表底
    "border":     "#2B3550",   # 常规边框（靖蓝调）
    "border_soft":"#232C42",   # 更弱的分隔
    "text":       "#F1F5F9",   # 正文
    "text_muted": "#94A3B8",   # 次要文字
    "accent":     "#6366F1",   # 强调/靖蓝 (indigo-500)
    "accent_hi":  "#818CF8",   # 强调 hover (indigo-400)
    "accent_lo":  "#4F46E5",   # 强调 pressed (indigo-600)
    "violet":     "#7C3AED",   # 紫罗兰点缀 (violet-600)
    "danger":     "#DC2626",   # 停止/错误
    "danger_hi":  "#EF4444",
    "warn":       "#F59E0B",   # 警告琥珀
    "info":       "#CBD5E1",   # 普通日志
    "success":    "#34D399",   # 成功日志（翡翠绿）
}

# 日志级别配色（深底下的可读版本，对比度均 ≥4.5:1）
LOG_LEVEL_COLORS = {
    "info":    COLORS["info"],
    "warn":    COLORS["warn"],
    "error":   COLORS["danger_hi"],
    "success": COLORS["success"],
}

# 运行中任务的高亮色（靖蓝浅调，深底上醒目）
RUNNING_MARK_COLOR = "#A5B4FC"

# 等宽字体栈（日志用）
MONO_FONT_STACK = '"Cascadia Code","Fira Code",Consolas,"Courier New",monospace'


# ---------------- 矢量小图标（运行时绘成 PNG 文件，QSS 用绝对路径引用） ----------------

def _icon_dir() -> str:
    """图标缓存目录（临时目录下，每次启动重建）。"""
    import tempfile
    d = os.path.join(tempfile.gettempdir(), "automation_tool_theme_icons")
    os.makedirs(d, exist_ok=True)
    return d


def _png_file(points, color, name, size=12, width=1.6):
    """把一条折线画成 PNG 并落盘，返回 QSS url() 可用的路径（正斜杠）。"""
    img = QImage(size, size, QImage.Format_ARGB32)
    img.fill(Qt.GlobalColor.transparent)
    p = QPainter(img)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    pen = QPen(QColor(color))
    pen.setWidthF(width)
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    p.setPen(pen)
    p.drawPolyline(QPolygonF([QPointF(x, y) for x, y in points]))
    p.end()
    path = os.path.join(_icon_dir(), name + ".png")
    img.save(path, "PNG")
    return path.replace("\\", "/")


def _make_icon_uris() -> dict:
    """生成全部小图标 PNG 并返回路径字典（在 QApplication 就绪后调用）。"""
    m = COLORS["text_muted"]
    return {
        "combo_down": _png_file([(2.5, 4.5), (6, 8), (9.5, 4.5)], m, "combo_down"),        # 下拉框箭头
        "spin_up":    _png_file([(2.5, 7.2), (6, 3.8), (9.5, 7.2)], m, "spin_up"),         # 数值框上箭头
        "spin_down":  _png_file([(2.5, 4.8), (6, 8.2), (9.5, 4.8)], m, "spin_down"),       # 数值框下箭头
        "check":      _png_file([(2.6, 6.4), (5.1, 8.9), (9.4, 3.6)], "#FFFFFF", "check", width=2.0),  # 复选框对勾
    }


def _pick_ui_font() -> str:
    """选一个可用的正文字体：优先 Fira Sans，回退 Segoe UI。"""
    try:
        from PySide6.QtGui import QFontDatabase
        families = set(QFontDatabase.families())
        for f in ("Fira Sans", "Segoe UI", "Microsoft YaHei UI", "Microsoft YaHei"):
            if f in families:
                return f
    except Exception:
        pass
    return "Segoe UI"


def build_qss() -> str:
    c = COLORS
    ic = _make_icon_uris()
    return f"""
/* ============ 全局 ============ */
QWidget {{
    background-color: {c['bg']};
    color: {c['text']};
    font-size: 13px;
}}
QMainWindow, QDialog {{ background-color: {c['bg']}; }}

QToolTip {{
    background-color: {c['elevated']};
    color: {c['text']};
    border: 1px solid {c['border']};
    padding: 4px 8px;
    border-radius: 4px;
}}

/* ============ 文本标签 ============ */
QLabel {{ color: {c['text']}; background: transparent; }}
QLabel[muted="true"] {{ color: {c['text_muted']}; }}

/* ============ 分组框 ============ */
QGroupBox {{
    background-color: {c['surface']};
    border: 1px solid {c['border']};
    border-radius: 8px;
    margin-top: 14px;
    padding: 10px 12px 12px 12px;
    font-weight: 600;
}}
QGroupBox::title {{
    subcontrol-origin: margin;
    subcontrol-position: top left;
    left: 12px;
    padding: 0 6px;
    color: {c['text_muted']};
}}

/* ============ 按钮 ============ */
QPushButton {{
    background-color: {c['elevated']};
    color: {c['text']};
    border: 1px solid {c['border']};
    border-radius: 6px;
    padding: 6px 14px;
    min-height: 20px;
}}
QPushButton:hover {{ background-color: #232B45; border-color: #3D466B; }}
QPushButton:pressed {{ background-color: #2B3352; }}
QPushButton:focus {{ border: 1px solid {c['accent']}; outline: none; }}
QPushButton:disabled {{ color: #5B6280; background-color: #141A2E; border-color: {c['border_soft']}; }}

/* 主操作：运行（靖蓝实心） */
QPushButton#runBtn {{
    background-color: {c['accent']};
    color: #FFFFFF;
    border: 1px solid {c['accent']};
    font-weight: 700;
}}
QPushButton#runBtn:hover {{ background-color: {c['accent_hi']}; border-color: {c['accent_hi']}; }}
QPushButton#runBtn:pressed {{ background-color: {c['accent_lo']}; }}
QPushButton#runBtn:disabled {{ background-color: #1E1B4B; color: #5B5E8A; border-color: #2E2B5E; }}

/* 危险操作：停止（红） */
QPushButton#stopBtn {{
    background-color: transparent;
    color: {c['danger_hi']};
    border: 1px solid #5C2630;
    font-weight: 600;
}}
QPushButton#stopBtn:hover:enabled {{ background-color: {c['danger']}; color: #fff; border-color: {c['danger']}; }}
QPushButton#stopBtn:pressed:enabled {{ background-color: #B91C1C; }}
QPushButton#stopBtn:disabled {{ color: #5B6280; border-color: {c['border_soft']}; }}

/* ============ 输入类 ============ */
QLineEdit, QPlainTextEdit, QTextEdit, QSpinBox, QDoubleSpinBox, QComboBox {{
    background-color: {c['elevated']};
    color: {c['text']};
    border: 1px solid {c['border']};
    border-radius: 6px;
    padding: 5px 8px;
    selection-background-color: {c['accent']};
    selection-color: #FFFFFF;
}}
QLineEdit:hover, QSpinBox:hover, QDoubleSpinBox:hover, QComboBox:hover {{ border-color: #3D466B; }}
QLineEdit:focus, QPlainTextEdit:focus, QTextEdit:focus,
QSpinBox:focus, QDoubleSpinBox:focus, QComboBox:focus {{
    border: 1px solid {c['accent']};
}}
QLineEdit:disabled, QSpinBox:disabled, QComboBox:disabled {{
    color: #5B6280; background-color: #141A2E;
}}
QLineEdit::placeholder {{ color: #66719A; }}

QComboBox::drop-down {{ border: none; width: 24px; }}
QComboBox::down-arrow {{
    image: url("{ic['combo_down']}");
    width: 12px; height: 12px;
    margin-right: 8px;
}}
QComboBox QAbstractItemView {{
    background-color: {c['elevated']};
    color: {c['text']};
    border: 1px solid {c['border']};
    border-radius: 6px;
    selection-background-color: {c['accent']};
    selection-color: #FFFFFF;
    outline: none;
}}
QSpinBox::up-button, QSpinBox::down-button,
QDoubleSpinBox::up-button, QDoubleSpinBox::down-button {{
    background-color: {c['surface']};
    border: none; width: 18px;
}}
QSpinBox::up-button:hover, QSpinBox::down-button:hover,
QDoubleSpinBox::up-button:hover, QDoubleSpinBox::down-button:hover {{ background-color: #2A3454; }}
QSpinBox::up-arrow, QDoubleSpinBox::up-arrow {{
    image: url("{ic['spin_up']}");
    width: 10px; height: 10px;
}}
QSpinBox::down-arrow, QDoubleSpinBox::down-arrow {{
    image: url("{ic['spin_down']}");
    width: 10px; height: 10px;
}}

/* ============ 复选框 ============ */
QCheckBox {{ spacing: 8px; background: transparent; }}
QCheckBox::indicator {{
    width: 16px; height: 16px;
    border: 1px solid {c['border']};
    border-radius: 4px;
    background-color: {c['elevated']};
}}
QCheckBox::indicator:hover {{ border-color: {c['accent']}; }}
QCheckBox::indicator:checked {{
    background-color: {c['accent']};
    border-color: {c['accent']};
    image: url("{ic['check']}");
}}

/* ============ 列表 ============ */
QListWidget {{
    background-color: {c['elevated']};
    border: 1px solid {c['border']};
    border-radius: 8px;
    outline: 0;
    padding: 4px;
}}
QListWidget::item {{
    padding: 6px 8px;
    border-radius: 6px;
    margin: 1px 0;
}}
QListWidget::item:hover {{ background-color: #232B45; }}
QListWidget::item:selected {{ background-color: {c['accent']}; color: #FFFFFF; }}
QListWidget::item:selected:!active {{ background-color: {c['accent_lo']}; color: #E0E7FF; }}

/* ============ 分隔器 ============ */
QSplitter::handle {{ background-color: {c['border_soft']}; }}
QSplitter::handle:horizontal {{ width: 2px; }}
QSplitter::handle:hover {{ background-color: {c['accent']}; }}

/* ============ 滚动条 ============ */
QScrollBar:vertical {{ background: transparent; width: 10px; margin: 2px; }}
QScrollBar::handle:vertical {{ background: #333B58; border-radius: 5px; min-height: 28px; }}
QScrollBar::handle:vertical:hover {{ background: #454E72; }}
QScrollBar:horizontal {{ background: transparent; height: 10px; margin: 2px; }}
QScrollBar::handle:horizontal {{ background: #333B58; border-radius: 5px; min-width: 28px; }}
QScrollBar::handle:horizontal:hover {{ background: #454E72; }}
QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; width: 0; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}

/* ============ 状态栏 ============ */
QStatusBar {{
    background-color: {c['surface']};
    color: {c['text_muted']};
    border-top: 1px solid {c['border_soft']};
}}
QStatusBar::item {{ border: none; }}

/* ============ 菜单/消息框 ============ */
QMenu {{
    background-color: {c['elevated']};
    color: {c['text']};
    border: 1px solid {c['border']};
    border-radius: 6px;
}}
QMenu::item {{ padding: 6px 20px; border-radius: 4px; }}
QMenu::item:selected {{ background-color: {c['accent']}; color: #FFFFFF; }}

/* ============ 消息框/输入框（弹窗） ============ */
QMessageBox {{ background-color: {c['surface']}; }}
QMessageBox QLabel {{ color: {c['text']}; font-size: 13px; }}
QMessageBox QPushButton {{ min-width: 76px; }}
QInputDialog, QColorDialog {{ background-color: {c['surface']}; }}
QDialogButtonBox QPushButton {{ min-width: 76px; }}
"""


def make_app_icon() -> QIcon:
    """绘制应用图标：靖蓝→紫罗兰渐变圆角方块 + 白色闪电（多尺寸）。"""
    icon = QIcon()
    bolt_norm = [
        QPointF(0.55, 0.08), QPointF(0.25, 0.55), QPointF(0.47, 0.55),
        QPointF(0.42, 0.92), QPointF(0.75, 0.42), QPointF(0.52, 0.42),
    ]
    for s in (16, 24, 32, 48, 64, 128, 256):
        pix = QPixmap(s, s)
        pix.fill(Qt.GlobalColor.transparent)
        p = QPainter(pix)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        grad = QLinearGradient(0, 0, s, s)
        grad.setColorAt(0.0, QColor(COLORS["accent"]))
        grad.setColorAt(1.0, QColor(COLORS["violet"]))
        path = QPainterPath()
        path.addRoundedRect(0.0, 0.0, float(s), float(s), s * 0.22, s * 0.22)
        p.fillPath(path, grad)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor("#FFFFFF"))
        poly = QPolygonF([QPointF(pt.x() * s, pt.y() * s) for pt in bolt_norm])
        p.drawPolygon(poly)
        p.end()
        icon.addPixmap(pix)
    return icon


def _install_zh(app: QApplication) -> None:
    """加载 Qt 自带 zh_CN 翻译，汉化标准按钮与对话框（确定/取消/是/否 等）。"""
    try:
        tr_dir = os.path.join(os.path.dirname(PySide6.__file__), "translations")
        translator = QTranslator(app)
        if translator.load("qt_zh_CN", tr_dir):
            app.installTranslator(translator)
            app._zh_translator = translator  # 保留引用，避免被垃圾回收
    except Exception:
        pass


def apply_theme(app: QApplication) -> None:
    """应用全局深色主题：Fusion 风格 + 中文本地化 + 窗口图标 + 样式表。"""
    # 统一为 Fusion 风格：让所有控件/弹窗完整尊重样式表，避免原生风格不一致
    app.setStyle(QStyleFactory.create("Fusion"))
    _install_zh(app)
    app.setWindowIcon(make_app_icon())
    family = _pick_ui_font()
    font = QFont(family)
    font.setPointSize(10)
    app.setFont(font)
    app.setStyleSheet(build_qss())
