"""チャンネルのバナーとアイコンを仕上げる。
使い方: python tools\\brand_banner.py <フォルダ> "<チャンネル名>" "<ひとこと>" [<文字の色 #RRGGBB>]
<フォルダ> に banner_raw.png と icon_raw.png があること。
出力: banner_2560x1440.png(中央 1546x423 に文字が収まる)、banner_preview.png、icon_800.png"""
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

FONT = r"C:\Windows\Fonts\YuGothB.ttc"
W, H = 2560, 1440
SAFE_W, SAFE_H = 1546, 423   # どの画面でも見える中央の範囲


def fit_font(draw, text, max_w, start):
    size = start
    while size > 20:
        f = ImageFont.truetype(FONT, size)
        if draw.textlength(text, font=f) <= max_w:
            return f
        size -= 4
    return ImageFont.truetype(FONT, 20)


def main(folder: str, title: str, tagline: str, color: str = "#FFD166") -> None:
    d = Path(folder)
    img = Image.open(d / "banner_raw.png").convert("RGB")
    r = max(W / img.width, H / img.height)   # 画面いっぱいに広げて、はみ出しを切る
    img = img.resize((int(img.width * r) + 1, int(img.height * r) + 1), Image.LANCZOS)
    x0, y0 = (img.width - W) // 2, (img.height - H) // 2
    img = img.crop((x0, y0, x0 + W, y0 + H)).convert("RGBA")
    box = Image.new("RGBA", img.size, (0, 0, 0, 0))
    bd = ImageDraw.Draw(box)
    bx0, by0 = (W - SAFE_W) // 2, (H - SAFE_H) // 2
    bd.rounded_rectangle((bx0, by0, bx0 + SAFE_W, by0 + SAFE_H), radius=40, fill=(0, 0, 0, 120))
    img = Image.alpha_composite(img, box)
    dr = ImageDraw.Draw(img)
    ft = fit_font(dr, title, SAFE_W - 120, 200)
    fs = fit_font(dr, tagline, SAFE_W - 160, 72)
    th, sh = ft.size, fs.size
    y = by0 + (SAFE_H - (th + 30 + sh)) // 2 - 8
    dr.text((W / 2, y), title, font=ft, fill=color, anchor="ma", stroke_width=6, stroke_fill=(0, 0, 0, 255))
    dr.text((W / 2, y + th + 30), tagline, font=fs, fill="#FFFFFF", anchor="ma", stroke_width=3, stroke_fill=(0, 0, 0, 255))
    img = img.convert("RGB")
    img.save(d / "banner_2560x1440.png")
    img.resize((1280, 720), Image.LANCZOS).save(d / "banner_preview.png")
    Image.open(d / "icon_raw.png").convert("RGB").resize((800, 800), Image.LANCZOS).save(d / "icon_800.png")
    print("ok", d)


if __name__ == "__main__":
    a = sys.argv
    main(a[1], a[2], a[3], *(a[4:5]))
