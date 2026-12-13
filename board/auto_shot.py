import re
import subprocess
import sys
from pathlib import Path

from maix import app, image, nn


def choose_portrait():
    app.get_sys_config_kv("npu", "ai_isp", "1")
    app.set_sys_config_kv("npu", "ai_isp", "0", False)
    pair = image.from_bytes(512, 256, image.Format.FMT_RGB888, sys.stdin.buffer.read())
    model = nn.SmolVLM("/root/models/smolvlm-256m-instruct-maixcam2/model.mud")
    tokens = []

    def on_reply(engine, response):
        tokens.append(response.msg_new)
        if len(tokens) >= 12:
            engine.cancel()

    try:
        model.post_config.enable_top_k_sampling = True
        model.post_config.top_k = 1
        model.set_reply_callback(on_reply)
        model.set_system_prompt("You are a photo editor. Respond with one word.")
        model.set_image(pair, image.Fit.FIT_CONTAIN)
        model.send("Which portrait shows a sharper, well-lit, unobstructed face with open eyes? "
                   "Choose the better profile picture. Reply only Left or Right.")
        choices = set(re.findall(r"\b(left|right)\b", "".join(tokens).lower()))
        if len(choices) == 1:
            print("PORTRAIT=" + choices.pop(), flush=True)
    finally:
        model.unload()


if __name__ == "__main__":
    choose_portrait()
    sys.exit(0)


import cv2
import numpy as np


def quality(rgb):
    gray = cv2.cvtColor(cv2.resize(rgb, (144, 144), interpolation=cv2.INTER_AREA), cv2.COLOR_RGB2GRAY)
    exposure = max(0, 1 - abs(float(gray.mean()) - 130) / 115)
    sharpness = cv2.Laplacian(gray, cv2.CV_16S).var()
    if sharpness < 12 or exposure < 0.12:
        return 0
    return 0.6 * min(sharpness / 600, 1) + 0.4 * exposure


def portrait(rgb, faces):
    if not faces or faces[0].w < 60:
        return None
    face = faces[0]
    height, width = rgb.shape[:2]
    left, top = face.x, face.y
    if min(left, top, width - left - face.w, height - top - face.h) < 3:
        return None
    if len(faces) > 1 and faces[1].w >= face.w * 0.6:
        return None
    score = quality(rgb[top:top + face.h, left:left + face.w])
    if not score:
        return None
    center = left + face.w // 2
    size = min(height, width, int(max(face.w, face.h) * 1.75))
    start = max(0, min(width - size, center - size // 2))
    upper = max(0, min(height - size, top + face.h // 2 - size // 2))
    for other in list(faces)[1:]:
        if (other.x < start + size and other.x + other.w > start
                and other.y < upper + size and other.y + other.h > upper):
            return None
    eyes = face.points[:4]
    level = len(eyes) == 4 and min(eyes) >= 0 and abs(eyes[1] - eyes[3]) < face.h * 0.1
    score += face.score * 0.4 + min(0.25, face.w / width) + (0.2 if level else 0)
    return score, rgb[upper:upper + size, start:start + size]


class AutoShot:
    def __init__(self, kind):
        self.detector = nn.YOLO11("/root/models/yolo11s_face.mud", dual_buff=False) if kind == "person" else None
        self.picks = []
        self.next_shot = 0.3
        self.hint = "请将一位朋友放入画面" if self.detector else "对准展品，保持稳定"

    def observe(self, frame, elapsed):
        if elapsed < self.next_shot:
            return
        self.next_shot = elapsed + 0.65
        rgb = image.image2cv(frame, ensure_bgr=False, copy=False)
        if self.detector:
            faces = self.detector.detect(frame, conf_th=0.56, iou_th=0.45, sort=1)
            candidate = portrait(rgb, faces)
            if candidate is None:
                if not self.picks:
                    self.hint = "请单人入镜" if len(faces) > 1 else "靠近镜头，保持清晰"
                return
            score, crop = candidate
        else:
            score, crop = quality(rgb), rgb
            if not score:
                return
        limit = 2 if self.detector else 1
        if len(self.picks) == limit and score <= self.picks[-1][0]:
            return
        if any(elapsed - stamp < 1.2 and score <= value for value, stamp, _ in self.picks):
            return
        self.picks = [item for item in self.picks if elapsed - item[1] >= 1.2]
        self.picks.append((score, elapsed, crop.copy()))
        self.picks.sort(key=lambda item: item[0], reverse=True)
        self.picks = self.picks[:limit]
        self.hint = "已抓拍，继续优选" if len(self.picks) == 1 else "已有候选，结束后 AI 选片"

    def save(self, stem):
        self.detector = None
        if not self.picks:
            return "无清晰画面，仅保留录音"
        selected = 0
        result = "已保存 · 自动抓拍"
        if len(self.picks) == 2:
            pair = np.hstack([cv2.resize(item[2], (256, 256)) for item in self.picks])
            try:
                process = subprocess.run([sys.executable, str(Path(__file__).resolve())],
                                         input=pair.tobytes(), capture_output=True, timeout=22, check=True)
                match = re.search(rb"PORTRAIT=(left|right)", process.stdout)
                if match:
                    selected = int(match[1] == b"right")
                    result = "已保存 · AI 已选定人像"
                else:
                    result = "已保存 · 按画质选片"
            except (subprocess.SubprocessError, OSError):
                result = "已保存 · 按画质选片"
        rgb = self.picks[selected][2]
        ok, jpg = cv2.imencode(".jpg", cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR), [cv2.IMWRITE_JPEG_QUALITY, 92])
        if not ok:
            raise ValueError("无法生成照片")
        temp = stem.with_suffix(".tmp")
        temp.write_bytes(jpg.tobytes())
        temp.replace(stem.with_suffix(".jpg"))
        return result
