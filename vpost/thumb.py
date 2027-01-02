"""横動画のサムネイル(1280x720)を、コードで描く。紙の色、明朝の題、朱の数字、本物のデータの線だけ。"""
import re
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

SERIF = [r"C:\Windows\Fonts\yumindb.ttf", "/usr/share/fonts/opentype/noto/NotoSerifCJK-Bold.ttc"]
SANS = [r"C:\Windows\Fonts\YuGothB.ttc", "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc"]
W, H, SS = 1280, 720, 2
PAPER, INK, MUTE, RULE, ACCENT = (244, 240, 230), (27, 27, 27), (111, 107, 98), (217, 210, 193), (215, 38, 61)
OTHERS = [(91, 122, 140), (163, 154, 127), (140, 106, 90), (110, 154, 154)]


def _font(paths, size: int):
    for p in paths:
        if Path(p).exists():
            return ImageFont.truetype(p, size)
    return ImageFont.load_default()


def _wrap(d, text: str, font, max_w: int) -> list:
    lines, cur = [], ""
    for ch in re.findall(r"\d[\d,.]*|.", text):   # 数字(1.15 など)は、途中で切らない
        if d.textlength(cur + ch, font=font) > max_w and cur:
            lines.append(cur)
            cur = ch
        else:
            cur += ch
    return lines + ([cur] if cur else [])


def make_photo(title: str, photo: Path, out: Path) -> Path:
    """写真のサムネイル: 写真を全面に、左を暗くして、大きな題を載せる(写真がなければ紙の色)。"""
    base = Image.new("RGB", (W * SS, H * SS), (27, 27, 27))
    try:
        im = Image.open(photo).convert("RGB")
        r = max(W * SS / im.width, H * SS / im.height)
        im = im.resize((int(im.width * r) + 1, int(im.height * r) + 1), Image.LANCZOS)
        x0, y0 = (im.width - W * SS) // 2, (im.height - H * SS) // 2
        base = im.crop((x0, y0, x0 + W * SS, y0 + H * SS))
    except Exception:
        pass
    shade = Image.new("RGBA", base.size, (0, 0, 0, 0))
    sd = ImageDraw.Draw(shade)
    for x in range(base.width):   # 左ほど暗く
        a = int(215 * max(0.0, 1 - x / (base.width * 0.75)))
        sd.line([(x, 0), (x, base.height)], fill=(0, 0, 0, a))
    img = Image.alpha_composite(base.convert("RGBA"), shade)
    d = ImageDraw.Draw(img)
    font = _font(SANS, 92 * SS)
    lines = _wrap(d, title, font, int(W * 0.62 * SS))[:4]
    y = int(H * 0.5 * SS) - len(lines) * 56 * SS
    for ln in lines:
        x = int(W * 0.05 * SS)
        for tok in re.split(r"(\d[\d,.]*)", ln):
            if not tok:
                continue
            col = (250, 204, 21) if re.fullmatch(r"\d[\d,.]*", tok) else (255, 255, 255)
            d.text((x, y), tok, font=font, fill=col, stroke_width=5 * SS, stroke_fill=(0, 0, 0))
            x += int(d.textlength(tok, font=font))
        y += 114 * SS
    img.convert("RGB").resize((W, H), Image.LANCZOS).save(out)
    return out


def make(title: str, chart: dict, out: Path) -> Path:
    img = Image.new("RGB", (W * SS, H * SS), PAPER)
    d = ImageDraw.Draw(img)
    cx0, cx1, cy0, cy1 = int(W * 0.56 * SS), int(W * 0.95 * SS), int(H * 0.16 * SS), int(H * 0.80 * SS)
    series = (chart or {}).get("series") or []
    if series:
        ys = [p[1] for s in series for p in s["points"]]
        xs = [p[0] for s in series for p in s["points"]]
        y0, y1 = min(0, min(ys)), max(ys) * 1.08
        X = lambda x: cx0 + (x - min(xs)) / max(1, max(xs) - min(xs)) * (cx1 - cx0)
        Y = lambda y: cy1 - (y - y0) / (y1 - y0) * (cy1 - cy0)
        for i in range(5):
            gy = cy0 + i * (cy1 - cy0) / 4
            d.line([(cx0, gy), (cx1, gy)], fill=INK if i == 4 else RULE, width=(3 if i == 4 else 2) * SS)
        oi = 0
        for s in sorted(series, key=lambda s: s.get("highlight", False)):
            if s.get("highlight"):
                col, wd = ACCENT, 12
            else:
                col, wd = OTHERS[oi % len(OTHERS)], 6
                oi += 1
            pts = [(X(x), Y(y)) for x, y in s["points"]]
            d.line(pts, fill=col, width=wd * SS, joint="curve")
            ex, ey = pts[-1]
            r = wd * SS * 0.9
            d.ellipse((ex - r, ey - r, ex + r, ey + r), fill=col)
    d.rectangle((int(W * 0.05 * SS), int(H * 0.09 * SS), int(W * 0.05 * SS) + 26 * SS, int(H * 0.09 * SS) + 26 * SS), fill=ACCENT)
    d.text((int(W * 0.05 * SS) + 44 * SS, int(H * 0.085 * SS)), "数字の裏側", font=_font(SANS, 34 * SS), fill=MUTE)
    font = _font(SERIF, 96 * SS)
    lines = _wrap(d, title, font, int(W * 0.48 * SS))[:4]
    y = int(H * 0.52 * SS) - len(lines) * 58 * SS
    for ln in lines:
        x = int(W * 0.05 * SS)
        for tok in re.split(r"(\d[\d,.]*)", ln):
            if not tok:
                continue
            col = ACCENT if re.fullmatch(r"\d[\d,.]*", tok) else INK
            d.text((x, y), tok, font=font, fill=col)
            x += int(d.textlength(tok, font=font))
        y += 118 * SS
    img.resize((W, H), Image.LANCZOS).save(out)
    return out