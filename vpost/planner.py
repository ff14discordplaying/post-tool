"""予約投稿の「空き枠」を探す。

考え方: 動画は、投稿したい時刻より前に作っておき、YouTube の予約公開(publishAt)に入れる。
作る時刻は自由。公開の時刻は、YouTube が、ぴったりその時刻にやる(GitHub の予約がおくれても関係ない)。
チャンネル設定の "schedule": {"枠の名前": "HH:MM"(日本時間)} に従う。標準は朝 7:00 と夜 20:00。
標準ライブラリだけで動く(ワークフローの最初の確認で、道具を入れる前に使うため)。"""
from datetime import datetime, time, timedelta

from . import slots

DEFAULT_SCHEDULE = {"am": "07:00", "pm": "20:00"}
HORIZON_H = 30      # これより先の枠は、まだ作らない
LEAD_MIN = 25       # 公開まで、この分数より近い枠は、間に合わないので飛ばす


def schedule(ch: dict) -> dict:
    return ch.get("schedule") or DEFAULT_SCHEDULE


def open_slots(ch: dict, now: datetime = None, horizon_h: int = HORIZON_H, lead_min: int = LEAD_MIN, done=None) -> list:
    """まだ作っていない枠を、公開時刻の早い順に返す: [(枠の名前, 記録のキー, 公開時刻(日本時間))]"""
    now = now or slots.jst_now()
    done = done or (lambda key: slots.is_done(ch["id"], key))
    out = []
    for off in range(0, 4):
        d = now.date() + timedelta(days=off)
        for name, hhmm in schedule(ch).items():
            h, m = (int(x) for x in hhmm.split(":"))
            dt = datetime.combine(d, time(h, m), tzinfo=slots.JST)
            gap = dt - now
            if gap < timedelta(minutes=lead_min) or gap > timedelta(hours=horizon_h):
                continue
            key = f"{d.isoformat()}-{name}"
            if not done(key):
                out.append((name, key, dt))
    return sorted(out, key=lambda x: x[2])


def utc_z(dt: datetime) -> str:
    """YouTube の publishAt 用(世界標準時、Z つき)"""
    from datetime import timezone
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z")
