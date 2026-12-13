import json
import os
import shutil
import time
import uuid
from pathlib import Path

from maix import app, audio, camera, display, image, touchscreen

from auto_shot import AutoShot

QUEUE = Path("/root/.pinememo")
BUSY = Path("/maixapp/modelbest/run/busy")
KINDS = {"person": "人物", "exhibit": "展品", "idea": "灵感"}
RGB = image.Color.from_rgb
PINE = RGB(21, 72, 57)
DARK = RGB(13, 42, 36)
CREAM = RGB(249, 246, 231)
MINT = RGB(188, 228, 194)
GOLD = RGB(255, 194, 110)
RED = RGB(224, 74, 55)


def label(frame, left, top, value, color=CREAM, scale=1.0):
    frame.draw_string(left, top, value, color, scale=scale, wrap=False)


def button(frame, left, top, width, title, fill=PINE, ink=CREAM, height=78):
    frame.draw_rect(left, top, width, height, fill, -1)
    size = image.string_size(title)
    label(frame, left + (width - size.width()) // 2, top + (height - 30) // 2, title, ink)


def publish(stem):
    draft = stem.with_suffix(".draft")
    sizes = {ext: stem.with_suffix(ext).stat().st_size for ext in [".jpg", ".pcm"]
             if stem.with_suffix(ext).exists() and stem.with_suffix(ext).stat().st_size}
    if not sizes:
        draft.unlink(missing_ok=True)
        stem.with_suffix(".pcm").unlink(missing_ok=True)
        return False
    item = json.loads(draft.read_text(encoding="utf-8"))
    temp = stem.with_suffix(".part")
    temp.write_text(json.dumps(dict(item, sizes=sizes)), encoding="utf-8")
    temp.replace(stem.with_suffix(".json"))
    draft.unlink(missing_ok=True)
    return True


def notice(screen, text):
    frame = image.Image(640, 480, bg=DARK)
    label(frame, 40, 172, "松忆  PineMemo", MINT, 1.2)
    label(frame, 40, 238, text)
    screen.show(frame)


def capture(screen, touch, kind):
    if shutil.disk_usage(QUEUE).free < 32 * 1024**2:
        return "空间不足，请先同步"
    stem = QUEUE / uuid.uuid4().hex
    item = {"kind": kind, "time": int(time.time()), "marks": []}
    draft = stem.with_suffix(".draft")
    draft.write_text(json.dumps(item), encoding="utf-8")
    lens = recorder = shot = None
    previous = True
    result = "录音已保存"
    notice(screen, "正在准备" + KINDS[kind] + "记录…")
    try:
        if kind != "idea":
            try:
                shot = AutoShot(kind)
                lens = camera.Camera(640, 480)
            except Exception as error:
                print("Camera setup failed:", error)
                shot = None
        with stem.with_suffix(".pcm").open("wb") as output:
            recorder = audio.Recorder(sample_rate=16000, channel=1, block=False)
            started = time.monotonic()
            while not app.need_exit():
                frame = lens.read() if lens else image.Image(640, 480, bg=PINE)
                output.write(bytes(recorder.record()))
                elapsed = time.monotonic() - started
                seconds = int(elapsed)
                left, top, pressed = touch.read()
                tap = pressed and not previous
                previous = pressed
                if elapsed >= 600 or (tap and top >= 387 and left >= 320):
                    break
                if tap and top >= 387 and left < 320:
                    if len(item["marks"]) < 100 and seconds not in item["marks"]:
                        item["marks"].append(seconds)
                        marker = stem.with_suffix(".part")
                        marker.write_text(json.dumps(item), encoding="utf-8")
                        marker.replace(draft)
                if shot:
                    try:
                        shot.observe(frame, elapsed)
                    except Exception as error:
                        print("Auto shot failed:", error)
                        shot.next_shot = 601
                        shot.hint = "选片异常，录音继续"
                frame.draw_rect(0, 0, 640, 64, DARK, -1)
                frame.draw_circle(25, 31, 10, RED, -1)
                label(frame, 47, 15, f"录音中  {seconds // 60:02d}:{seconds % 60:02d}")
                label(frame, 292, 15, KINDS[kind], MINT)
                label(frame, 484, 15, f"标记 {len(item['marks'])}", GOLD)
                if shot:
                    frame.draw_rect(0, 341, 640, 46, DARK, -1)
                    label(frame, 18, 348, shot.hint, MINT)
                else:
                    label(frame, 116, 166, "只录自己的声音" if kind == "idea" else "相机不可用，正在单独录音")
                    label(frame, 116, 224, "单段满 10 分钟自动保存", MINT)
                button(frame, 8, 393, 306, "标记重点", DARK, MINT)
                button(frame, 326, 393, 306, "结束保存", GOLD, DARK)
                screen.show(frame)
                time.sleep(0.012)
    except Exception as error:
        print("Capture failed:", error)
        result = "采集中断，已保留已有内容"
    finally:
        try:
            if recorder is not None:
                recorder.finish()
                recorder = None
            if lens is not None:
                lens.close()
                lens = None
            if shot:
                if len(shot.picks) == 2:
                    notice(screen, "录音已结束 · AI 正在选片，请稍候")
                result = shot.save(stem)
        except Exception as error:
            print("Finalize failed:", error)
            result = "照片保存异常，已保留录音"
        finally:
            if not publish(stem):
                result = "未采集到内容，请重新开始"
    return result


def run():
    os.umask(0o077)
    QUEUE.mkdir(exist_ok=True)
    for draft in QUEUE.glob("*.draft"):
        try:
            publish(draft.with_suffix(""))
        except (OSError, ValueError):
            print("Unfinished draft:", draft.name)
    image.load_font("cn", "/maixapp/share/font/SourceHanSansCN-Regular.otf", 26)
    image.set_default_font("cn")
    screen = display.Display()
    touch = touchscreen.TouchScreen()
    previous = True
    message = ""
    while not app.need_exit():
        frame = image.Image(640, 480, bg=CREAM)
        label(frame, 26, 24, "松忆  PineMemo", PINE, 1.3)
        button(frame, 508, 12, 116, "退出", PINE, CREAM, 62)
        label(frame, 26, 102, "征得同意后，点选模式立即开始", DARK)
        for index, name in enumerate(KINDS.values()):
            column = 18 + index * 206
            ink = DARK if index == 2 else CREAM
            frame.draw_rect(column, 176, 192, 132, [PINE, DARK, GOLD][index], -1)
            label(frame, column + 58, 196, name, ink, 1.35)
            hint = ["录音 + AI 选照", "录音 + 抓拍", "仅录音"][index]
            label(frame, column + (192 - image.string_size(hint).width()) // 2, 254, hint, ink)
        label(frame, 24, 344, message or "人物模式：镜头对准一位朋友即可", PINE)
        count = len(list(QUEUE.glob("*.json")))
        label(frame, 24, 405, f"待同步 {count} 条    电脑端开启后自动接收", DARK, 0.92)
        screen.show(frame)
        left, top, pressed = touch.read()
        if pressed and not previous:
            if top < 90 and left > 490:
                break
            if 176 <= top <= 308 and 18 <= left < 636:
                kind = list(KINDS)[(left - 18) // 206]
                try:
                    with BUSY.open("x", encoding="utf-8") as lock:
                        lock.write(str(os.getpid()))
                except FileExistsError:
                    message = "设备正忙，请先退出其他应用"
                else:
                    try:
                        message = capture(screen, touch, kind)
                    except OSError as error:
                        print("Storage failed:", error)
                        message = "保存异常，请检查空间后重新打开"
                    finally:
                        BUSY.unlink(missing_ok=True)
        previous = pressed
        time.sleep(0.05)


if __name__ == "__main__":
    run()
