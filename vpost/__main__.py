"""使い方: python -m vpost <new|draft|check|voice|render|run|approve|export|sweep> ..."""
import argparse
import json
import os
import re
import shutil
import sys
import time
from datetime import datetime
from pathlib import Path

from . import aiimage, config, daily, images, planner, posting, readcheck, render as rd, script as sc, slots, tuning, voice

for _s in (sys.stdout, sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8")
    except Exception:
        pass


def job_dir(jid: str) -> Path:
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,40}", jid):
        sys.exit("IDは英数字と - _ だけにしてください")
    return config.DATA / jid


def cmd_new(a):
    jid = a.id or datetime.now().strftime("%Y%m%d-%H%M%S")
    j = job_dir(jid)
    j.mkdir(parents=True, exist_ok=True)
    (j / "idea.txt").write_text(a.idea, encoding="utf-8")
    print(f"作りました: {jid}")
    print("次: python -m vpost draft", jid, "(AIが台本を作る) / または script.json を自分で書く")
    return jid


def cmd_draft(a):
    j = job_dir(a.id)
    idea = (j / "idea.txt").read_text(encoding="utf-8")
    data = sc.draft(idea)
    data = json.loads(sc.mask(json.dumps(data, ensure_ascii=False)))
    errs = sc.validate(data)
    (j / "script.json").write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    print("台本:", j / "script.json")
    if errs:
        sys.exit("直してください:\n- " + "\n- ".join(errs))
    print("合格。次: python -m vpost run", a.id)


def cmd_check(a):
    sc.load(job_dir(a.id))
    print("台本は合格です")


def cmd_voice(a):
    j = job_dir(a.id)
    data = sc.load(j)
    audio = voice.make_scene_audio(data["scenes"], j / "audio")
    (j / "audio.json").write_text(json.dumps(audio, ensure_ascii=False), encoding="utf-8")
    print(f"声を {len(audio)} 場面ぶん作りました(合計 {sum(x['seconds'] for x in audio):.1f} 秒)")


def cmd_render(a):
    j = job_dir(a.id)
    data = sc.load(j)
    audio = json.loads((j / "audio.json").read_text(encoding="utf-8"))
    out = j / "video.mp4"
    rd.render(j, rd.build_props(data, audio), out)
    posting.enqueue(j, data, out)
    print("動画:", out)
    print("承認待ちにしました。見てから: python -m vpost approve", a.id)


def cmd_run(a):
    if a.idea:
        jid = cmd_new(argparse.Namespace(id=a.id, idea=a.idea))
        a.id = jid
        if not (job_dir(jid) / "script.json").exists():
            cmd_draft(a)
    cmd_voice(a)
    cmd_render(a)


def cmd_approve(a):
    d = posting.approve(job_dir(a.id), force=a.force)
    print("承認しました:", d["title"])


def cmd_export(a):
    dest = posting.export(job_dir(a.id))
    print("出しました:", dest)
    print("動画と 投稿文.txt を使って、自分で投稿してください")


def build_backgrounds(scenes: list, dest: Path, style: str = "", person_en: str = "") -> list:
    """写真(Commons)とAI生成画像を、場面ごとに選ぶ。AIの場面を先に決め、写真が無い場面もAIで埋める。"""
    queries = [None if s.get("ai_prompt") or aiimage.is_other_person(s.get("image_query"), person_en)
               else s.get("image_query") for s in scenes]
    imgs = images.fetch_for_scenes(queries, dest, fallback=False)
    need = []
    for i, (s, im) in enumerate(zip(scenes, imgs), 1):
        if im:
            continue
        p = s.get("ai_prompt") or (f"an evocative scene about {s['image_query']}" if s.get("image_query") else "")
        banned = [person_en] + person_en.split() if person_en else []
        p = aiimage.safe_prompt(p, [b for b in banned if len(b) > 2])
        if p:
            need.append((i, p))
    try:
        ai = aiimage.generate(need, dest, style=style)
    except Exception as e:
        print("AI画像は作れませんでした:", e, file=sys.stderr)
        ai = {}
    imgs = [im or ai.get(i) for i, im in enumerate(imgs, 1)]
    for i in range(len(imgs)):          # それでも無い場面は、前後の画像を借りる
        if not imgs[i]:
            imgs[i] = next((x for x in imgs[:i][::-1] + imgs[i + 1:] if x), None)
    return imgs


