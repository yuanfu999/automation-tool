# -*- coding: utf-8 -*-
"""键鼠输入模拟（基于 win32api SendInput/mouse_event）。"""

import time

import win32api
import win32con
import win32clipboard
import win32gui

_BUTTONS = {
    "left":   (win32con.MOUSEEVENTF_LEFTDOWN, win32con.MOUSEEVENTF_LEFTUP),
    "right":  (win32con.MOUSEEVENTF_RIGHTDOWN, win32con.MOUSEEVENTF_RIGHTUP),
    "middle": (win32con.MOUSEEVENTF_MIDDLEDOWN, win32con.MOUSEEVENTF_MIDDLEUP),
}

# 常用键名 -> 虚拟键码
_KEY_MAP = {
    "enter": win32con.VK_RETURN, "tab": win32con.VK_TAB, "esc": win32con.VK_ESCAPE,
    "escape": win32con.VK_ESCAPE, "space": win32con.VK_SPACE, "backspace": win32con.VK_BACK,
    "delete": win32con.VK_DELETE, "home": win32con.VK_HOME, "end": win32con.VK_END,
    "up": win32con.VK_UP, "down": win32con.VK_DOWN, "left": win32con.VK_LEFT,
    "right": win32con.VK_RIGHT, "ctrl": win32con.VK_CONTROL, "control": win32con.VK_CONTROL,
    "alt": win32con.VK_MENU, "shift": win32con.VK_SHIFT, "win": win32con.VK_LWIN,
    "f1": win32con.VK_F1, "f2": win32con.VK_F2, "f3": win32con.VK_F3, "f4": win32con.VK_F4,
    "f5": win32con.VK_F5, "f6": win32con.VK_F6, "f7": win32con.VK_F7, "f8": win32con.VK_F8,
    "f9": win32con.VK_F9, "f10": win32con.VK_F10, "f11": win32con.VK_F11, "f12": win32con.VK_F12,
}


def _vk(key: str) -> int:
    key = key.strip().lower()
    if key in _KEY_MAP:
        return _KEY_MAP[key]
    if len(key) == 1:
        return win32api.VkKeyScan(key) & 0xFF
    raise ValueError(f"不支持的按键: {key}")


def move_to(x: int, y: int):
    win32api.SetCursorPos((int(x), int(y)))


def click(x: int, y: int, button: str = "left"):
    """移动并单击（屏幕坐标）。"""
    down, up = _BUTTONS.get(button, _BUTTONS["left"])
    move_to(x, y)
    time.sleep(0.03)
    win32api.mouse_event(down, 0, 0, 0, 0)
    time.sleep(0.03)
    win32api.mouse_event(up, 0, 0, 0, 0)


def multi_click(x: int, y: int, button: str = "left", count: int = 10, interval_ms: int = 50):
    """连击（屏幕坐标）。"""
    move_to(x, y)
    down, up = _BUTTONS.get(button, _BUTTONS["left"])
    interval = max(1, interval_ms) / 1000.0
    for _ in range(max(1, count)):
        win32api.mouse_event(down, 0, 0, 0, 0)
        time.sleep(0.01)
        win32api.mouse_event(up, 0, 0, 0, 0)
        time.sleep(interval)


def double_click(x: int, y: int, button: str = "left"):
    click(x, y, button)
    time.sleep(0.06)
    click(x, y, button)


def drag(x1: int, y1: int, x2: int, y2: int, duration_ms: int = 300):
    """平滑拖拽（屏幕坐标）。"""
    down, up = _BUTTONS["left"]
    move_to(x1, y1)
    time.sleep(0.05)
    win32api.mouse_event(down, 0, 0, 0, 0)
    steps = max(5, duration_ms // 15)
    for i in range(1, steps + 1):
        xi = x1 + (x2 - x1) * i // steps
        yi = y1 + (y2 - y1) * i // steps
        move_to(xi, yi)
        time.sleep(duration_ms / 1000.0 / steps)
    win32api.mouse_event(up, 0, 0, 0, 0)


def scroll(x: int, y: int, delta: int):
    """在 (x,y) 处滚动滚轮，delta>0 向上。"""
    move_to(x, y)
    time.sleep(0.03)
    win32api.mouse_event(win32con.MOUSEEVENTF_WHEEL, 0, 0, int(delta), 0)


def press_key(key: str):
    """按键，支持组合键如 'ctrl+c'、'ctrl+alt+delete'。"""
    parts = [p for p in key.replace(" ", "").split("+") if p]
    codes = [_vk(p) for p in parts]
    for c in codes:
        win32api.keybd_event(c, 0, 0, 0)
        time.sleep(0.02)
    for c in reversed(codes):
        win32api.keybd_event(c, 0, win32con.KEYEVENTF_KEYUP, 0)
        time.sleep(0.02)


def input_text(text: str, interval_ms: int = 20):
    """输入文本。ASCII 直接按键，中文等非 ASCII 走剪贴板粘贴。"""
    interval = max(0, interval_ms) / 1000.0
    for ch in text:
        if ord(ch) < 128:
            vk = win32api.VkKeyScan(ch)
            if vk != -1:
                code = vk & 0xFF
                need_shift = (vk >> 8) & 1
                if need_shift:
                    win32api.keybd_event(win32con.VK_SHIFT, 0, 0, 0)
                win32api.keybd_event(code, 0, 0, 0)
                time.sleep(0.01)
                win32api.keybd_event(code, 0, win32con.KEYEVENTF_KEYUP, 0)
                if need_shift:
                    win32api.keybd_event(win32con.VK_SHIFT, 0, win32con.KEYEVENTF_KEYUP, 0)
        else:
            _paste_text(ch)
        if interval:
            time.sleep(interval)


def _paste_text(text: str):
    """通过剪贴板粘贴文本（支持中文）。"""
    old = None
    try:
        win32clipboard.OpenClipboard()
        try:
            old = win32clipboard.GetClipboardData(win32con.CF_UNICODETEXT)
        except Exception:
            old = None
        win32clipboard.EmptyClipboard()
        win32clipboard.SetClipboardData(win32con.CF_UNICODETEXT, text)
    finally:
        try:
            win32clipboard.CloseClipboard()
        except Exception:
            pass
    press_key("ctrl+v")
    time.sleep(0.05)
    if old is not None:
        try:
            win32clipboard.OpenClipboard()
            win32clipboard.EmptyClipboard()
            win32clipboard.SetClipboardData(win32con.CF_UNICODETEXT, old)
            win32clipboard.CloseClipboard()
        except Exception:
            pass


def focus_window(hwnd: int):
    """激活目标窗口使输入落到该窗口。"""
    try:
        win32gui.SetForegroundWindow(hwnd)
        time.sleep(0.1)
    except Exception:
        pass
