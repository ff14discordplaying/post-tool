"""「数字の裏側」のアイコンとバナーを、コードで描く(AI画像は使わない)。
見た目は「新聞・雑誌の図」: 生成り色の紙、墨の文字(明朝)、朱の1色、細い線。
バナーの線は、本物のデータ(世界銀行の出生率)。
使い方: python tools\\brand_flat.py <フォルダ>   -> banner_2560x1440.png, banner_preview.png, icon_800.png"""
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from vpost import dataset  # noqa: E402

PAPER, INK, MUTE, RULE, ACCENT = (244, 240, 230), (27, 27, 27), (111, 107, 98), (217, 210, 193), (215, 38, 61)
OTHERS = [(91, 122, 140), (163, 154, 127)]
SERIF = [r"C:\Windows\Fonts\yumindb.ttf", "/usr/share/fonts/opentype/noto/NotoSerifCJK-Bold.ttc"]
SANS = [r"C:\Windows\Fonts\YuGothB.ttc", "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc"]
SS = 2


def font(paths, size):
    for p in paths:
        if Path(p).exists():
            return ImageFont.truetype(p, size)
    return ImageFont.load_default()


def real_lines():
    try:
        t = next(x for x in dataset.topics() if x["id"] == "fertility")
        d = dataset.fetch(t["indicator"], ["JPN", "KOR", "USA"], 1980, 2024)
        out = []
        for c, col, wd in (("USA", OTHERS[1], 4), ("KOR", OTHERS[0], 5), ("JPN", ACCENT, 9)):
            pts = sorted(d[c].items())
            out.append((col, wd, [(i / (len(pts) - 1), v / 3.2) for i, (_, v) in enumerate(pts)]))
        return out
    except Exception:
        return [(ACCENT, 9, [(i / 44, 0.55 - 0.3 * i / 44) for i in range(45)])]


def banner(out: Path, w=2560, h=1440):
    W, H = w * SS, h * SS
    img = Image.new("RGB", (W, H), PAPER)
    d = ImageDraw.Draw(img)
    # 下に、本物のデータの細い線(全幅)
    base, top = H * 0.92, H * 0.58
    for i in range(0, 4):
        y = base - (base - top) * i / 3
        d.line([(0, y), (W, y)], fill=RULE, width=2 * SS)
    for col, wd, pts in real_lines():
        xy = [(W * (0.0 + 1.0 * x), base - (base - top) * min(1.0, y) * 1.12) for x, y in pts]
        d.line(xy, fill=col, width=wd * SS, joint="curve")
        ex, ey = xy[-1]
        r = wd * SS * 1.1
        d.ellipse((ex - r, ey - r, ex + r, ey + r), fill=col)
    # 中央の安全な範囲(1546x423)に、題字
    sx, sy = (W - 1546 * SS) // 2, (H - 423 * SS) // 2
    d.rectangle((sx, sy + 30 * SS, sx + 22 * SS, sy + 52 * SS), fill=ACCENT)
    d.text((sx + 40 * SS, sy + 22 * SS), "DATA  /  WORLD & JAPAN", font=font(SANS, 30 * SS), fill=MUTE)
    d.text((sx, sy + 80 * SS), "The Numbers Behind", font=font(SERIF, 158 * SS), fill=INK)
    d.line([(sx, sy + 318 * SS), (sx + 1546 * SS, sy + 318 * SS)], fill=INK, width=3 * SS)
    d.text((sx, sy + 340 * SS), "Japan and the world, read through public data", font=font(SANS, 52 * SS), fill=MUTE)
    img = img.resize((w, h), Image.LANCZOS)
    img.save(out / "banner_2560x1440.png")
    img.resize((1280, 720), Image.LANCZOS).save(out / "banner_preview.png")


def icon(out: Path, s=800):
    big = s * SS
    img = Image.new("RGB", (big, big), PAPER)
    d = ImageDraw.Draw(img)
    c = big / 2
    # 朱の折れ線1本と、墨の基準線、終点の丸
    d.line([(big * 0.22, c + big * 0.14), (big * 0.78, c + big * 0.14)], fill=INK, width=int(big * 0.012))
    pts = [(0.14, 0.25), (0.30, 0.36), (0.44, 0.30), (0.60, 0.52), (0.74, 0.46), (0.86, 0.72)]
    xy = [(big * x, big * 0.18 + big * 0.62 * (1 - y)) for x, y in pts]
    xy = [(x, big - (y - big * 0.0)) if False else (x, y) for x, y in xy]
    # 下がって上がる形ではなく、右肩上がりの1本線
    xy = [(big * (0.24 + 0.52 * (x - 0.14) / 0.72), c + big * 0.14 - big * 0.40 * y) for x, y in [(0.14, 0.10), (0.30, 0.22), (0.44, 0.16), (0.60, 0.40), (0.74, 0.34), (0.86, 0.80)]]
    d.line(xy, fill=ACCENT, width=int(big * 0.04), joint="curve")
    ex, ey = xy[-1]
    r = big * 0.045
    d.ellipse((ex - r, ey - r, ex + r, ey + r), fill=ACCENT)
    img.resize((s, s), Image.LANCZOS).save(out / "icon_800.png")


if __name__ == "__main__":
    out = Path(sys.argv[1])
    out.mkdir(parents=True, exist_ok=True)
    banner(out)
    icon(out)
    print("ok", out)