def cmd_daily(a):
    """チャンネルのテーマで、今日の1本を承認待ちまで作る。"""
    ch = daily.load_channel(a.channel)
    today = slots.jst_today()   # 日本の日付で数える(クラウドの時計は世界標準時のため)
    hist = daily.load_history(ch["id"])
    person = {"name": a.person, "field": "指定"} if a.person else daily.pick_person(ch, hist, today)
    slot_key = getattr(a, "key", None)   # produce が決めた枠(例: 2027-01-03-am)
    jid = (f"{ch['id']}-{slot_key.replace('-', '')}" if slot_key
           else f"{ch['id']}-{today:%Y%m%d}" + (f"-{a.slot}" if a.slot else ""))
    at = getattr(a, "at", None)   # 公開する時刻(日本時間)。あれば予約公開
    publish_at = planner.utc_z(datetime.fromisoformat(at)) if at else None
    j = job_dir(jid)
    if (j / "post.json").exists():
        sys.exit(f"今日の分は作成済みです: {jid}")
    print("今日の人:", person["name"])
    if a.dry:
        return
    j.mkdir(parents=True, exist_ok=True)
    data, rv = daily.make_script(ch, person)
    data = json.loads(sc.mask(json.dumps(data, ensure_ascii=False)))
    (j / "script.json").write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    errs = sc.validate(data) + daily.check_extra(data)
    if errs:
        sys.exit("台本が合格しませんでした(動画は作りません):\n- " + "\n- ".join(errs))
    notes = [] if rv.get("ok") else (rv.get("problems") or ["確認係が不合格にしました"])
    audio, rnotes = readcheck.review_and_fix(data["scenes"], j / "audio", ch.get("model", "sonnet"))
    notes += rnotes
    (j / "script.json").write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    (j / "audio.json").write_text(json.dumps(audio, ensure_ascii=False), encoding="utf-8")
    imgs = build_backgrounds(data["scenes"], j / "images", data.get("art_style", ""), data.get("person_en", ""))
    print(f"背景画像: {sum(1 for x in imgs if x)}/{len(imgs)} 場面(うちAI生成 {sum(1 for x in imgs if x and x['credit'] == aiimage.CREDIT)})")
    total = sum(x["seconds"] for x in audio)
    lo, hi = ch.get("seconds", [45, 75])
    if not lo <= total <= hi:
        notes.append(f"長さが {total:.0f} 秒です(目安 {lo}〜{hi} 秒)")
    out = j / "video.mp4"
    rd.render(j, rd.build_props(data, audio, imgs, bgm=ch.get("bgm")), out)
    posting.enqueue(j, data, out, notes, [x["credit"] for x in imgs if x])
    daily.save_history(ch["id"], person, today, jid)
    yt = ch.get("youtube", {})
    if yt.get("auto_publish"):
        d = posting.auto_publish(j, ch["id"], yt, publish_at=publish_at)
        if d["status"] in ("published", "scheduled"):
            print("予約公開に入れました(" + at + " に公開):" if publish_at else "公開しました:", d["url"])
            tuning.record_video(ch["id"], person, today, a.slot, data["title"], d["youtube_id"])
            slots.mark(ch["id"], slot_key or slots.key_for(a.slot or "am", today), d["youtube_id"])   # この枠は済み
        else:
            print("公開せず保留:", d.get("hold_reason"))
            if config.CLOUD:   # クラウドには保留の動画を残せない: 別の人でやり直す(最大3回)
                tries = getattr(a, "_try", 0)
                for n in notes:   # なぜ止まったかを、実行記録に残す(直すための手がかり)
                    print("要確認:", n)
                shutil.rmtree(j, ignore_errors=True)
                if tries < 2:
                    print("別の人でやり直します")
                    a._try, a.person = tries + 1, None
                    return cmd_daily(a)
                sys.exit("3回とも保留になったので、今回は投稿しません")
    print(f"動画: {out}({total:.0f}秒)")
    for n in notes:
        print("要確認:", n)
    print("見てから: python -m vpost approve", jid)


