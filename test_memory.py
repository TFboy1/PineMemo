import base64
import io
import json
import os
import tempfile
import unittest
import uuid
import wave
from pathlib import Path
from unittest.mock import patch

import httpx
from fastapi.testclient import TestClient

import bridge
import highlights
import main
import memory


class MemoryTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        override = patch.object(memory, "DATABASE", Path(temp.name) / "test.db")
        override.start()
        self.addCleanup(override.stop)
        memory.initialize()
        self.client = TestClient(main.app, headers={"X-PineMemo": "1"})
        self.addCleanup(self.client.close)

    def test_contact_followup_and_revision(self):
        payload = {"kind": "person", "title": "小林", "note": "开发机器人。明天把资料发给他。",
                   "photo_data": base64.b64encode((memory.ROOT / "board/icon.png").read_bytes()).decode()}
        self.assertEqual(TestClient(main.app).post("/api/memories", json=payload).status_code, 403)
        key = self.client.post("/api/memories", json=payload).json()["id"]
        url = "/api/memories/" + key
        self.assertTrue(self.client.get(url + "/photo").content.startswith(b"\xff\xd8"))
        result = self.client.post("/api/recall", json={"mode": "search", "question": "今天那个做机器人的人叫什么？"})
        self.assertEqual(result.json()["ids"], [key])
        row = self.client.get("/api/memories").json()[0]
        self.assertEqual(row["tasks"][0]["text"], "明天把资料发给他")
        row["tasks"][0]["done"] = True
        update = dict(kind="person", title="林同学", note=row["note"], tasks=row["tasks"], revision=1)
        self.assertEqual(self.client.put(url, json=update).status_code, 200)
        self.assertEqual(self.client.put(url, json=update).status_code, 409)
        self.assertTrue(memory.records()[0]["tasks"][0]["done"])
        self.assertEqual(self.client.delete(url + "?revision=2").status_code, 200)
        self.assertEqual(self.client.get(url + "/photo").status_code, 404)
        self.assertFalse(memory.records())

    def test_audio_and_retry(self):
        payload = {"kind": "idea", "audio_data": base64.b64encode(bytes(32000)).decode()}
        key = self.client.post("/api/memories", json=payload).json()["id"]
        url = "/api/memories/" + key
        with patch.object(memory, "transcribe", side_effect=FileNotFoundError):
            memory.process_recording()
        self.assertEqual(memory.records()[0]["status"], "failed")
        with wave.open(io.BytesIO(self.client.get(url + "/audio").content)) as stream:
            self.assertEqual(stream.getnframes(), 16000)
        self.assertEqual(self.client.post(url + "/retry").status_code, 200)
        with patch.object(memory, "transcribe", return_value="语音备忘。"):
            memory.process_recording()
        row = memory.records()[0]
        self.assertEqual(row["transcript"], "语音备忘。")
        self.client.put(url, json=dict(kind="idea", title="测试", revision=row["revision"], remove_audio=True))
        self.assertEqual(self.client.get(url + "/audio").status_code, 404)
        self.assertEqual(memory.records()[0]["transcript"], "语音备忘。")

    def test_highlights_and_manual_marks(self):
        pcm = b"".join(bytes([part, 0]) * 16000 for part in range(30))
        parts = [highlights.Sentence(0, 2, "今天天气不错。"),
                 highlights.Sentence(5, 7, "他叫小陈。"),
                 highlights.Sentence(11, 13, "去吃饭吧。"),
                 highlights.Sentence(20, 22, "明天发给他方案。")]
        now = memory.datetime.now(memory.ZONE)
        memory.insert("guest", memory.Card(kind="person"), now, "PineaCAM", pcm=pcm, marks=[21])
        with patch.object(memory, "transcribe", return_value=parts), patch.object(highlights, "choose", return_value={1}):
            memory.process_recording()
        row = memory.records()[0]
        self.assertEqual(row["transcript"], "他叫小陈。\n明天发给他方案。")
        self.assertEqual(row["title"], "小陈")
        self.assertEqual(row["tasks"][0]["text"], "明天发给他方案")
        self.assertEqual(row["highlights"]["original"], 30)
        self.assertEqual(len(row["highlights"]["clips"]), 2)
        self.assertLess(row["duration"], 12)
        audio = main.blob("guest", "audio")
        self.assertNotIn(bytes([11, 0]) * 16000, audio)
        self.assertEqual(audio[round(row["marks"][0] * 32000)], 21)
        self.assertFalse(memory.find_matches("天气", [row]))

    def test_filter_error_and_empty_result(self):
        pcm = bytes([70, 0]) * 16000
        memory.insert("booth", memory.Card(kind="exhibit", title="手填标题"),
                      memory.datetime.now(memory.ZONE), "手记", pcm=pcm)
        parts = [highlights.Sentence(0, 1, "大家好。")]
        with patch.object(memory, "transcribe", return_value=parts):
            with patch.object(highlights, "choose", side_effect=ValueError):
                memory.process_recording()
            self.assertEqual(memory.records()[0]["status"], "filter_failed")
            self.assertEqual(main.blob("booth", "audio"), pcm)
            self.assertEqual(self.client.post("/api/memories/booth/retry").status_code, 200)
            with patch.object(highlights, "choose", return_value=set()) as select:
                memory.process_recording()
            select.assert_called_once_with("exhibit", parts)
        row = memory.records()[0]
        self.assertEqual(row["status"], "ready")
        self.assertEqual(row["title"], "手填标题")
        self.assertEqual((row["duration"], row["transcript"]), (0, ""))
        self.assertEqual(self.client.get("/api/memories/booth/audio").status_code, 404)

    def test_selection_does_not_restore_deleted_audio(self):
        memory.insert("edited", memory.Card(kind="person"), memory.datetime.now(memory.ZONE),
                      "手记", pcm=bytes(64000))

        def edit_during_inference(kind, parts):
            main.edit("edited", main.Entry(kind=kind, title="保留文字", remove_audio=True, revision=1))
            return {0}

        with patch.object(memory, "transcribe", return_value=[highlights.Sentence(0, 1, "发资料")]), \
                patch.object(highlights, "choose", side_effect=edit_during_inference):
            memory.process_recording()
        self.assertEqual(memory.records()[0]["duration"], 0)
        self.assertEqual(self.client.get("/api/memories/edited/audio").status_code, 404)

    @unittest.skipUnless(highlights.MODEL.exists(), "未安装本地 Qwen 模型")
    def test_local_model_selects_information_not_greetings(self):
        examples = {
            "person": ["你好，很高兴见到你。", "我现在需要一名会前端开发的队友，", "明天我把项目方案发给你"],
            "exhibit": ["各位来宾下午好。", "这款智能眼镜可以离线识别文字，", "续航8小时，"],
        }
        for kind, lines in examples.items():
            with self.subTest(kind=kind):
                parts = [highlights.Sentence(index * 3, index * 3 + 2, line) for index, line in enumerate(lines)]
                self.assertEqual(highlights.choose(kind, parts), {1, 2})

    def test_cloud_opt_in(self):
        payload = {"kind": "exhibit", "title": "机械手", "note": "A3 展位",
                   "photo_data": base64.b64encode((memory.ROOT / "board/icon.png").read_bytes()).decode()}
        with patch.object(main.httpx, "post") as remote:
            key = self.client.post("/api/memories", json=payload).json()["id"]
            self.client.post("/api/recall", json={"mode": "search", "question": "机械手"})
            remote.assert_not_called()
            message = {"content": '{"title":"机械手","note":"A3","tasks":["回访"]}'}
            remote.return_value = httpx.Response(200, json={"choices": [{"message": message}]},
                                                  request=httpx.Request("POST", "https://api.modelbest.cn"))
            action = {"mode": "organize", "key": key}
            response = self.client.post("/api/recall", json=action, headers={"X-Map-Key": "mock"})
            self.assertEqual(response.json()["suggestion"]["tasks"][0]["text"], "回访")
            self.assertNotIn("image/jpeg", str(remote.call_args))
            self.client.post("/api/recall", json=dict(action, include_photo=True), headers={"X-Map-Key": "mock"})
            self.assertIn("image/jpeg", str(remote.call_args))
            self.assertEqual(memory.records()[0]["note"], "A3 展位")

    @unittest.skipUnless(os.getenv("PINEA_TEST_IP"), "未指定真机 IP")
    def test_board_auto_capture(self):
        code = """
import json, os, tempfile
from pathlib import Path
from types import SimpleNamespace
import main

samples = iter(['pinememo/icon.png', 'face_emotion/assets/face_emotion_neutral.jpg',
                'face_landmarks/assets/face_landmarks_demo.jpg', 'pinememo/icon.png'])
def read_frame():
    return main.image.load('/maixapp/apps/' + next(samples)).resize(640, 480, main.image.Fit.FIT_CONTAIN)

events = iter([(0, 0, False), (120, 420, True), (0, 0, False), (480, 420, True)])
clock = iter([0, 0.4, 1.1, 2.5, 3])
main.time = SimpleNamespace(time=main.time.time, monotonic=clock.__next__, sleep=lambda delay: None)
main.camera = SimpleNamespace(Camera=lambda *args: SimpleNamespace(read=read_frame, close=lambda: None))
main.audio = SimpleNamespace(Recorder=lambda **kw: SimpleNamespace(record=lambda: bytes(3200), finish=lambda: None))
main.image.load_font("cn", "/maixapp/share/font/SourceHanSansCN-Regular.otf", 26)
main.image.set_default_font("cn")
with main.BUSY.open("x", encoding="utf-8") as lock:
    lock.write(str(os.getpid()))
try:
    with tempfile.TemporaryDirectory() as temp:
        main.QUEUE = Path(temp)
        result = main.capture(SimpleNamespace(show=lambda frame: None), SimpleNamespace(read=events.__next__), 'person')
        assert 'AI' in result, result
        record, = main.QUEUE.glob('*.json')
        item = json.loads(record.read_text(encoding='utf-8'))
        assert item['marks'] == [1] and item['sizes']['.pcm'] == 12800
        assert len(list(main.QUEUE.glob('*.jpg'))) == 1
        assert record.with_suffix('.jpg').stat().st_size == item['sizes']['.jpg']
finally:
    main.BUSY.unlink(missing_ok=True)
"""
        with bridge.connect(os.environ["PINEA_TEST_IP"], os.environ["PINEA_PASSWORD"]) as client:
            with client.open_sftp() as remote:
                if "busy" in remote.listdir("/maixapp/modelbest/run"):
                    self.skipTest("板子正在采集，不打断")
            _, output, errors = client.exec_command("cd /maixapp/apps/pinememo && python3 - <<'PY'\n" + code + "\nPY", timeout=40)
            logs = output.read().decode("utf-8")
            self.assertEqual(output.channel.recv_exit_status(), 0, logs[-500:] + errors.read().decode("utf-8"))

    @unittest.skipUnless(os.getenv("PINEA_TEST_IP"), "未指定真机 IP")
    def test_board_transfer(self):
        key = uuid.uuid4().hex
        staging = "/tmp/pinememo-test-" + key
        with wave.open(str(memory.MODELS / "zh.wav")) as sample:
            pcm = sample.readframes(sample.getnframes())
        with bridge.connect(os.environ["PINEA_TEST_IP"], os.environ["PINEA_PASSWORD"]) as client, \
                client.open_sftp() as remote, patch.object(bridge, "QUEUE", staging):
            remote.mkdir(staging, mode=0o700)
            try:
                with remote.open(staging + "/" + key + ".pcm", "wb") as stream:
                    stream.write(pcm)
                code = f"""
import main, json, time
from pathlib import Path
stem = Path('{staging}/{key}')
stem.with_suffix('.draft').write_text(json.dumps(dict(time=int(time.time()),kind='exhibit',marks=[2])),encoding='utf-8')
frame = main.image.Image(640,480,bg=main.MINT)
stem.with_suffix('.jpg').write_bytes(frame.to_jpeg(90).to_bytes())
assert main.publish(stem)
"""
                _, output, errors = client.exec_command("cd /maixapp/apps/pinememo && python3 - <<'PY'\n" + code + "\nPY", timeout=20)
                self.assertEqual(output.channel.recv_exit_status(), 0, errors.read().decode())
                bridge.receive(remote, key + ".json")
                self.assertEqual(remote.listdir(staging), [])
                self.assertTrue(memory.process_recording())
                row = memory.records()[0]
                self.assertEqual(row["status"], "ready")
                self.assertEqual(row["marks"], [2])
                self.assertEqual(main.blob(key, "audio"), pcm)
                self.assertTrue(main.blob(key, "photo"))
                self.assertIn("早上", row["transcript"])
                self.client.delete(f"/api/memories/{key}?revision={row['revision']}")
                bridge.receive(remote, key + ".json")
                self.assertEqual(memory.records(), [])
            finally:
                for suffix in (".pcm", ".jpg", ".draft", ".json", ".part"):
                    try:
                        remote.remove(staging + "/" + key + suffix)
                    except FileNotFoundError:
                        pass
                remote.rmdir(staging)


if __name__ == "__main__":
    unittest.main()
