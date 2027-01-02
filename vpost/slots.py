"""投稿の枠(朝・夜など)を、やったかどうか記録する。
GitHub の予約は、おくれたり抜けたりする。そこで、予約を時間をずらして何度か入れておき、
「この枠は、もう投稿したか」をここで見て、済んでいれば何もしない(二重投稿を防ぐ)。"""
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

from . import config

JST = timezone(timedelta(hours=9))


def jst_now() -> datetime:
    return datetime.now(JST)


def jst_today():
    return jst_now().date()


def _path(cid: str) -> Path:
    return config.STATE_DIR / cid / "posted.json"


def load(cid: str) -> dict:
    p = _path(cid)
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}


def is_done(cid: str, key: str) -> bool:
    return key in load(cid)


def mark(cid: str, key: str, video_id: str) -> None:
    d = load(cid)
    d[key] = video_id
    for k in sorted(d)[:-120]:   # 古い記録は捨てる(最近の120件だけ)
        d.pop(k)
    p = _path(cid)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(d, ensure_ascii=False, indent=1, sort_keys=True), encoding="utf-8")


def key_for(slot: str, today=None) -> str:
    """例: 2027-01-02-am / 2027-01-02-pm / 2027-01-02-long"""
    return f"{(today or jst_today()).isoformat()}-{slot or 'am'}"