def _episodes_path(cid: str) -> Path:
    return config.STATE_DIR / cid / "episodes.json"


def cmd_episode(a):
    """編集長チャンネルの1本(横動画 long / ショート short)を、企画から投稿まで作る。"""
    from . import dataset, editor
    ch = daily.load_channel(a.channel)
    fmt = a.format
    today = slots.jst_today()
    cid = ch["id"]
    p = _episodes_path(cid)
    used = json.loads(p.read_text(encoding="utf-8")) if p.exists() else []
    topics = {t["id"]: t for t in dataset.topics()}
    topic = topics[a.topic] if a.topic else editor.pick_topic(ch, used, today, tuning.weights(cid))
    slot_key = getattr(a, "key", None)
    at = getattr(a, "at", None)
    publish_at = planner.utc_z(datetime.fromisoformat(at)) if at else None
    jid = f"{cid}-{slot_key.replace('-', '')}" if slot_key else f"{cid}-{today:%Y%m%d}-{fmt}"
    n = 1
    while (job_dir(jid) / "post.json").exists():
        n += 1
        jid = f"{cid}-{today:%Y%m%d}-{fmt}{n}"
    print("今日のテーマ:", topic["title"], "/", fmt)
    if a.dry:
        return
    j = job_dir(jid)
    j.mkdir(parents=True, exist_ok=True)
    tried = []
    for _ in range(3):   # データが取れないテーマは飛ばして、別のテーマで作る
        try:
            ep = editor.write_episode(ch, topic, fmt, used, today)
            break
        except dataset.DataError as e:
            print("データを取れなかったテーマ:", topic["title"], "/", str(e)[:80])
            tried.append(topic["id"])
            rest = [t for t in topics.values() if t["id"] not in tried]
            if not rest or a.topic:
                raise
            topic = rest[len(tried) % len(rest)]
            print("別のテーマにします:", topic["title"])
    else:
        sys.exit("3つのテーマで、データを取れませんでした")
    (j / "script.json").write_text(json.dumps(ep, ensure_ascii=False, indent=2), encoding="utf-8")
    print("題名:", ep["title"], "/ 切り口:", ep.get("angle"), "/ 型:", ep["structure"])
    audio, notes = readcheck.review_and_fix(ep["scenes"], j / "audio", ch.get("model", "sonnet"))
    (j / "script.json").write_text(json.dumps(ep, ensure_ascii=False, indent=2), encoding="utf-8")
    total = sum(x["seconds"] for x in audio)
    lo, hi = (40, 75) if fmt == "short" else (150, 600)
    if not lo <= total <= hi:
        notes.append(f"長さが {total:.0f} 秒です(目安 {lo}〜{hi} 秒)")
    out = j / "video.mp4"
    rd.render(j, rd.build_props(ep, audio, None, bgm=ch.get("bgm"), wide=ch["formats"][fmt]["wide"], brand=ch["name"]), out)
    posting.enqueue(j, ep, out, notes, ep["credits"])
    used.append({"date": today.isoformat(), "topic": topic["id"], "angle": ep.get("angle", ""), "structure": ep["structure"],
                 "format": fmt, "job": jid})
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(used[-200:], ensure_ascii=False, indent=1), encoding="utf-8")
    yt = dict(ch.get("youtube", {}))
    yt["title_suffix"] = " #shorts" if fmt == "short" else ""
    if yt.get("auto_publish"):
        d = posting.auto_publish(j, cid, yt, publish_at=publish_at)
        if d["status"] in ("published", "scheduled"):
            print("予約公開に入れました(" + at + " に公開):" if publish_at else "公開しました:", d["url"])
            tuning.record_video(cid, {"name": topic["title"], "field": topic.get("field", "")}, today, fmt, ep["title"], d["youtube_id"])
            slots.mark(cid, slot_key or slots.key_for(fmt, today), d["youtube_id"])   # この枠は済み
            if fmt == "long":   # 横動画には、題と本物のグラフのサムネイルを付ける(失敗しても動画はそのまま)
                try:
                    from . import thumb, youtube
                    first = next((s["chart"] for s in ep["scenes"] if s["chart"]["type"] == "line"), None)
                    youtube.set_thumbnail(cid, d["youtube_id"], thumb.make(ep.get("title_en") or ep["title"], first, j / "thumb.png"))
                    print("サムネイルを付けました")
                except Exception as e:
                    print("サムネイルは付けられませんでした:", str(e)[:120])
        else:
            print("公開せず保留:", d.get("hold_reason"))
    print(f"動画: {out}({total:.0f}秒)")
    for n_ in notes:
        print("要確認:", n_)


