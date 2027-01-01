"""AI生成画像の呼び出し。実際の生成は別の環境(.venv-img)の gen_images.py が行う。

決まり:
- 実在の人物の顔・そっくりな絵は作らない(プロンプトに人名があれば止める)。情景や象徴だけ。
- 画面の下に「AI生成画像」と必ず出す。
"""
import json
import re
import subprocess
from pathlib import Path

from . import config

PY = config.ROOT / ".venv-img" / "Scripts" / "python.exe"   # クラウドには無い(写真だけになる)
CREDIT = "AI生成画像(Stable Diffusion XL)"
# 人名らしい語が入っていたら止める(大文字で始まる英単語が2つ続く: 例 Steve Jobs)
_PLACE = re.compile(r"\b(Edo|Meiji|Taisho|Showa|Heian|Sengoku|Period|Era|Dynasty|Japan|Japanese|Tokyo|Kyoto|Osaka|Greece|Greek|"
                    r"Roman|Rome|Victorian|Renaissance|Medieval|Ancient|Mount|Fuji|Ocean|Pacific|Atlantic)\b")
_NAME = re.compile(r"\b[A-Z][a-z]+ (?:[A-Z]\.? )?[A-Z][a-z]+\b")


def safe_prompt(prompt: str, banned: list = None) -> str:
    """実在の人物名が入った指示は、人物を描かせないために名前を取り除く。"""
    p = prompt or ""
    for b in banned or []:
        p = re.sub(re.escape(b), "a person", p, flags=re.I)
    return _NAME.sub(lambda m: m.group(0) if _PLACE.search(m.group(0)) else "a person", p).strip()


_SPOT = re.compile(r"\b(Castle|Temple|Shrine|Memorial|Museum|Residence|House|Alliance|Site|Park|Bridge|Port|Harbor|Harbour|"
                  r"Station|Street|Gate|Monument|Company|Shachu|Ship|Village|Town|City|Mountain|Lake|River|University|School)\b")


def is_other_person(query: str, person_en: str) -> bool:
    """写真の検索語が、主役ではない別の人の名前らしければ True(別の人の像や写真を主役の動画に出さない)。"""
    q = (query or "").strip()
    if not _NAME.fullmatch(q) or _PLACE.search(q) or _SPOT.search(q):
        return False
    mine = {t.lower() for t in re.findall(r"[A-Za-z]+", person_en or "")}
    return not (mine & {t.lower() for t in re.findall(r"[A-Za-z]+", q)})


def generate(items: list, dest: Path, run=subprocess.run, style: str = "") -> dict:
    """items: [(場面番号, prompt)]。返り値: {場面番号: {file, credit}}"""
    if not items:
        return {}
    if not PY.exists():
        raise RuntimeError(".venv-img がありません(README の準備を参照)")
    dest.mkdir(parents=True, exist_ok=True)
    job = {"out_dir": str(dest), "style": safe_prompt(style), "items": [{"file": f"a{i:02d}.png", "prompt": p} for i, p in items]}
    jf = dest / "_job.json"
    jf.write_text(json.dumps(job, ensure_ascii=False), encoding="utf-8")
    r = run([str(PY), "-m", "vpost.gen_images", str(jf)], cwd=str(config.ROOT),
            capture_output=True, text=True, encoding="utf-8", timeout=3600)
    jf.unlink(missing_ok=True)
    out = {}
    for i, _ in items:
        f = dest / f"a{i:02d}.png"
        if f.exists():
            out[i] = {"file": f.name, "credit": CREDIT}
    if r.returncode != 0 and not out:
        raise RuntimeError("AI画像の生成に失敗しました: " + (r.stderr or r.stdout)[-400:])
    return out
