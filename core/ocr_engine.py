# -*- coding: utf-8 -*-
"""OCR 引擎（RapidOCR，离线、中文友好）。

首次调用会加载模型（约几秒），之后缓存复用。
"""

import threading

import numpy as np

_engine = None
_lock = threading.Lock()


def _get_engine():
    global _engine
    if _engine is None:
        with _lock:
            if _engine is None:
                from rapidocr_onnxruntime import RapidOCR
                _engine = RapidOCR()
    return _engine


def recognize(image_bgr: np.ndarray) -> list[dict]:
    """识别图片中的文字。

    返回 [{'text': str, 'box': [[x1,y1],[x2,y2],[x3,y3],[x4,y4]],
           'center': (cx, cy), 'confidence': float}, ...]
    坐标为图像内坐标。
    """
    if image_bgr is None:
        return []
    engine = _get_engine()
    result, _ = engine(image_bgr)
    if not result:
        return []
    items = []
    for box, text, conf in result:
        xs = [p[0] for p in box]
        ys = [p[1] for p in box]
        items.append({
            "text": text,
            "box": box,
            "center": (int(sum(xs) / 4), int(sum(ys) / 4)),
            "confidence": float(conf),
        })
    return items


def find_text(image_bgr: np.ndarray, target: str,
              match_mode: str = "contains") -> tuple[int, int] | None:
    """在图片中查找目标文字，返回中心坐标 (x, y)；未找到返回 None。

    match_mode: 'contains' 包含匹配 / 'exact' 完全匹配
    """
    if not target:
        return None
    target = target.strip()
    for item in recognize(image_bgr):
        text = item["text"].strip()
        if (match_mode == "exact" and text == target) or \
           (match_mode != "exact" and target in text):
            return item["center"]
    return None