def cmd_long(a):
    """ショート中心チャンネルの横動画(約4〜6分)を、台本から予約公開まで作る。"""
    from . import longform
    ch = daily.load_channel(a.channel)
    cid = ch["id"]
    today = slots.jst_today()
    hist = daily.load_history(cid)
    person = {"name": a.person, "field": "指定"} if a.person else daily.pick_person(ch, hist, today)
    slot_key = getattr(a, "key", None) or slots.key_for("long", today)
    at = getattr(a, "at", None)
    publish_at = planner.utc_z(datetime.fromisoformat(at)) if at else None
    jid = f"{cid}-{slot_key.replace('-', '')}"
    j = job_dir(jid)
    if (j / "post.json").exists():
        sys.exit(f"作成済みです: {jid}")
    print("横動画の主役:", person["name"])
    if a.dry:
        return
    j.mkdir(parents=True, exist_ok=True)
    p = _episodes_path(cid)
    used = json.loads(p.read_text(encoding="utf-8")) if p.exists() else []
    ep = longform.make_script(ch, person, [u for u in used if u.get("format") == "long"])
    (j / "script.json").write_text(json.dumps(ep, ensure_ascii=False, indent=2), encoding="utf-8")
    print("題名:", ep["title"], "/ 切り口:", ep.get("angle"), "/ 型:", ep["structure"])
    audio, notes = readcheck.review_and_fix(ep["scenes"], j / "audio", ch.get("model", "sonnet"))
    imgs = build_backgrounds(ep["scenes"], j / "images", "", ep.get("person_en", ""))
    seen, cards = set(), 0
    for i, s in enumerate(ep["scenes"]):   # 同じ写真は2回使わない。足りない場面は、見出しカード(文字のデザイン)にする
        im = imgs[i]
        if im and im["file"] not in seen:
            seen.add(im["file"])
            continue
        imgs[i] = None
        allowed = s["text"] + " " + " ".join(str(f) for f in ep.get("facts", []))
        key = str(s.get("key") or s["text"][:14]).strip()[:18]
        s["chart"] = (longform.visual_chart(s.get("visual"), ep["title"], allowed)
                      or {"type": "card", "title": ep["title"], "unit": "", "source": "", "big": {"value": key, "label": ""}})
        cards += 1
    print(f"背景画像: {len(imgs) - cards}/{len(imgs)} 場面(見出しカード {cards})")
    total = sum(x["seconds"] for x in audio)
    if not 150 <= total <= 720:
        notes.append(f"長さが {total:.0f} 秒です(目安 150〜720 秒)")
    out = j / "video.mp4"
    rd.render(j, rd.build_props(ep, audio, imgs, bgm=ch.get("bgm"), wide=True, brand=ch["name"]), out)
    posting.enqueue(j, ep, out, notes, [x["credit"] for x in imgs if x])
    daily.save_history(cid, person, today, jid)
    yt = dict(ch.get("youtube", {}))
    yt["title_suffix"] = ""
    d = posting.auto_publish(j, cid, yt, publish_at=publish_at) if yt.get("auto_publish") else {"status": "pending"}
    if d["status"] in ("published", "scheduled"):
        print("予約公開に入れました(" + str(at) + " に公開):" if publish_at else "公開しました:", d["url"])
        tuning.record_video(cid, {"name": person["name"], "field": person.get("field", "")}, today, "long", ep["title"], d["youtube_id"])
        slots.mark(cid, slot_key, d["youtube_id"])
        used.append({"date": today.isoformat(), "topic": person["name"], "angle": ep.get("angle", ""), "structure": ep["structure"],
                     "format": "long", "job": jid})
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(used[-200:], ensure_ascii=False, indent=1), encoding="utf-8")
        try:   # 写真のサムネイル(失敗しても動画はそのまま)
            from . import thumb, youtube
            first = next((f for f in sorted((j / "images").glob("*.*"))), None)
            youtube.set_thumbnail(cid, d["youtube_id"], thumb.make_photo(ep["title"], first, j / "thumb.png"))
            print("サムネイルを付けました")
        except Exception as e:
            print("サムネイルは付けられませんでした:", str(e)[:120])
    else:
        print("公開せず保留:", d.get("hold_reason"))
        for n_ in notes:
            print("要確認:", n_)
        if config.CLOUD:
            shutil.rmtree(j, ignore_errors=True)
            sys.exit("保留になったので、この枠は次の回でやり直します")
    print(f"動画: {out}({total:.0f}秒)")


