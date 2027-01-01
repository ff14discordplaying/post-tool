"""使い方: python -m vpost <new|draft|check|voice|render|run|approve|export|sweep> ..."""
import argparse
import json
import re
import shutil
import sys
import time
from datetime import datetime
from pathlib import Path

from . import aiimage, config, daily, images, posting, readcheck, render as rd, script as sc, tuning, voice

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
    from datetime import date
    ch = daily.load_channel(a.channel)
    today = date.today()
    hist = daily.load_history(ch["id"])
    person = {"name": a.person, "field": "指定"} if a.person else daily.pick_person(ch, hist, today)
    jid = f"{ch['id']}-{today:%Y%m%d}" + (f"-{a.slot}" if a.slot else "")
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
        d = posting.auto_publish(j, ch["id"], yt)
        if d["status"] == "published":
            print("公開しました:", d["url"])
            tuning.record_video(ch["id"], person, today, a.slot, data["title"], d["youtube_id"])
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


def cmd_weekly(a):
    """1週間の反応を見て、次の週の台本と話題の選び方を調整する。"""
    print(tuning.weekly(daily.load_channel(a.channel)))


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
