"""読み上げのレビュー。作った声を、文字起こしAI(Whisper)で聞き取り直し、画面の文と比べる。

食いちがう場面は、聞こえた文字をヒントにAIに「読み(yomi)」を直させ、声を作り直す(最大2回)。
それでも直らない場面は「要確認」として残り、自動公開は止まる。
"""
import difflib
import re
import sys
import unicodedata
import wave
from pathlib import Path

from . import config, script as sc, voice

THRESHOLD = 0.80   # 全体の一致率の下限
BLOCK = 4          # 4字以上まとめて食いちがう場所があれば不合格
_DROP = re.compile(r"[\s\W_0-9０-９一二三四五六七八九十百千万〇]+", re.U)


_SMALL = str.maketrans("", "", "ぁぃぅぇぉっゃゅょゎー")


_KKS = None


def reading(s: str) -> str:
    """漢字まじりの文を、ひらがなの読みにする(微笑み と ほほえみ を同じに見るため)。"""
    global _KKS
    try:
        if _KKS is None:
            import pykakasi
            _KKS = pykakasi.kakasi()
        return "".join(x["hira"] for x in _KKS.convert(s))
    except Exception:
        return s


def normalize(s: str) -> str:
    """表記ゆれ(スティーブ/スチーブ、カタカナ/ひらがな、小さい字)を無視して比べる。"""
    s = unicodedata.normalize("NFKC", reading(s)).replace("%", "ぱーせんと")   # 聞き取りは「%」と書くことがある
    s = _DROP.sub("", s).lower()
    s = "".join(chr(ord(c) - 0x60) if "ァ" <= c <= "ヶ" else c for c in s)  # カタカナ→ひらがな
    return s.translate(_SMALL)


def similarity(shown: str, heard: str) -> float:
    a, b = normalize(shown), normalize(heard)
    if not a:
        return 1.0
    return difflib.SequenceMatcher(None, a, b).ratio()


def is_bad(shown: str, heard: str) -> bool:
    a, b = normalize(shown), normalize(heard)
    if not a:
        return False
    sm = difflib.SequenceMatcher(None, a, b)
    if sm.ratio() < THRESHOLD:
        return True
    return any(op in ("replace", "delete") and i2 - i1 >= BLOCK for op, i1, i2, _, _ in sm.get_opcodes())


def _load_16k(path: Path):
    import numpy as np
    with wave.open(str(path), "rb") as w:
        sr, n, ch = w.getframerate(), w.getnframes(), w.getnchannels()
        x = np.frombuffer(w.readframes(n), dtype=np.int16).astype("float32") / 32768.0
    if ch > 1:
        x = x.reshape(-1, ch).mean(axis=1)
    if sr != 16000:
        t = np.linspace(0, len(x) - 1, int(len(x) * 16000 / sr))
        x = np.interp(t, np.arange(len(x)), x).astype("float32")
    return x


def listen(path: Path) -> str:
    """声を聞き取って文字にする(このPCの中だけで動く)。"""
    if not config.CLOUD:
        sys.path.insert(0, str(config.ROOT.parent / "video-ai-tool"))
        from vtool import asr
        words, _ = asr.transcribe_words(_load_16k(path))
        return "".join(w["text"] for w in words)
    return _listen_cloud(path)


_CLOUD_MODEL = None


def _listen_cloud(path: Path) -> str:
    """クラウド用: faster-whisper(CPU)。音声は外に出さず、その場で聞き取る。"""
    global _CLOUD_MODEL
    from faster_whisper import WhisperModel
    if _CLOUD_MODEL is None:
        _CLOUD_MODEL = WhisperModel("small", device="cpu", compute_type="int8")
    segs, _ = _CLOUD_MODEL.transcribe(_load_16k(path), language="ja", beam_size=5)
    return "".join(s.text for s in segs)


FIX = """縦動画のナレーションを、読み上げソフト(日本語の合成音声)に正しく読ませたい。
画面の文: {text}
今の読み(読み上げ用): {yomi}
実際に聞こえた文字: {heard}
読みまちがいを直すため、読み上げ用の文を作り直してください。
決まり: 意味は画面の文と同じ。人名・地名・難しい漢字・英語は、ひらがな/カタカナで書く(数字は算用数字のまま)。
句読点で区切りを入れてよい。JSON だけを返す: {{"yomi": "..."}}
"""


def check(scenes: list, audio: list, audio_dir: Path, listen_fn=listen) -> list:
    """場面ごとに [{index, ratio, heard}] を返す。"""
    out = []
    for i, (s, a) in enumerate(zip(scenes, audio), 1):
        heard = listen_fn(audio_dir / a["file"])
        ref = s.get("yomi") or s["text"]   # 実際に読ませた文と、聞こえた文を比べる
        out.append({"index": i, "ratio": similarity(ref, heard), "heard": heard,
                    "bad": is_bad(ref, heard)})
    return out


def review_and_fix(scenes: list, audio_dir: Path, model: str = "sonnet", rounds: int = 3,
                   listen_fn=listen, speak_fn=voice.speak, claude_fn=sc.call_claude) -> tuple:
    """声を作って聞き直し、直せるものは直す。返り値: (audio, notes)
    まず漢字まじりの自然な文をそのまま読ませる(ひらがなだらけの文は、抑揚がぎこちなくなるため)。
    読みまちがいの場面だけ、台本の読み(yomi)、次に AI が直した読みに切り替える。"""
    saved = {i: s.pop("yomi", None) for i, s in enumerate(scenes, 1)}   # 読みは、必要になるまで使わない
    audio = []
    for i, s in enumerate(scenes, 1):
        f = audio_dir / f"s{i:02d}.wav"
        audio.append({"file": f.name, "seconds": speak_fn(s.get("yomi") or s["text"], f)})
    res = check(scenes, audio, audio_dir, listen_fn)
    for _ in range(rounds):
        bad = [r for r in res if r["bad"]]
        if not bad:
            break
        for r in bad:
            s = scenes[r["index"] - 1]
            if saved.get(r["index"]) and saved[r["index"]] != s.get("yomi"):   # まず台本の読みを試す
                s["yomi"] = saved[r["index"]]
                saved[r["index"]] = None
            else:
                prompt = FIX.format(text=s["text"], yomi=s.get("yomi") or s["text"], heard=r["heard"])
                try:
                    s["yomi"] = sc.parse_json(claude_fn(prompt, model))["yomi"]
                except Exception:
                    continue
            f = audio_dir / audio[r["index"] - 1]["file"]
            audio[r["index"] - 1]["seconds"] = speak_fn(s["yomi"], f)
        res = check(scenes, audio, audio_dir, listen_fn)
    notes = [f"場面{r['index']}の読みが合いません(一致 {r['ratio']:.0%}、聞こえた文: {r['heard'][:40]})"
             for r in res if r["bad"]]
    return audio, notes
