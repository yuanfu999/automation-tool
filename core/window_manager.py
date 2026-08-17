# -*- coding: utf-8 -*-
"""窗口管理：枚举进程/窗口、窗口截图、坐标换算。"""

import ctypes
import time
from dataclasses import dataclass

import numpy as np
import win32gui
import win32process
import win32con
import mss


@dataclass
class WindowInfo:
    hwnd: int
    title: str
    process_name: str
    pid: int

    @property
    def label(self) -> str:
        return f"{self.process_name} - {self.title}"


def list_windows() -> list[WindowInfo]:
    """枚举所有可见的顶层窗口（带进程名）。"""
    result: list[WindowInfo] = []

    def _enum(hwnd, _):
        if not win32gui.IsWindowVisible(hwnd):
            return
        title = win32gui.GetWindowText(hwnd)
        if not title:
            return
        try:
            _, pid = win32process.GetWindowThreadProcessId(hwnd)
            handle = ctypes.windll.kernel32.OpenProcess(0x0400 | 0x0010, False, pid)
            if handle:
                buf = ctypes.create_unicode_buffer(260)
                ctypes.windll.psapi.GetModuleBaseNameW(handle, None, buf, 260)
                proc = buf.value or "unknown"
                ctypes.windll.kernel32.CloseHandle(handle)
            else:
                proc = "unknown"
        except Exception:
            proc, pid = "unknown", 0
        result.append(WindowInfo(hwnd=hwnd, title=title, process_name=proc, pid=pid))

    win32gui.EnumWindows(_enum, None)
    result.sort(key=lambda w: (w.process_name.lower(), w.title.lower()))
    return result


def find_window(process_name: str = "", title: str = "") -> WindowInfo | None:
    """按进程名/标题查找窗口（进程名忽略大小写，标题包含匹配）。"""
    process_name = (process_name or "").lower()
    title = title or ""
    for w in list_windows():
        if process_name and w.process_name.lower() != process_name:
            continue
        if title and title not in w.title:
            continue
        return w
    return None


def get_client_rect(hwnd: int) -> tuple[int, int, int, int]:
    """返回窗口客户区在屏幕上的位置 (left, top, width, height)。"""
    left, top, right, bottom = win32gui.GetClientRect(hwnd)
    pt = win32gui.ClientToScreen(hwnd, (left, top))
    return pt[0], pt[1], right - left, bottom - top


def client_to_screen(hwnd: int, x: int, y: int) -> tuple[int, int]:
    """窗口客户区相对坐标 -> 屏幕绝对坐标。"""
    return win32gui.ClientToScreen(hwnd, (x, y))


def screen_to_client(hwnd: int, x: int, y: int) -> tuple[int, int]:
    """屏幕绝对坐标 -> 窗口客户区相对坐标。"""
    return win32gui.ScreenToClient(hwnd, (x, y))


def bring_to_front(hwnd: int):
    """把窗口置前（失败时静默忽略，避免打断任务）。"""
    try:
        if win32gui.IsIconic(hwnd):
            win32gui.ShowWindow(hwnd, win32con.SW_RESTORE)
        win32gui.SetForegroundWindow(hwnd)
        time.sleep(0.1)
    except Exception:
        pass


def capture_window(hwnd: int) -> np.ndarray | None:
    """截取窗口客户区，返回 BGR numpy 数组（OpenCV 格式）。失败返回 None。"""
    try:
        left, top, width, height = get_client_rect(hwnd)
        if width <= 0 or height <= 0:
            return None
        with mss.mss() as sct:
            shot = sct.grab({"left": left, "top": top, "width": width, "height": height})
            img = np.array(shot)  # BGRA
        return img[:, :, :3].copy()  # BGRA -> BGR（mss 原始即 BGR 序，不可再反转）
    except Exception:
        return None


def capture_screen() -> np.ndarray:
    """截取主屏，返回 BGR numpy 数组。"""
    with mss.mss() as sct:
        monitor = sct.monitors[1]
        shot = sct.grab(monitor)
        img = np.array(shot)
    return img[:, :, :3].copy()  # BGRA -> BGR


def get_cursor_pos() -> tuple[int, int]:
    return win32gui.GetCursorPos()
