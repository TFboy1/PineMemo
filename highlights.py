import hashlib
import math
import re
from functools import cache
from pathlib import Path
from typing import NamedTuple

MODEL = Path(__file__).resolve().parent / "models" / "qwen.gguf"
DIGEST = "74a4da8c9fdbcd15bd1f6d01d621410d31c6fc00986f5eb687824e7b93d7a9db"
RATE = 16000


class Sentence(NamedTuple):
    start: float
    end: float
    text: str


def sentences(result, start, end):
    tokens = [(word.replace("▁", " "), start + float(stamp))
              for word, stamp in zip(result.tokens, result.timestamps, strict=True)
              if not word.startswith("<|")]
    if not tokens:
        raise ValueError("无法定位录音时间")
    begin = 0
    for index, (word, stamp) in enumerate(tokens):
        last = index + 1 == len(tokens)
        following = end if last else tokens[index + 1][1]
        first = tokens[begin][1]
        if not (last or following - stamp >= 0.8 or stamp - first >= 10
                or word.endswith(("。", "！", "？", "!", "?", "；"))
                or (stamp - first > 3 and word.endswith(("，", ",")))):
            continue
        text = "".join(item[0] for item in tokens[begin:index + 1]).strip()
        if re.search(r"\w", text) and first < end:
            yield Sentence(first, min(end, stamp + 0.38, following + 0.06), text)
        begin = index + 1


@cache
def language_model():
    from llama_cpp import Llama

    with MODEL.open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != DIGEST:
            raise ValueError("重点筛选模型校验失败")
    return Llama(model_path=str(MODEL), n_ctx=2048, n_threads=4, n_batch=256, verbose=False)


def relevance(model, topic, text):
    from llama_cpp import LogitsProcessorList

    yes, no = [model.tokenize(word.encode(), add_bos=False)[0] for word in ("是", "否")]
    difference = []

    def compare(tokens, logits):
        difference.append(float(logits[yes] - logits[no]))
        return logits

    prompt = ("<|im_start|>system\n你是一个问答助手。<|im_end|>\n<|im_start|>user\n"
              f"判断这段话是否提及{topic}，是则回答是，否则回答否。\n原话："
              + text.replace("<|", "") + "<|im_end|>\n<|im_start|>assistant\n")
    model(prompt, logits_processor=LogitsProcessorList([compare]), max_tokens=1, temperature=0)
    if not difference or not math.isfinite(difference[0]):
        raise ValueError("模型未返回有效分数")
    return difference[0]


def choose(kind, parts):
    topic = ("姓名、职业、工作、项目、团队、需求、联系方式或合作约定" if kind == "person"
             else "产品、功能、具体参数、技术、价格、展台位置或展览项目")
    casual = "寒暄、问候、打招呼、吃饭、天气、闲聊、道别、感谢或语气词"
    anchors = (r"我叫|他叫|她叫|加.{0,3}微信|联系方式|发给[你他她]|约好|答应|面试时间" if kind == "person"
               else r"展位|展台|售价|报价|续航|型号|采购价|保修期")
    model = language_model()
    scores = {}
    seen = set()
    for index, part in enumerate(parts):
        normalized = re.sub(r"\W", "", part.text).casefold()
        if normalized in seen or not normalized or re.fullmatch(r"[嗯哦啊对好是呀哎哈唉诶]+", normalized):
            continue
        seen.add(normalized)
        scores[index] = relevance(model, topic, part.text)
    selected = set()
    for index, score in scores.items():
        text = parts[index].text
        if re.search(anchors, text) or score - relevance(model, casual, text) > 0.15:
            selected.add(index)
    return selected


def condense(kind, pcm, parts, marks):
    duration = len(pcm) / (RATE * 2)
    selected = choose(kind, parts) if parts else set()
    marks = sorted({min(duration, mark) for mark in marks if mark >= 0})
    ranges = [(max(0, mark - 5), min(duration, mark + 3)) for mark in marks]
    for index, part in enumerate(parts):
        if any(part.start < right and part.end > left for left, right in ranges):
            selected.add(index)
    text = "\n".join(parts[index].text for index in sorted(selected))
    ranges.extend((max(0, parts[index].start - 0.16), min(duration, parts[index].end + 0.08))
                  for index in selected)
    merged = []
    for left, right in sorted(ranges):
        if right <= left:
            continue
        if merged and left <= merged[-1][1] + 0.1:
            merged[-1][1] = max(merged[-1][1], right)
        else:
            merged.append([left, right])
    audio = bytearray()
    clips = []
    mapped = []
    for left, right in merged:
        offset = len(audio) / (RATE * 2)
        clips.append({"start": round(left, 2), "end": round(right, 2), "offset": offset})
        mapped.extend(round(offset + mark - left, 2) for mark in marks if left <= mark <= right)
        audio.extend(pcm[round(left * RATE) * 2:round(right * RATE) * 2])
    return bytes(audio) or None, text, mapped, clips
