"""Remotion で動画にする。props.json を作り、npx remotion render を呼ぶ。"""
import json
import os
import shutil
import subprocess
from pathlib import Path

from . import config

PAD_SEC = 0.25  # 場面の間の余白(声の後ろに 0.25 秒の無音が付くので、合わせて約 0.5 秒)


def build_props(script: dict, audio: list, images: list = None, bgm: str = None, wide: bool = False,
                brand: str = "") -> dict:
    """images: 場面ごとに {file, credit} または None。"""
    images = images or [None] * len(audio)
    scenes = []
    for s, a, im in zip(script["scenes"], audio, images):
        frames = int(round((a["seconds"] + PAD_SEC) * config.FPS))
        sc = {"text": s["text"], "audio": a["file"], "frames": frames}
        if im:
            sc.update(image=im["file"], credit=im["credit"])
        if s.get("chart"):   # データの場面(グラフ・数字)
            sc["chart"] = s["chart"]
        if s.get("text_en"):   # 英語の字幕(海外の人向け)
            sc["text_en"] = s["text_en"]
        scenes.append(sc)
    props = {"title": script["title"], "scenes": scenes}
    if wide:
        props["wide"] = True     # 横 1920x1080(コンポジション Wide)
    if brand:
        props["brand"] = brand
    if bgm:
        props["bgm"] = f"{bgm}.mp3"
    return props


def render(job: Path, props: dict, out: Path) -> Path:
    if not (config.REMOTION / "node_modules").exists():
        raise RuntimeError("先に `npm.cmd install` を remotion フォルダで実行してください")
    pub = config.REMOTION / "public" / job.name
    if pub.exists():
        shutil.rmtree(pub)
    shutil.copytree(job / "audio", pub)
    if (job / "images").exists():
        for f in (job / "images").iterdir():
            shutil.copy2(f, pub / f.name)
    if props.get("bgm"):
        src = config.ROOT / "assets" / "bgm" / props["bgm"]
        if src.exists():
            shutil.copy2(src, pub / props["bgm"])
        else:
            props = {k: v for k, v in props.items() if k != "bgm"}
    props = dict(props, folder=job.name)
    pj = job / "props.json"
    pj.write_text(json.dumps(props, ensure_ascii=False, indent=2), encoding="utf-8")
    cmd = ["npx.cmd" if os.name == "nt" else "npx", "remotion", "render", "src/index.ts", "Wide" if props.get("wide") else "Main", str(out),
           f"--props={pj}", "--log=error"]
    r = subprocess.run(cmd, cwd=str(config.REMOTION), capture_output=True, text=True,
                       encoding="utf-8", timeout=1800)
    shutil.rmtree(pub, ignore_errors=True)
    if r.returncode != 0 or not out.exists():
        raise RuntimeError("動画の書き出しに失敗しました:\n" + (r.stderr or r.stdout)[-800:])
    return out