def cmd_produce(a):
    """空いている一番早い枠の動画を作って、予約公開に入れる(作る時刻は自由。公開は枠の時刻ぴったり)。"""
    ch = daily.load_channel(a.channel)
    opens = planner.open_slots(ch)
    if not opens:
        print("空いている枠はありません")
        return
    if getattr(a, "slot", ""):   # 手で、作る枠の名前を指定できる(例: long)
        opens = [o for o in opens if o[0] == a.slot]
        if not opens:
            print("その枠は、空いていません")
            return
    name, key, dt = opens[0]
    print(f"枠: {key}(公開 {dt:%m/%d %H:%M})")
    ns = argparse.Namespace(channel=ch["id"], person=None, dry=a.dry, at=dt.isoformat(), key=key, slot="", topic=None, format="short")
    if ch.get("kind") == "editorial":
        ns.format = "long" if name.startswith("long") else "short"
        return cmd_episode(ns)
    if name == "long":
        return cmd_long(ns)
    ns.slot = "pm" if name == "pm" else ""
    return cmd_daily(ns)


def cmd_open_slot(a):
    """ワークフローの最初の確認用: 空き枠があれば yes、なければ no を出す(標準ライブラリだけで動く)。"""
    ch = daily.load_channel(a.channel)
    print("yes" if planner.open_slots(ch) else "no")


def cmd_health(a):
    """自動運転の健康診断。問題の一覧を出す(課題を立てるのはワークフロー側)。"""
    from . import health
    print(health.render(health.run(failed_recent=a.failed, with_claude=not a.no_claude)))


def cmd_weekly(a):
    """1週間の反応を見て、次の週の台本と話題の選び方を調整する。"""
    ch = daily.load_channel(a.channel)
    today = slots.jst_today()
    if os.environ.get("VPOST_GUARD") == "1" and tuning.load(ch["id"]).get("updated") == today.isoformat():
        print("今日は、もう見直し済みです")   # 予約をずらして何度か入れているため
        return
    print(tuning.weekly(ch, today))


