# -*- coding: utf-8 -*-
"""通用自动化工具 - 程序入口。

功能：创建自动化任务（点击/连击/找图点击/OCR找字点击/按键/输入/等待/循环等），
绑定目标进程窗口执行，数据存储于 SQLite。
"""

import os
import sys

# 保证可以 `python main.py` 直接运行
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from PySide6.QtWidgets import QApplication

from core.database import Database
from ui.main_window import MainWindow
from ui.theme import apply_theme


def main():
    app = QApplication(sys.argv)
    app.setApplicationName("AutomationTool")
    apply_theme(app)
    db = Database()
    win = MainWindow(db)
    win.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
