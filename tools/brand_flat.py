"""「数字の裏側」のアイコンとバナーを、コードで描く(AI画像は使わない。すっきりした図の見た目にする)。
バナーの線は、本物のデータ(世界銀行の出生率)で描く。
使い方: python tools\\brand_flat.py <フォルダ>   -> icon_raw.png, banner_raw.png を作る(文字は brand_banner.py が重ねる)"""
import sys
from pathlib import Path

from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from vpost import dataset  # noqa: E402

NAVY, NAVY2 = (11, 18, 32), (18, 30, 54)
YELLOW, CYAN, GREY = (250, 204, 21), (34, 211, 238), (100, 116, 139)
SS = 2   # 2倍の大きさで描いて縮める(ふちをなめらかに)


def gradient(w, h):
    img = Image.new("RGB", (w, h), NAVY)
    px = img.load()
    for y in range(h):
        t = y / h
        c = tuple(int(NAVY[i] * (1 - t) + NAVY2[i] * t) for i in range(3))
        for x in range(w):
            px[x, y] = c
    return img


def series_lines(w, h):
    """本物の出生率(日本・韓国・アメリカ)を、バナーの下に線で描くための点。"""
    try:
        t = next(x for x in dataset.topics() if x["id"] == "fertility")
        d = dataset.fetch(t["indicator"], ["JPN", "KOR", "USA"], 1980, 2024)
        out = []
        for c, col, wd in (("USA", GREY, 7), ("KOR", CYAN, 9), ("JPN", YELLOW, 15)):
            pts = sorted(d[c].items())
            ys = [v for _, v in pts]
            out.append((c, col, wd, [(i / (len(pts) - 1), v / 3.2) for i, (_, v) in enumerate(pts)], ys))
        return out
    except Exception:
        import math
        return [("JPN", YELLOW, 15, [(i / 44, 0.55 - 0.3 * i / 44 + 0.02 * math.sin(i)) for i in range(45)], [])]


def banner(path: Path, w=2560, h=1440):
    img = gradient(w * SS // 2, h * SS // 2)   # 描く場所(あとで w x h にする)
    W, H = img.size
    d = ImageDraw.Draw(img, "RGBA")
    for i in range(1, 12):   # うすい方眼
        d.line([(0, H * i / 12), (W, H * i / 12)], fill=(255, 255, 255, 14), width=2)
    for i in range(1, 24):
        d.line([(W * i / 24, 0), (W * i / 24, H)], fill=(255, 255, 255, 10), width=2)
    base, top = H * 0.93, H * 0.52
    for c, col, wd, pts, _ in series_lines(W, H):
        xy = [(W * (0.02 + 0.96 * x), base - (base - top) * min(1.0, y) * 1.15) for x, y in pts]
        d.line(xy, fill=col + (235,), width=wd * SS // 2, joint="curve")
        ex, ey = xy[-1]
        r = wd * SS // 2 * 0.9
        d.ellipse((ex - r, ey - r, ex + r, ey + r), fill=col + (255,))
    img.resize((w, h), Image.LANCZOS).convert("RGB").save(path)


def icon(path: Path, s=1024):
    big = s * SS
    img = Image.new("RGB", (big, big), NAVY)
    d = ImageDraw.Draw(img, "RGBA")
    c = big / 2
    d.ellipse((c - big * 0.43, c - big * 0.43, c + big * 0.43, c + big * 0.43), outline=YELLOW + (255,), width=int(big * 0.028))
    bars = [0.15, 0.24, 0.18, 0.33, 0.44]
    bw, gap = big * 0.078, big * 0.034
    x0 = c - (len(bars) * bw + (len(bars) - 1) * gap) / 2
    for i, v in enumerate(bars):
        x = x0 + i * (bw + gap)
        y1 = c + big * 0.21
        d.rounded_rectangle((x, y1 - big * v, x + bw, y1), radius=bw * 0.2, fill=(CYAN if i % 2 == 0 else YELLOW) + (255,))
    d.line([(x0 + bw / 2 + i * (bw + gap), c + big * 0.21 - big * v - big * 0.05) for i, v in enumerate(bars)],
           fill=(255, 255, 255, 230), width=int(big * 0.012), joint="curve")
    img.resize((s, s), Image.LANCZOS).save(path)


if __name__ == "__main__":
    out = Path(sys.argv[1])
    out.mkdir(parents=True, exist_ok=True)
    banner(out / "banner_raw.png")
    icon(out / "icon_raw.png")
    print("ok", out)
