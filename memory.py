import hashlib
import io
import json
import re
import sqlite3
import wave
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from functools import cache
from pathlib import Path

import numpy as np
from PIL import Image, ImageOps
from pydantic import BaseModel, ConfigDict, Field
from typing import Literal

import highlights

ROOT = Path(__file__).resolve().parent
DATABASE = ROOT / "data" / "memories.db"
MODELS = ROOT / "models"
ASR_FILES = {
    "model.int8.onnx": (239233841, "c71f0ce00bec95b07744e116345e33d8cbbe08cef896382cf907bf4b51a2cd51"),
    "tokens.txt": (315894, "f449eb28dc567533d7fa59be34e2abca8784f771850c78a47fb731a31429a1dc"),
}
ZONE = timezone(timedelta(hours=8))
Kind = Literal["person", "exhibit", "idea"]
LABELS = {"person": "人物", "exhibit": "展品", "idea": "灵感"}


class Task(BaseModel):
    text: str = Field(min_length=1, max_length=300)
    done: bool = False


class Card(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    kind: Kind
    title: str = Field(default="", max_length=120)
    note: str = Field(default="", max_length=12000)
    tasks: list[Task] = Field(default_factory=list, max_length=40)


@contextmanager
def database():
    DATABASE.parent.mkdir(exist_ok=True)
    connection = sqlite3.connect(DATABASE, timeout=10)
    connection.execute("PRAGMA secure_delete=ON")
    connection.row_factory = sqlite3.Row
    try:
        with connection:
            yield connection
    finally:
        connection.close()


def initialize():
    with database() as connection:
        connection.executescript("""
            CREATE TABLE IF NOT EXISTS memories(
                id TEXT PRIMARY KEY, at TEXT NOT NULL, source TEXT NOT NULL,
                kind TEXT NOT NULL, title TEXT NOT NULL, note TEXT NOT NULL,
                tasks TEXT NOT NULL, marks TEXT NOT NULL, transcript TEXT NOT NULL DEFAULT '',
                duration REAL NOT NULL, status TEXT NOT NULL, revision INTEGER NOT NULL DEFAULT 1
            );
            CREATE TABLE IF NOT EXISTS media(id TEXT PRIMARY KEY, photo BLOB, pcm BLOB);
            CREATE TABLE IF NOT EXISTS receipts(id TEXT PRIMARY KEY);
        """)
        columns = {row["name"] for row in connection.execute("PRAGMA table_info(memories)")}
        if "highlights" not in columns:
            connection.execute("ALTER TABLE memories ADD COLUMN highlights TEXT")


def photo_bytes(data):
    if not data:
        return None
    if len(data) > 10 * 1024**2:
        raise ValueError("照片不能超过 10 MB")
    with Image.open(io.BytesIO(data), formats=("JPEG", "PNG", "WEBP")) as photo:
        if photo.width * photo.height > 25000000:
            raise ValueError("照片分辨率过高")
        photo.thumbnail((1800, 1800))
        photo = ImageOps.exif_transpose(photo).convert("RGB")
        buffer = io.BytesIO()
        photo.save(buffer, "JPEG", quality=90)
        return buffer.getvalue()


def wav_bytes(pcm):
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as output:
        output.setparams((1, 2, 16000, 0, "NONE", ""))
        output.writeframes(pcm)
    return buffer.getvalue()


def pack_tasks(tasks):
    return json.dumps([task.model_dump() for task in tasks], ensure_ascii=False)


def received(key):
    with database() as connection:
        return connection.execute("SELECT 1 FROM receipts WHERE id=?", (key,)).fetchone() is not None


def insert(key, card, at, source, photo=None, pcm=None, marks=()):
    if not (photo or pcm or card.title or card.note or card.tasks):
        raise ValueError("请先添加内容")
    if pcm and (len(pcm) % 2 or len(pcm) > 610 * 32000):
        raise ValueError("录音格式或时长无效")
    duration = len(pcm) / 32000 if pcm else 0
    selection = None
    if pcm and card.kind in ("person", "exhibit"):
        selection = json.dumps({"original": duration, "clips": []})
    title = card.title or card.note[:24] or f"{LABELS[card.kind]} · {at:%H:%M}"
    with database() as connection:
        if source == "PineaCAM":
            added = connection.execute("INSERT OR IGNORE INTO receipts VALUES (?)", (key,))
            if not added.rowcount:
                return
        connection.execute("""INSERT INTO memories
            (id,at,source,kind,title,note,tasks,marks,duration,status,highlights)
            VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
            (key, at.astimezone(ZONE).isoformat(timespec="seconds"), source, card.kind,
             title, card.note, pack_tasks(card.tasks), json.dumps(marks), duration,
             "pending" if pcm else "ready", selection))
        connection.execute("INSERT INTO media VALUES (?,?,?)", (key, photo_bytes(photo), pcm))


def records():
    with database() as connection:
        rows = connection.execute("""SELECT memories.*, photo IS NOT NULL AS photo
            FROM memories JOIN media USING(id) ORDER BY at DESC, memories.rowid DESC""")
        return [dict(row) | {"tasks": json.loads(row["tasks"]), "marks": json.loads(row["marks"]),
                             "highlights": json.loads(row["highlights"]) if row["highlights"] else None,
                             "photo": bool(row["photo"])} for row in rows]


def extract(kind, text):
    pieces = [part.strip() for part in re.split(r"[。？！；\n!?;]+", text) if part.strip()]
    follow = re.compile(r"待办|记得|答应|约好|回头|跟进|联系|发给|发一?份|提醒|明天|下周|今晚|之后要|需要我|别忘")
    actions = list(dict.fromkeys(part[:300] for part in pieces if follow.search(part)))[:8]
    title = ""
    if kind == "person":
        match = re.search(r"(?:他叫|她叫|名字是|认识了|我叫|姓名[：:])\s*([\u4e00-\u9fff]{2,4}|[A-Za-z]{2,20})(?=[，。！？、\s,]|$)", text)
        if match:
            title = match.group(1)
    summary = "。".join(pieces[:3])[:240]
    return Card(kind=kind, title=title, note=summary,
                tasks=[Task(text=entry) for entry in actions])


def model_ready():
    return all((MODELS / name).is_file() and (MODELS / name).stat().st_size == size
               for name, (size, digest) in ASR_FILES.items())


@cache
def recognizer():
    import sherpa_onnx

    for name, (size, digest) in ASR_FILES.items():
        with (MODELS / name).open("rb") as stream:
            if hashlib.file_digest(stream, "sha256").hexdigest() != digest:
                raise ValueError("语音模型校验失败")
    return sherpa_onnx.OfflineRecognizer.from_sense_voice(
        model=str(MODELS / "model.int8.onnx"), tokens=str(MODELS / "tokens.txt"),
        num_threads=3, use_itn=True, language="auto")


def transcribe(pcm, *, timed=False):
    engine = recognizer()
    samples = np.frombuffer(pcm, dtype="<i2").astype("float32") / 32768
    parts = []
    start = 0
    while start < len(samples):
        end = min(len(samples), start + 25 * 16000)
        if end < len(samples):
            window = samples[end - 5 * 16000:end].reshape(-1, 1600)
            quietest = int(np.abs(window).mean(axis=1).argmin())
            end = end - 5 * 16000 + quietest * 1600 + 800
        clip = samples[start:end]
        offset = start / 16000
        start = end
        if len(clip) < 3200 or np.abs(clip).max() < 0.001:
            continue
        stream = engine.create_stream()
        stream.accept_waveform(16000, clip)
        engine.decode_stream(stream)
        text = re.sub(r"<\|[^>]*\|>", "", stream.result.text).strip()
        if text:
            if timed:
                parts.extend(highlights.sentences(stream.result, offset, end / 16000))
            else:
                parts.append(text)
    return parts if timed else "\n".join(parts)


def process_recording():
    with database() as connection:
        row = connection.execute("""SELECT memories.*,pcm FROM memories JOIN media USING(id)
            WHERE status='pending' ORDER BY at LIMIT 1""").fetchone()
    if not row:
        return False
    text = ""
    selection = row["highlights"]
    marks = json.loads(row["marks"])
    pcm = row["pcm"]
    status = "failed"
    try:
        if selection:
            parts = transcribe(pcm, timed=True)
            if not parts and not marks and np.abs(np.frombuffer(pcm, dtype="<i2").astype("int32")).max() >= 33:
                status = "silent"
            else:
                status = "filter_failed"
                pcm, text, marks, clips = highlights.condense(row["kind"], pcm, parts, marks)
                selection = json.dumps({"original": row["duration"], "clips": clips})
                status = "ready"
        else:
            text = transcribe(pcm)
            status = "ready" if text else "silent"
    except Exception as error:
        print("重点筛选失败:" if status == "filter_failed" else "转写失败:", type(error).__name__, flush=True)
    card = extract(row["kind"], text)
    with database() as connection:
        default_title = f"{LABELS[row['kind']]} · {row['at'][11:16]}"
        updated = connection.execute("""UPDATE memories SET transcript=?,status=?,revision=revision+1,
            title=CASE WHEN title=? AND ?!='' THEN ? ELSE title END,
            note=CASE WHEN note='' THEN ? ELSE note END,
            tasks=CASE WHEN tasks='[]' THEN ? ELSE tasks END,
            duration=?,marks=?,highlights=?
            WHERE id=? AND status='pending' AND revision=?""",
            (text, status, default_title, card.title, card.title, card.note, pack_tasks(card.tasks),
             len(pcm) / 32000 if pcm else 0, json.dumps(marks), selection, row["id"], row["revision"]))
        if updated.rowcount and selection and status == "ready":
            connection.execute("UPDATE media SET pcm=? WHERE id=?", (pcm, row["id"]))
    return True


def find_matches(question, rows):
    query = question.strip().lower()
    if not query:
        return []
    if "今天" in query or "今日" in query or "昨天" in query:
        day = datetime.now(ZONE).date() - timedelta(days=int("昨天" in query))
        rows = [row for row in rows if row["at"].startswith(day.isoformat())]
    wants_tasks = re.search("待办|答应|跟进|要做|要发|承诺|没做|没完成", query)
    term = re.sub("今天|今日|昨天|那个|什么|怎么|哪[些个]|答应|待办|跟进|还有|叫做|认识|要做|要发|我|了|的|是|谁|吗|叫|在|做|人|[？?，。 ]", " ", query)
    words = re.findall(r"[\u4e00-\u9fff]+|[a-z0-9+#]+", term)
    tokens = {part[index:index+2] for part in words for index in range(len(part)-1)}
    scores = []
    for row in rows:
        actions = " ".join(task["text"] for task in row["tasks"] if not task["done"])
        content = " ".join([row["title"], row["note"], row["transcript"], actions, LABELS[row["kind"]]]).lower()
        score = sum(4 for word in words if word in content)
        score += sum(1 for part in tokens if part in content)
        if wants_tasks and actions:
            score += 3
        if not words and not wants_tasks and row["kind"] == "person" and re.search("谁|认识", query):
            score += 1
        if score:
            scores.append((score, row))
    return [row for score, row in sorted(scores, key=lambda pair: -pair[0])[:20]]
