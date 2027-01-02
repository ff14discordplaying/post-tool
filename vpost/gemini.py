"""Gemini に台本の「初稿」を書かせる(無料の範囲)。検品と仕上げは Claude が行う。

安全の決まり:
- 鍵は環境変数 GEMINI_API_KEY だけ(手元では video-ai-tool の .env から読む)。ログ・エラーに出さない。
- 鍵は URL に入れず、ヘッダーで送る。
- 送るのは、公開する動画の題材と、公開データの数字だけ。秘密・個人情報は送らない(script.SECRET で確認)。
- 返事は、台本の「材料」。Claude の検品と、決まりの検査(数字の照合など)を通ってから使う。
"""
import json
import os
import re
import urllib.error
import urllib.request
from pathlib import Path

from . import config

ENDPOINT = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
DEFAULT_MODELS = ["gemini-3.5-flash", "gemini-flash-latest"]   # 1つ目がだめ(古い・混雑)なら、次を試す


class GeminiError(Exception):
    pass


def _key() -> str:
    k = os.environ.get("GEMINI_API_KEY", "")
    if k:
        return k
    if not config.CLOUD:
        p = config.ROOT.parent / "video-ai-tool" / ".env"
        if p.exists():
            for line in p.read_text(encoding="utf-8-sig").splitlines():
                m = re.match(r"\s*GEMINI_API_KEY\s*=\s*(.*?)\s*$", line)
                if m and not line.lstrip().startswith("#"):
                    return m.group(1).strip("'\"")
    return ""


def available() -> bool:
    return bool(_key()) and os.environ.get("VPOST_DRAFT", "") != "claude"


def _call(model: str, prompt: str, timeout: int, opener) -> str:
    key = _key()
    body = {"contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": {"temperature": 0.9, "responseMimeType": "application/json"}}
    req = urllib.request.Request(ENDPOINT.format(model=model), data=json.dumps(body).encode("utf-8"), method="POST",
                                 headers={"Content-Type": "application/json", "x-goog-api-key": key})
    try:
        with (opener or urllib.request.urlopen)(req, timeout=timeout) as r:
            data = json.load(r)
    except urllib.error.HTTPError as e:
        raise GeminiError(f"Gemini が断りました(HTTP {e.code})") from None   # 鍵や本文は出さない
    except (urllib.error.URLError, TimeoutError, ValueError):
        raise GeminiError("Gemini に届きませんでした") from None
    try:
        return "".join(p.get("text", "") for p in data["candidates"][0]["content"]["parts"])
    except (KeyError, IndexError, TypeError):
        raise GeminiError("Gemini の返事の形が違います") from None


def generate(prompt: str, model: str = None, timeout: int = 90, opener=None) -> str:
    if not _key():
        raise GeminiError("GEMINI_API_KEY がありません")
    pinned = model or os.environ.get("VPOST_GEMINI_MODEL")
    last = None
    for m in ([pinned] if pinned else DEFAULT_MODELS):
        try:
            return _call(m, prompt, timeout, opener)
        except GeminiError as e:
            last = e
    raise last