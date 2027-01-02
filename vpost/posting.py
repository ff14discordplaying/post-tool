"""投稿の順番待ち(キュー)と、人の承認。

承認は人だけが `approve` で行う。承認前の投稿は、どの道でも出せない。
自動で X に投稿する道(X APIは有料・キー必要)は、まだ作っていない。
今は「承認済みの動画+投稿文を outbox に出す」ところまで。人が貼って投稿する。
"""
import json
import shutil
from datetime import datetime
from pathlib import Path

from . import config, script as sc


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


def post_file(job: Path) -> Path:
    return job / "post.json"


def read(job: Path) -> dict:
    return json.loads(post_file(job).read_text(encoding="utf-8"))


def write(job: Path, d: dict) -> None:
    post_file(job).write_text(json.dumps(d, ensure_ascii=False, indent=2), encoding="utf-8")


def enqueue(job: Path, script: dict, video: Path, notes: list = None, credits: list = None) -> dict:
    text = script["post_text"].strip()
    d = {"status": "pending", "title": script["title"], "text": text,
         "video": video.name, "classification": config.CLASSIFICATION,
         "created_at": _now(), "approved_at": None, "exported_at": None,
         "review_notes": notes or [], "credits": credits or []}
    for k in ("language", "localizations", "disclosure"):   # 言語・英語の題名と説明・AI使用の一文
        if script.get(k):
            d[k] = script[k]
    write(job, d)
    return d


def approve(job: Path, force: bool = False) -> dict:
    d = read(job)
    if d.get("review_notes") and not force:
        raise ValueError("確認係の指摘があります。読んでから、直すか --force で承認してください:\n- "
                         + "\n- ".join(d["review_notes"]))
    if d["status"] != "pending":
        raise ValueError(f"承認できる状態ではありません(今: {d['status']})")
    if sc.mask(d["text"]) != d["text"]:
        raise ValueError("投稿文に電話・メール・秘密らしい文字があります")
    d.update(status="approved", approved_at=_now())
    write(job, d)
    return d


def export(job: Path) -> Path:
    """承認済みだけ outbox に出す。"""
    d = read(job)
    if d["status"] not in ("approved", "exported"):
        raise PermissionError("人の承認がありません。先に approve をしてください")
    dest = config.OUTBOX / job.name
    dest.mkdir(parents=True, exist_ok=True)
    shutil.copy2(job / d["video"], dest / d["video"])
    (dest / "投稿文.txt").write_text(d["text"], encoding="utf-8")
    d.update(status="exported", exported_at=_now())
    write(job, d)
    return dest


STOP_FILE = config.DATA / "STOP"   # このファイルがあると、自動の公開をすべて止める


def auto_publish(job: Path, channel: str, yt_cfg: dict, uploader=None, publish_at: str = None) -> dict:
    """承認なしの自動公開。確認係の指摘がない動画だけ。指摘があれば承認待ちのまま残す。"""
    from . import youtube
    d = read(job)
    if d["status"] == "published":
        return d
    if STOP_FILE.exists():
        d["hold_reason"] = "STOP ファイルがあるため止めています"
        write(job, d)
        return d
    if d.get("review_notes") and d["status"] == "pending":  # 人が承認済みなら、指摘があっても進む
        d["hold_reason"] = "確認係の指摘があるため、人の承認を待ちます"
        write(job, d)
        return d
    if sc.mask(d["text"]) != d["text"]:
        d["hold_reason"] = "投稿文に伏せるべき文字があります"
        write(job, d)
        return d
    if d["status"] == "pending":
        d.update(status="approved", approved_at=_now(), approved_by="auto")
        write(job, d)
    meta = youtube.build_meta(d, yt_cfg.get("privacy", "public"), yt_cfg.get("tags"),
                              yt_cfg.get("title_suffix", " #Shorts"), publish_at=publish_at)
    try:
        vid = (uploader or youtube.upload)(channel, job / d["video"], meta)
    except youtube.YouTubeError as e:
        d["hold_reason"] = f"投稿に失敗(あとで publish で再試行できます): {e}"
        write(job, d)
        return d
    if publish_at:   # 予約公開: いまは非公開で預け、YouTube が時刻ぴったりに公開する
        d.update(status="scheduled", scheduled_for=publish_at, youtube_id=vid, url=f"https://youtube.com/shorts/{vid}")
    else:
        d.update(status="published", published_at=_now(), youtube_id=vid,
                 url=f"https://youtube.com/shorts/{vid}")
    d.pop("hold_reason", None)
    write(job, d)
    return d
