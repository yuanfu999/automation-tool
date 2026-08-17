# -*- coding: utf-8 -*-
"""任务执行引擎。

- 独立线程执行，不阻塞 UI
- 坐标统一为“窗口客户区相对坐标”，执行时换算为屏幕坐标
- 支持循环(loop_start/loop_end)、等待出现/消失、找图点击、OCR 找字点击
- 通过 stop() 或全局热键安全停止
"""

import os
import random
import threading
import time
import traceback

from . import actions as A
from . import input_simulator as inp
from . import image_matcher
from . import ocr_engine
from . import window_manager as wm


class TaskExecutor(threading.Thread):
    """执行单个任务的线程。

    log_callback(level, message)：UI 日志回调（level: info/warn/error/success）
    finish_callback(success, message)：执行结束回调
    """

    def __init__(self, task: dict, steps: list[dict],
                 log_callback=None, finish_callback=None):
        super().__init__(daemon=True)
        self.task = task
        self.steps = [s for s in steps if s.get("enabled", 1)]
        self.log_callback = log_callback or (lambda lvl, msg: None)
        self.finish_callback = finish_callback or (lambda ok, msg: None)
        self._stop_event = threading.Event()
        self.hwnd: int | None = None

    # ---------------- 基础 ----------------

    def stop(self):
        self._stop_event.set()

    @property
    def stopped(self) -> bool:
        return self._stop_event.is_set()

    def log(self, level: str, message: str):
        try:
            self.log_callback(level, message)
        except Exception:
            pass

    def _sleep(self, ms: int) -> bool:
        """可被打断的睡眠。返回 False 表示被停止。"""
        if ms <= 0:
            return not self.stopped
        return not self._stop_event.wait(ms / 1000.0)

    # ---------------- 坐标换算 ----------------

    def _to_screen(self, x: int, y: int) -> tuple[int, int]:
        if self.hwnd:
            return wm.client_to_screen(self.hwnd, int(x), int(y))
        return int(x), int(y)

    # ---------------- 主流程 ----------------

    def run(self):
        success, final_msg = False, "任务被停止"
        try:
            task = self.task
            self.log("info", f"开始任务「{task.get('name')}」")
            self.hwnd = self._resolve_window(task)
            if self.hwnd is None:
                raise RuntimeError("未找到目标窗口，请确认程序已打开")

            repeat = int(task.get("repeat_count", 1))
            interval = int(task.get("step_interval_ms", 0) or 0)
            round_no = 0
            while repeat < 0 or round_no < repeat:
                if self.stopped:
                    break
                round_no += 1
                if repeat != 1:
                    self.log("info", f"—— 第 {round_no} 轮 ——")
                self._execute_steps(self.steps, interval)
                if self.stopped:
                    break
            if not self.stopped:
                success, final_msg = True, f"任务「{task.get('name')}」执行完成"
        except Exception as e:
            success, final_msg = False, f"任务失败: {e}"
            self.log("error", traceback.format_exc(limit=3))
        if self.stopped:
            success, final_msg = False, "任务已被手动停止"
        self.log("success" if success else "warn", final_msg)
        try:
            self.finish_callback(success, final_msg)
        except Exception:
            pass

    def _resolve_window(self, task: dict) -> int | None:
        proc = task.get("target_process") or ""
        title = task.get("target_title") or ""
        if not proc and not title:
            return None
        info = wm.find_window(proc, title)
        if info is None:
            return None
        wm.bring_to_front(info.hwnd)
        return info.hwnd

    # ---------------- 步骤调度（含循环） ----------------

    def _execute_steps(self, steps: list[dict], interval: int):
        pairs = self._match_loops(steps)
        pc = 0
        loop_stack: list[dict] = []  # {start_pc, remaining} remaining=-1 无限
        n = len(steps)
        while 0 <= pc < n:
            if self.stopped:
                return
            step = steps[pc]
            atype = step["action_type"]
            params = step.get("params") or {}

            if atype == A.LOOP_START:
                count = int(params.get("count", 1))
                loop_stack.append({"start_pc": pc, "remaining": count})
            elif atype == A.LOOP_END:
                if loop_stack:
                    top = loop_stack[-1]
                    if top["remaining"] == -1:
                        pc = top["start_pc"]  # 无限循环
                        self._sleep(interval)
                        continue
                    top["remaining"] -= 1
                    if top["remaining"] > 0:
                        pc = top["start_pc"]
                        self._sleep(interval)
                        continue
                    loop_stack.pop()
            else:
                # 步骤级间隔：执行本步前先等待 delay_ms
                delay = int(params.get("delay_ms", 0) or 0)
                if delay > 0:
                    self.log("info", f"步骤等待 {delay} ms")
                    if not self._sleep(delay):
                        return
                self._run_step_with_policy(atype, params)
                if interval:
                    if not self._sleep(interval):
                        return
            pc += 1

    def _run_step_with_policy(self, atype: str, params: dict):
        """按失败策略(on_fail)执行单步：stop 停止 / continue 忽略继续 / retry 重试。

        执行前先评估前置条件(cond_*)：满足才执行；不满足按 cond_on_unmet 跳过或停止。
        """
        if params.get("cond_type", "none") != "none":
            if self._check_condition(params):
                self.log("info", f"前置条件满足({self._cond_desc(params)})，执行本步")
            elif params.get("cond_on_unmet", "skip") == "stop":
                raise RuntimeError(f"前置条件不满足({self._cond_desc(params)})，任务停止")
            else:
                self.log("info", f"前置条件不满足({self._cond_desc(params)})，跳过本步")
                return
        on_fail = params.get("on_fail", "continue")
        retry_count = int(params.get("retry_count", 0)) if on_fail == "retry" else 0
        attempt = 0
        while True:
            try:
                self._run_step(atype, params)
                return
            except Exception as e:
                if self.stopped:
                    raise
                if attempt < retry_count:
                    attempt += 1
                    self.log("warn", f"步骤失败，第 {attempt}/{retry_count} 次重试: {e}")
                    if not self._sleep(500):
                        raise
                    continue
                if on_fail == "continue":
                    self.log("warn", f"步骤失败，已忽略并继续: {e}")
                    return
                if on_fail == "retry":
                    self.log("warn", f"重试 {retry_count} 次后仍失败")
                raise

    @staticmethod
    def _match_loops(steps: list[dict]) -> dict:
        stack, pairs = [], {}
        for i, s in enumerate(steps):
            if s["action_type"] == A.LOOP_START:
                stack.append(i)
            elif s["action_type"] == A.LOOP_END and stack:
                j = stack.pop()
                pairs[i] = j
        return pairs

    # ---------------- 前置条件 ----------------

    _COND_DESCS = {
        "image": "识别到图片", "no_image": "识别不到图片",
        "text": "识别到文字", "no_text": "识别不到文字",
        "color": "识别到颜色", "no_color": "识别不到颜色",
    }

    def _cond_desc(self, params: dict) -> str:
        ct = params.get("cond_type", "none")
        if ct in ("image", "no_image"):
            return f"{self._COND_DESCS[ct]} {os.path.basename(params.get('cond_template', ''))}"
        if ct in ("text", "no_text"):
            return f"{self._COND_DESCS[ct]}「{params.get('cond_text', '')}」"
        if ct in ("color", "no_color"):
            return f"{self._COND_DESCS[ct]} {params.get('cond_color', '')}"
        return ""

    def _check_condition(self, params: dict) -> bool:
        """评估前置条件。cond_wait_ms>0 时在该时间内轮询等待条件满足。"""
        cond_type = params.get("cond_type", "none")
        if cond_type == "none":
            return True
        wait_ms = int(params.get("cond_wait_ms", 0) or 0)
        deadline = time.time() + wait_ms / 1000.0
        while not self.stopped:
            if self._eval_condition(cond_type, params):
                return True
            if time.time() >= deadline:
                return False
            self._sleep(250)
        return False

    def _eval_condition(self, cond_type: str, params: dict) -> bool:
        """对当前窗口画面评估一次条件。"""
        img = self._screenshot()
        if cond_type in ("image", "no_image"):
            tpl = image_matcher.load_template(params.get("cond_template", ""))
            if tpl is None:
                self.log("warn", f"条件模板图不存在: {params.get('cond_template')}")
                return False
            hit = image_matcher.match_template(img, tpl, float(params.get("cond_threshold", 0.8)))
            return (hit is not None) == (cond_type == "image")
        if cond_type in ("text", "no_text"):
            items = ocr_engine.recognize(img)
            pos = self._match_text(items, params.get("cond_text", ""),
                                   params.get("cond_match", "contains"))
            return (pos is not None) == (cond_type == "text")
        if cond_type in ("color", "no_color"):
            hit = image_matcher.find_color(
                img, params.get("cond_color", "#FF0000"),
                int(params.get("cond_color_tol", 30)))
            return (hit is not None) == (cond_type == "color")
        return True

    # ---------------- 单步执行 ----------------

    def _run_step(self, atype: str, p: dict):
        if atype == A.COMMENT:
            self.log("info", f"注释: {p.get('text', '')}")
        elif atype == A.CLICK:
            self._do_click(p, mode="click")
        elif atype == A.MULTI_CLICK:
            self._do_click(p, mode="multi")
        elif atype == A.DOUBLE_CLICK:
            self._do_click(p, mode="double")
        elif atype == A.MOVE:
            x, y = self._to_screen(p.get("x", 0), p.get("y", 0))
            inp.move_to(x, y)
            self.log("info", f"移动鼠标 -> ({p.get('x')}, {p.get('y')})")
        elif atype == A.DRAG:
            x1, y1 = self._to_screen(p.get("x1", 0), p.get("y1", 0))
            x2, y2 = self._to_screen(p.get("x2", 0), p.get("y2", 0))
            inp.drag(x1, y1, x2, y2, int(p.get("duration_ms", 300)))
            self.log("info", f"拖拽 ({p.get('x1')},{p.get('y1')}) -> ({p.get('x2')},{p.get('y2')})")
        elif atype == A.SCROLL:
            x, y = self._to_screen(p.get("x", 0), p.get("y", 0))
            inp.scroll(x, y, int(p.get("delta", 120)))
            self.log("info", f"滚轮 {p.get('delta', 120)} @ ({p.get('x')}, {p.get('y')})")
        elif atype == A.KEY_PRESS:
            if self.hwnd:
                inp.focus_window(self.hwnd)
            inp.press_key(p.get("key", ""))
            self.log("info", f"按键 {p.get('key')}")
        elif atype == A.INPUT_TEXT:
            if self.hwnd:
                inp.focus_window(self.hwnd)
            inp.input_text(p.get("text", ""), int(p.get("interval_ms", 20)))
            self.log("info", f"输入文本: {p.get('text')}")
        elif atype == A.WAIT:
            ms = int(p.get("ms", 1000))
            r = int(p.get("random_ms", 0) or 0)
            if r > 0:
                ms += random.randint(0, r)
            self.log("info", f"等待 {ms} ms")
            self._sleep(ms)
        elif atype == A.IMAGE_CLICK:
            self._do_image_click(p)
        elif atype == A.OCR_CLICK:
            self._do_ocr_click(p)
        elif atype == A.COLOR_CLICK:
            self._do_color_click(p)
        elif atype == A.WAIT_IMAGE:
            self._do_wait_image(p)
        elif atype == A.WAIT_TEXT:
            self._do_wait_text(p)
        elif atype == A.STOP_TASK:
            self.log("warn", "执行到「停止任务」步骤")
            self.stop()
        else:
            self.log("warn", f"未知动作类型: {atype}")

    # ---------------- 复合动作 ----------------

    def _do_click(self, p: dict, mode: str):
        button = p.get("button", "left")
        x, y = self._to_screen(p.get("x", 0), p.get("y", 0))
        if mode == "click":
            inp.click(x, y, button)
            self.log("info", f"{button} 单击 ({p.get('x')}, {p.get('y')})")
        elif mode == "double":
            inp.double_click(x, y, button)
            self.log("info", f"{button} 双击 ({p.get('x')}, {p.get('y')})")
        else:
            count = int(p.get("count", 10))
            interval = int(p.get("interval_ms", 50))
            inp.multi_click(x, y, button, count, interval)
            self.log("info", f"{button} 连击 x{count} ({p.get('x')}, {p.get('y')})")

    def _screenshot(self):
        img = wm.capture_window(self.hwnd) if self.hwnd else wm.capture_screen()
        if img is None:
            raise RuntimeError("截图失败（窗口可能已最小化或关闭）")
        return img

    def _do_image_click(self, p: dict):
        template_path = p.get("template", "")
        template = image_matcher.load_template(template_path)
        if template is None:
            raise RuntimeError(f"模板图不存在: {template_path}")
        threshold = float(p.get("threshold", 0.8))
        timeout = int(p.get("timeout_ms", 5000))
        wait = bool(p.get("wait", False))  # 默认即时判断：只识别一次；True=等待出现直到超时
        deadline = time.time() + timeout / 1000.0
        best_conf = 0.0
        while not self.stopped:
            img = self._screenshot()
            hit = image_matcher.match_template(img, template, threshold)
            if hit:
                cx, cy, conf = hit
                tx, ty = cx + int(p.get("offset_x", 0)), cy + int(p.get("offset_y", 0))
                self.log("info", f"找到图片 (置信度 {conf:.2f}) @ ({cx}, {cy})")
                if p.get("click", True):
                    sx, sy = self._to_screen(tx, ty)
                    inp.click(sx, sy, p.get("button", "left"))
                    self.log("info", f"点击图片 -> ({tx}, {ty})")
                return
            best = image_matcher.best_match(img, template)
            if best:
                best_conf = max(best_conf, best[2])
            if not wait:
                raise RuntimeError(
                    f"未找到图片（即时判断）: {template_path}"
                    f"（最佳相似度 {best_conf:.2f}，阈值 {threshold}）")
            if time.time() >= deadline:
                raise RuntimeError(
                    f"等待图片超时({timeout}ms): {template_path}"
                    f"（期间最佳相似度 {best_conf:.2f}，阈值 {threshold}，"
                    f"可考虑{'降低阈值' if best_conf > 0.5 else '重新截取模板'}）")
            self._sleep(200)

    def _do_ocr_click(self, p: dict):
        target = p.get("text", "")
        if not target:
            raise RuntimeError("OCR 目标文字为空")
        timeout = int(p.get("timeout_ms", 5000))
        wait = bool(p.get("wait", False))  # 默认即时判断：只识别一次；True=等待出现直到超时
        match_mode = p.get("match_mode", "contains")
        deadline = time.time() + timeout / 1000.0
        while not self.stopped:
            img = self._screenshot()
            items = ocr_engine.recognize(img)
            pos = self._match_text(items, target, match_mode)
            if pos:
                cx, cy = pos
                tx, ty = cx + int(p.get("offset_x", 0)), cy + int(p.get("offset_y", 0))
                self.log("info", f"找到文字「{target}」@ ({cx}, {cy})")
                if p.get("click", True):
                    sx, sy = self._to_screen(tx, ty)
                    inp.click(sx, sy, p.get("button", "left"))
                    self.log("info", f"点击文字 -> ({tx}, {ty})")
                return
            if not wait:
                raise RuntimeError(
                    f"未找到文字「{target}」（即时判断，当前识别到: {self._seen_text(items)}）")
            if time.time() >= deadline:
                raise RuntimeError(
                    f"等待文字超时({timeout}ms): 「{target}」"
                    f"（当前识别到: {self._seen_text(items)}）")
            self._sleep(300)

    @staticmethod
    def _match_text(items: list[dict], target: str, match_mode: str) -> tuple[int, int] | None:
        target = target.strip()
        for item in items:
            text = item["text"].strip()
            if (match_mode == "exact" and text == target) or \
               (match_mode != "exact" and target in text):
                return item["center"]
        return None

    @staticmethod
    def _seen_text(items: list[dict], limit: int = 30) -> str:
        if not items:
            return "无文字"
        return "、".join(i["text"] for i in items[:limit])

    def _do_color_click(self, p: dict):
        """找颜色点击：在窗口画面中查找目标颜色的最大色块，点击其中心。"""
        color = p.get("color", "#FF0000")
        tol = int(p.get("tolerance", 30))
        min_area = int(p.get("min_area", 8) or 8)
        timeout = int(p.get("timeout_ms", 5000))
        wait = bool(p.get("wait", False))  # 默认即时判断：只识别一次；True=等待出现直到超时
        deadline = time.time() + timeout / 1000.0
        best_area = 0
        while not self.stopped:
            img = self._screenshot()
            hit = image_matcher.find_color(img, color, tol, min_area)
            if hit:
                cx, cy, area = hit
                tx, ty = cx + int(p.get("offset_x", 0)), cy + int(p.get("offset_y", 0))
                self.log("info", f"找到颜色 {color}（色块 {area}px）@ ({cx}, {cy})")
                if p.get("click", True):
                    sx, sy = self._to_screen(tx, ty)
                    inp.click(sx, sy, p.get("button", "left"))
                    self.log("info", f"点击颜色 -> ({tx}, {ty})")
                return
            best_area = max(best_area, image_matcher.max_color_area(img, color, tol))
            if not wait:
                raise RuntimeError(
                    f"未找到颜色 {color}（即时判断，容差 {tol}，"
                    f"当前最大色块 {best_area}px，要求≥{min_area}px）")
            if time.time() >= deadline:
                raise RuntimeError(
                    f"等待颜色超时({timeout}ms): {color}"
                    f"（容差 {tol}，期间最大色块 {best_area}px，要求≥{min_area}px）")
            self._sleep(250)

    def _do_wait_image(self, p: dict):
        template = image_matcher.load_template(p.get("template", ""))
        if template is None:
            raise RuntimeError(f"模板图不存在: {p.get('template')}")
        threshold = float(p.get("threshold", 0.8))
        timeout = int(p.get("timeout_ms", 10000))
        disappear = bool(p.get("disappear", False))
        deadline = time.time() + timeout / 1000.0
        while not self.stopped:
            img = self._screenshot()
            hit = image_matcher.match_template(img, template, threshold)
            if (hit is not None) != disappear:
                self.log("info", f"图片已{'消失' if disappear else '出现'}")
                return
            if time.time() >= deadline:
                raise RuntimeError(f"等待图片{'消失' if disappear else '出现'}超时({timeout}ms)")
            self._sleep(250)

    def _do_wait_text(self, p: dict):
        target = p.get("text", "")
        timeout = int(p.get("timeout_ms", 10000))
        match_mode = p.get("match_mode", "contains")
        disappear = bool(p.get("disappear", False))
        deadline = time.time() + timeout / 1000.0
        while not self.stopped:
            img = self._screenshot()
            items = ocr_engine.recognize(img)
            pos = self._match_text(items, target, match_mode)
            if (pos is not None) != disappear:
                self.log("info", f"文字「{target}」已{'消失' if disappear else '出现'}")
                return
            if time.time() >= deadline:
                raise RuntimeError(
                    f"等待文字「{target}」{'消失' if disappear else '出现'}超时({timeout}ms)"
                    f"（当前识别到: {self._seen_text(items)}）")
            self._sleep(350)
