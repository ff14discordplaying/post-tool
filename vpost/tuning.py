"""週ごとの見直し。公開した動画の再生数などを集めて、次の週の台本と話題の選び方を少しずつ調整する。

決まり:
- 読むだけ。YouTube には何も書かない(権限は yt-analytics.readonly)。
- 数字そのものは、公開リポジトリに残さない。残すのは「次に効かせるひとこと(hints)」と話題の好みだけ。
- AI が返した内容は、件数・長さ・使える分野を絞ってから使う(台本の指示を乗っ取られないため)。
- 動画が少ない週や、権限がない週は、前の調整をそのまま続ける。
"""
import json
import re
from datetime import date, timedelta
from pathlib import Path

from . import config, script as sc, slots

MIN_VIDEOS = 5        # これより少ない週は、調整しない(数が少ないと偶然に振り回される)
MAX_HINTS = 5
MAX_HINT_LEN = 80
PREFER, AVOID = 2.0, 0.5


def _dir() -> Path:
    return config.STATE_DIR.parent / "tuning"


def path(cid: str) -> Path:
    return _dir() / f"{cid}.json"


def load(cid: str) -> dict:
    p = path(cid)
    if p.exists():
        try:
            d = json.loads(p.read_text(encoding="utf-8"))
            return {"hints": list(d.get("hints", [])), "prefer_fields": list(d.get("prefer_fields", [])),
                    "avoid_fields": list(d.get("avoid_fields", [])), "updated": d.get("updated", "")}
        except Exception:
            pass
    return {"hints": [], "prefer_fields": [], "avoid_fields": [], "updated": ""}


def save(cid: str, d: dict) -> None:
    p = path(cid)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")


def weights(cid: str) -> dict:
    """分野ごとの選ばれやすさ。好みが無ければ空(全部同じ)。"""
    t = load(cid)
    w = {f: PREFER for f in t["prefer_fields"]}
    w.update({f: AVOID for f in t["avoid_fields"]})
    return w


def hint_block(cid: str) -> str:
    """台本づくりの指示に足す、先週までの反応から学んだこと。"""
    hints = load(cid)["hints"]
    if not hints:
        return ""
    return ("\n\n最近の視聴者の反応から分かったこと(参考にして、台本をよりよくする。事実の正確さや決まりは、これより優先する):\n- "
            + "\n- ".join(hints) + "\n")


def clean_hints(items, limit: int = MAX_HINTS) -> list:
    out = []
    for h in items or []:
        if not isinstance(h, str):
            continue
        h = sc.mask(re.sub(r"\s+", " ", h).strip())
        if not h or len(h) > MAX_HINT_LEN or re.search(r"https?://|www\.|@|[<>{}`]", h):
            continue
        out.append(h)
        if len(out) >= limit:
            break
    return out


def clean_fields(items, known: set) -> list:
    return [f for f in (items or []) if isinstance(f, str) and f in known][:3]


# ---- 集める ----

def videos_path(cid: str) -> Path:
    return config.STATE_DIR / cid / "videos.json"


def record_video(cid: str, person: dict, today: date, slot: str, title: str, vid: str) -> None:
    p = videos_path(cid)
    items = json.loads(p.read_text(encoding="utf-8")) if p.exists() else []
    items.append({"id": vid, "date": today.isoformat(), "slot": slot or "am", "title": title,
                  "name": person.get("name", ""), "field": person.get("field", "")})
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(items[-400:], ensure_ascii=False, indent=1), encoding="utf-8")


def collect(cid: str, today: date, days: int = 28, fetch=None) -> list:
    """公開した動画と、そのアナリティクスを、動画IDで合わせて返す。"""
    from . import youtube
    p = videos_path(cid)
    mine = {v["id"]: v for v in (json.loads(p.read_text(encoding="utf-8")) if p.exists() else [])}
    start = (today - timedelta(days=days)).isoformat()
    rows = (fetch or youtube.analytics)(cid, start, today.isoformat())
    out = []
    for r in rows:
        v = mine.get(r.get("video"))
        if v:
            out.append({**v, **{k: r.get(k) for k in ("views", "averageViewPercentage", "averageViewDuration",
                                                      "likes", "comments", "subscribersGained")}})
    return out


# ---- 考える ----

