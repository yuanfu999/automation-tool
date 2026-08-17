# -*- coding: utf-8 -*-
"""动作类型定义。

每个步骤(action)由 action_type + params(JSON dict) 构成。
params 中坐标均为“窗口客户区相对坐标”，执行时由执行器转换为屏幕坐标。
"""

# 动作类型常量
CLICK = "click"                    # 单击 {x, y, button: left/right/middle}
MULTI_CLICK = "multi_click"        # 连击 {x, y, button, count, interval_ms}
DOUBLE_CLICK = "double_click"      # 双击 {x, y, button}
MOVE = "move"                      # 移动鼠标 {x, y}
DRAG = "drag"                      # 拖拽 {x1, y1, x2, y2, duration_ms}
SCROLL = "scroll"                  # 滚轮 {x, y, delta} delta>0 向上
KEY_PRESS = "key_press"            # 按键 {key} 支持 "a" / "ctrl+c" 组合键
INPUT_TEXT = "input_text"          # 输入文本 {text, interval_ms}
WAIT = "wait"                      # 等待 {ms, random_ms} random_ms>0 时随机 [ms, ms+random_ms]
IMAGE_CLICK = "image_click"        # 找图点击 {template, threshold, timeout_ms, button, offset_x, offset_y, click: true/false}
OCR_CLICK = "ocr_click"            # 找文字点击 {text, timeout_ms, button, offset_x, offset_y, match_mode: contains/exact, click: true/false}
COLOR_CLICK = "color_click"        # 找颜色点击 {color: '#FF0000', tolerance, min_area, timeout_ms, wait, button, offset_x, offset_y, click: true/false}
WAIT_IMAGE = "wait_image"          # 等待图片出现 {template, threshold, timeout_ms, disappear: false}
WAIT_TEXT = "wait_text"            # 等待文字出现 {text, timeout_ms, match_mode, disappear: false}
IF_IMAGE = "if_image"              # 条件: 若图片存在执行 then_steps(子步骤) {template, threshold}
LOOP_START = "loop_start"          # 循环开始 {count} count=-1 无限循环(直到任务结束)
LOOP_END = "loop_end"              # 循环结束
STOP_TASK = "stop_task"            # 停止当前任务
COMMENT = "comment"                # 注释 {text} 仅备注，不执行

# 动作元数据: 类型 -> (显示名, 参数schema说明, 是否需要坐标, 是否需要图片, 是否需要文字)
ACTION_META = {
    CLICK:       {"name": "单击",       "need_point": True},
    MULTI_CLICK: {"name": "连击",       "need_point": True},
    DOUBLE_CLICK:{"name": "双击",       "need_point": True},
    MOVE:        {"name": "移动鼠标",   "need_point": True},
    DRAG:        {"name": "拖拽",       "need_point": True},
    SCROLL:      {"name": "滚动滚轮",   "need_point": True},
    KEY_PRESS:   {"name": "按键",       "need_point": False},
    INPUT_TEXT:  {"name": "输入文本",   "need_point": False},
    WAIT:        {"name": "等待",       "need_point": False},
    IMAGE_CLICK: {"name": "点击图片",   "need_point": False, "need_image": True},
    OCR_CLICK:   {"name": "点击文字",   "need_point": False, "need_text": True},
    COLOR_CLICK: {"name": "点击颜色",   "need_point": False, "need_color": True},
    WAIT_IMAGE:  {"name": "等待图片",   "need_point": False, "need_image": True},
    WAIT_TEXT:   {"name": "等待文字",   "need_point": False, "need_text": True},
    LOOP_START:  {"name": "循环开始",   "need_point": False},
    LOOP_END:    {"name": "循环结束",   "need_point": False},
    STOP_TASK:   {"name": "停止任务",   "need_point": False},
    COMMENT:     {"name": "注释",       "need_point": False},
}

# 编辑器中可选的动作列表（按使用频率排序）
ACTION_CHOICES = [
    CLICK, MULTI_CLICK, DOUBLE_CLICK, IMAGE_CLICK, OCR_CLICK, COLOR_CLICK,
    WAIT, KEY_PRESS, INPUT_TEXT, MOVE, DRAG, SCROLL,
    WAIT_IMAGE, WAIT_TEXT, LOOP_START, LOOP_END, STOP_TASK, COMMENT,
]


def action_display_name(action_type: str) -> str:
    meta = ACTION_META.get(action_type)
    return meta["name"] if meta else action_type