def cmd_brand(a):
    """概要欄・キーワード・バナーを YouTube に反映する(広い権限は、この間だけ使って無効にする)。"""
    from . import brand
    daily.load_channel(a.channel)
    b = config.DATA / "_brand" / a.channel / "banner_2560x1440.png"
    print("ブラウザが開きます。そのチャンネルのアカウントを選んで、許可してください")
    brand.run(a.channel, b if b.exists() else None)


def cmd_yt_auth(a):
    from . import youtube
    daily.load_channel(a.channel)
    print("ブラウザが開きます。投稿先のYouTubeチャンネルを選んで、許可してください")
    youtube.authorize(a.channel)
    print("サインインしました:", a.channel)


def cmd_publish(a):
    """保留・失敗した動画を、あとから公開する(承認済み扱いで出す)。"""
    j = job_dir(a.id)
    cid = a.id.split("-")[0]
    ch = daily.load_channel(cid)
    d = posting.read(j)
    if d["status"] == "pending":
        posting.approve(j, force=a.force)
    d = posting.auto_publish(j, cid, ch.get("youtube", {}))
    print(d.get("url") or d.get("hold_reason"))


def cmd_sweep(a):
    """保存期間を過ぎた作業フォルダを、ごみ箱(data\\_trash)へ。"""
    trash = config.DATA / "_trash"
    now = time.time()
    n = 0
    for p in config.DATA.glob("*"):
        if p.name.startswith("_") or p.name == "outbox" or not p.is_dir():
            continue
        if now - p.stat().st_mtime > config.RETENTION_DAYS * 86400:
            trash.mkdir(exist_ok=True)
            shutil.move(str(p), str(trash / p.name))
            n += 1
    print(f"ごみ箱へ移したもの: {n}")


def main(argv=None):
    p = argparse.ArgumentParser(prog="vpost")
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("new"); s.add_argument("idea"); s.add_argument("--id"); s.set_defaults(f=cmd_new)
    for name, f in (("draft", cmd_draft), ("check", cmd_check), ("voice", cmd_voice),
                    ("render", cmd_render), ("approve", cmd_approve), ("export", cmd_export)):
        s = sub.add_parser(name); s.add_argument("id"); s.set_defaults(f=f)
        if name == "approve":
            s.add_argument("--force", action="store_true")
    s = sub.add_parser("yt-auth"); s.add_argument("channel"); s.set_defaults(f=cmd_yt_auth)
    s = sub.add_parser("weekly"); s.add_argument("channel"); s.set_defaults(f=cmd_weekly)
    s = sub.add_parser("produce"); s.add_argument("channel"); s.add_argument("--dry", action="store_true"); s.add_argument("--slot", default="")
    s.set_defaults(f=cmd_produce)
    s = sub.add_parser("open-slot"); s.add_argument("channel"); s.set_defaults(f=cmd_open_slot)
    s = sub.add_parser("health"); s.add_argument("--failed", type=int, default=0); s.add_argument("--no-claude", action="store_true")
    s.set_defaults(f=cmd_health)
    s = sub.add_parser("episode"); s.add_argument("channel"); s.add_argument("--format", choices=["long", "short"], default="long")
    s.add_argument("--topic"); s.add_argument("--dry", action="store_true"); s.set_defaults(f=cmd_episode)
    s = sub.add_parser("brand"); s.add_argument("channel"); s.set_defaults(f=cmd_brand)
    s = sub.add_parser("publish"); s.add_argument("id"); s.add_argument("--force", action="store_true")
    s.set_defaults(f=cmd_publish)
    s = sub.add_parser("daily"); s.add_argument("channel"); s.add_argument("--person"); s.add_argument("--slot", default="", choices=["", "pm"])
    s.add_argument("--dry", action="store_true"); s.set_defaults(f=cmd_daily)
    s = sub.add_parser("run"); s.add_argument("id", nargs="?"); s.add_argument("--idea")
    s.set_defaults(f=cmd_run)
    s = sub.add_parser("sweep"); s.set_defaults(f=cmd_sweep)
    a = p.parse_args(argv)
    a.f(a)


if __name__ == "__main__":
    main()
