# -*- coding: utf-8 -*-
"""图像模板匹配（OpenCV）。"""

import os

import cv2
import numpy as np

TEMPLATE_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                            "assets", "templates")


def ensure_template_dir():
    os.makedirs(TEMPLATE_DIR, exist_ok=True)
    return TEMPLATE_DIR


def load_template(path: str) -> np.ndarray | None:
    if not path or not os.path.exists(path):
        return None
    img = cv2.imdecode(np.fromfile(path, dtype=np.uint8), cv2.IMREAD_COLOR)
    return img


def save_template(image_bgr: np.ndarray, name: str) -> str:
    """保存模板图，返回文件路径。"""
    ensure_template_dir()
    if not name.lower().endswith(".png"):
        name += ".png"
    path = os.path.join(TEMPLATE_DIR, name)
    cv2.imencode(".png", image_bgr)[1].tofile(path)
    return path


def match_template(screen_bgr: np.ndarray, template_bgr: np.ndarray,
                   threshold: float = 0.8) -> tuple[int, int, float] | None:
    """在 screen 中找 template。

    返回 (center_x, center_y, confidence) —— 坐标为 screen 图像内坐标；未达标返回 None。
    """
    if screen_bgr is None or template_bgr is None:
        return None
    sh, sw = screen_bgr.shape[:2]
    th, tw = template_bgr.shape[:2]
    if th > sh or tw > sw:
        return None
    result = cv2.matchTemplate(screen_bgr, template_bgr, cv2.TM_CCOEFF_NORMED)
    _, max_val, _, max_loc = cv2.minMaxLoc(result)
    if max_val < threshold:
        return None
    cx = max_loc[0] + tw // 2
    cy = max_loc[1] + th // 2
    return cx, cy, float(max_val)


def best_match(screen_bgr: np.ndarray, template_bgr: np.ndarray) -> tuple[int, int, float] | None:
    """返回最佳匹配位置与置信度（不管是否达标），用于失败诊断。"""
    if screen_bgr is None or template_bgr is None:
        return None
    sh, sw = screen_bgr.shape[:2]
    th, tw = template_bgr.shape[:2]
    if th > sh or tw > sw:
        return None
    result = cv2.matchTemplate(screen_bgr, template_bgr, cv2.TM_CCOEFF_NORMED)
    _, max_val, _, max_loc = cv2.minMaxLoc(result)
    cx = max_loc[0] + tw // 2
    cy = max_loc[1] + th // 2
    return cx, cy, float(max_val)


def match_template_all(screen_bgr: np.ndarray, template_bgr: np.ndarray,
                       threshold: float = 0.8, max_count: int = 20) -> list[tuple[int, int, float]]:
    """查找所有匹配位置（用于调试/多点场景）。"""
    if screen_bgr is None or template_bgr is None:
        return []
    result = cv2.matchTemplate(screen_bgr, template_bgr, cv2.TM_CCOEFF_NORMED)
    locations = np.where(result >= threshold)
    th, tw = template_bgr.shape[:2]
    points = []
    for y, x in zip(*locations):
        points.append((x + tw // 2, y + th // 2, float(result[y, x])))
    points.sort(key=lambda p: -p[2])
    # 简单去重（距离过近视为同一点）
    merged = []
    for p in points:
        if all(abs(p[0] - q[0]) > tw // 2 or abs(p[1] - q[1]) > th // 2 for q in merged):
            merged.append(p)
        if len(merged) >= max_count:
            break
    return merged


# ---------------- 颜色匹配 ----------------

# RGB 欧氏距离最大值：sqrt(3 * 255^2) ≈ 441.7
MAX_COLOR_DIST = 442


def hex_to_bgr(hex_color: str) -> tuple[int, int, int]:
    """'#FF8800' / 'FF8800' -> (B, G, R)。格式非法抛 ValueError。"""
    s = str(hex_color).strip().lstrip("#")
    if len(s) != 6:
        raise ValueError(f"颜色格式应为 RRGGBB: {hex_color}")
    r = int(s[0:2], 16)
    g = int(s[2:4], 16)
    b = int(s[4:6], 16)
    return b, g, r


def find_color(img_bgr: np.ndarray, hex_color: str,
               tolerance: int = 30, min_area: int = 8) -> tuple[int, int, int] | None:
    """在图像中查找与目标颜色的 RGB 距离 <= tolerance 的像素，取最大连通块。

    返回 (center_x, center_y, area)——图像内坐标与色块像素数；无达标色块返回 None。
    min_area 用于过滤噪点（小于该像素数的色块忽略）。
    """
    if img_bgr is None:
        return None
    try:
        b, g, r = hex_to_bgr(hex_color)
    except ValueError:
        return None
    target = np.array([b, g, r], dtype=np.float32)
    dist = np.sqrt(((img_bgr.astype(np.float32) - target) ** 2).sum(axis=2))
    mask = (dist <= float(tolerance)).astype(np.uint8)
    num, _, stats, cents = cv2.connectedComponentsWithStats(mask, connectivity=8)
    if num <= 1:
        return None
    idx = 1 + int(np.argmax(stats[1:, cv2.CC_STAT_AREA]))
    area = int(stats[idx, cv2.CC_STAT_AREA])
    if area < max(1, int(min_area)):
        return None
    cx, cy = cents[idx]
    return int(round(cx)), int(round(cy)), area


def max_color_area(img_bgr: np.ndarray, hex_color: str, tolerance: int = 30) -> int:
    """返回最大匹配连通块面积（失败诊断用，无匹配返回 0）。"""
    hit = find_color(img_bgr, hex_color, tolerance, min_area=1)
    return hit[2] if hit else 0
