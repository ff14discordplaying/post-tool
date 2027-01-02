"""横動画のサムネイル(1280x720)を、コードで描く。題と、本物のデータのグラフだけ。"""
import re
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

FONT = r"C:\Windows\Fonts\YuGothB.ttc"
FALLBACK = ["/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc", "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc"]
W, H, SS = 1280, 720, 2
NAVY, YELLOW, CYAN, WHITE = (11, 18, 32), (250, 204, 21), (34, 211, 238), (255, 255, 255)


def _font(size: int):
    for p in [FONT] + FALLBACK:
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


def make(title: str, chart: dict, out: Path) -> Path:
    img = Image.new("RGB", (W * SS, H * SS), NAVY)
    d = ImageDraw.Draw(img, "RGBA")
    # 右: 折れ線(本物のデータ)
    cx0, cx1, cy0, cy1 = int(W * 0.56 * SS), int(W * 0.96 * SS), int(H * 0.16 * SS), int(H * 0.84 * SS)
    series = (chart or {}).get("series") or []
    if series:
        ys = [p[1] for s in series for p in s["points"]]
        xs = [p[0] for s in series for p in s["points"]]
        y0, y1 = min(0, min(ys)), max(ys) * 1.08
        X = lambda x: cx0 + (x - min(xs)) / max(1, max(xs) - min(xs)) * (cx1 - cx0)
        Y = lambda y: cy1 - (y - y0) / (y1 - y0) * (cy1 - cy0)
        for i in range(5):
            gy = cy0 + i * (cy1 - cy0) / 4
            d.line([(cx0, gy), (cx1, gy)], fill=(255, 255, 255, 25), width=2 * SS)
        for s in sorted(series, key=lambda s: s.get("highlight", False)):
            col = YELLOW if s.get("highlight") else tuple(int(s["color"][i:i + 2], 16) for i in (1, 3, 5))
            pts = [(X(x), Y(y)) for x, y in s["points"]]
            d.line(pts, fill=col + (255,), width=(16 if s.get("highlight") else 8) * SS, joint="curve")
            ex, ey = pts[-1]
            r = (14 if s.get("highlight") else 8) * SS
            d.ellipse((ex - r, ey - r, ex + r, ey + r), fill=col + (255,))
    # 左: 題(目立つ数字は黄色)
    font = _font(92 * SS)
    lines = _wrap(d, title, font, int(W * 0.50 * SS))[:4]
    y = int(H * 0.5 * SS) - len(lines) * 55 * SS
    for ln in lines:
        x = int(W * 0.05 * SS)
        for tok in re.split(r"(\d[\d,.]*)", ln):
            if not tok:
                continue
            col = YELLOW if re.fullmatch(r"\d[\d,.]*", tok) else WHITE
            d.text((x, y), tok, font=font, fill=col, stroke_width=4 * SS, stroke_fill=(0, 0, 0))
            x += int(d.textlength(tok, font=font))
        y += 112 * SS
    d.text((int(W * 0.05 * SS), int(H * 0.91 * SS)), "数字の裏側", font=_font(34 * SS), fill=(148, 163, 184))
    img.resize((W, H), Image.LANCZOS).save(out)
    return out