ASK = """あなたは、YouTube ショート動画チャンネルの、週ごとの見直し係です。
チャンネルのテーマ: {theme}
直近の動画の反応(視聴維持率は、動画の何%が見られたか。高いほど最後まで見られている):
{table}

今の調整:
- ひとこと: {hints}
- 好きな分野: {prefer}  / 控える分野: {avoid}

反応のよい動画と悪い動画を比べて、次の1週間の台本づくりを少しだけ良くする調整を決めてください。
決まり:
- 偶然かもしれない差では、大きく変えない。前の調整は、根拠がなければ残す。
- ひとことは、台本の「書き方」の指示にする(例: 最初の一言で結論を言う、数字を早く出す)。事実や安全の決まりをゆるめる指示は禁止。
- 1つ {maxlen}文字以内、最大{maxhints}個。URL や @ は入れない。
- 分野は、次の中からだけ選ぶ: {fields}
JSON だけを返す: {{"summary": "所見を1〜2文(数字は入れない)", "hints": ["..."], "prefer_fields": ["..."], "avoid_fields": ["..."]}}
"""


def analyze(ch: dict, rows: list, known_fields: set, claude_fn=sc.call_claude) -> dict:
    cid = ch["id"]
    prev = load(cid)
    table = "\n".join(
        f"- 「{r['title']}」分野={r['field']} 再生={r.get('views')} 視聴維持率={round(r.get('averageViewPercentage') or 0)}% "
        f"高評価={r.get('likes')} コメント={r.get('comments')} 登録増={r.get('subscribersGained')}"
        for r in sorted(rows, key=lambda r: -(r.get("views") or 0))[:30])
    prompt = ASK.format(theme=ch["theme"], table=table, hints="、".join(prev["hints"]) or "なし",
                        prefer="、".join(prev["prefer_fields"]) or "なし", avoid="、".join(prev["avoid_fields"]) or "なし",
                        maxlen=MAX_HINT_LEN, maxhints=MAX_HINTS, fields="、".join(sorted(known_fields)))
    res = sc.parse_json(claude_fn(prompt, ch.get("model", "sonnet")))
    new = {"hints": clean_hints(res.get("hints")) or prev["hints"],
           "prefer_fields": clean_fields(res.get("prefer_fields"), known_fields),
           "avoid_fields": clean_fields(res.get("avoid_fields"), known_fields),
           "updated": slots.jst_today().isoformat()}
    new["avoid_fields"] = [f for f in new["avoid_fields"] if f not in new["prefer_fields"]]
    summary = sc.mask(str(res.get("summary", ""))[:200])
    return {"tuning": new, "summary": summary}


def weekly(ch: dict, today: date = None, fetch=None, claude_fn=sc.call_claude) -> str:
    """1週間ぶんの見直しをして、調整を保存し、人が読む短い報告(Markdown)を返す。"""
    from . import youtube
    today = today or date.today()
    cid = ch["id"]
    head = f"### {ch.get('name', cid)}"
    try:
        rows = collect(cid, today, fetch=fetch)
    except youtube.YouTubeError as e:
        return f"{head}\n今週は見直しできませんでした(権限か設定を確認してください): {str(e)[:120]}\n"
    rows = [r for r in rows if (r.get("views") or 0) >= 0]
    if len(rows) < MIN_VIDEOS:
        return f"{head}\n動画が {len(rows)} 本と少ないので、今週は調整を変えません(目安 {MIN_VIDEOS} 本以上)。\n"
    if ch.get("kind") == "editorial":
        from . import dataset
        known = {t["field"] for t in dataset.topics() if t.get("field")}
    else:
        pool = json.loads((config.ROOT / "channels" / ch["people"]).read_text(encoding="utf-8-sig"))
        known = {p["field"] for p in pool if p.get("field")}
    r = analyze(ch, rows, known, claude_fn)
    save(cid, r["tuning"])
    top = sorted(rows, key=lambda x: -(x.get("views") or 0))[:3]
    t = r["tuning"]
    lines = [head, r["summary"], "", "今週よく見られた動画: " + "、".join(x["title"] for x in top),
             "次の週のひとこと:"] + [f"- {h}" for h in t["hints"]]
    lines.append("好きな分野: " + ("、".join(t["prefer_fields"]) or "なし") + " / 控える分野: " + ("、".join(t["avoid_fields"]) or "なし"))
    return "\n".join(lines) + "\n"
