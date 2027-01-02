"""世界の公開データ(世界銀行 WDI、CC BY 4.0)を取って、グラフ用のデータと「使ってよい数字」を作る。

決まり:
- 数字はここ(プログラム)が作る。AI は、ここが渡した数字だけを文章に使ってよい(editor.py が照合する)。
- 出どころは、必ず画面に出す。
"""
import json
import re
import time
import urllib.error
import urllib.request
from pathlib import Path

from . import config

WB_URL = "https://api.worldbank.org/v2/country/{c}/indicator/{i}?format=json&date={a}:{b}&per_page=5000"
SOURCE = "世界銀行 World Development Indicators (CC BY 4.0)"

COUNTRY = {  # ISO3: (日本語, English)
    "JPN": ("日本", "Japan"), "USA": ("アメリカ", "US"), "CHN": ("中国", "China"), "IND": ("インド", "India"),
    "DEU": ("ドイツ", "Germany"), "GBR": ("イギリス", "UK"), "KOR": ("韓国", "Korea"), "FRA": ("フランス", "France"),
    "ITA": ("イタリア", "Italy"), "BRA": ("ブラジル", "Brazil"), "IDN": ("インドネシア", "Indonesia"),
    "MEX": ("メキシコ", "Mexico"), "CAN": ("カナダ", "Canada"), "AUS": ("オーストラリア", "Australia"),
    "THA": ("タイ", "Thailand"), "VNM": ("ベトナム", "Vietnam"), "NGA": ("ナイジェリア", "Nigeria"),
    "TUR": ("トルコ", "Turkey"), "SGP": ("シンガポール", "Singapore"), "RUS": ("ロシア", "Russia"),
    "SWE": ("スウェーデン", "Sweden"), "ESP": ("スペイン", "Spain"), "POL": ("ポーランド", "Poland"),
}
HIGHLIGHT = "#FACC15"
PALETTE = ["#60A5FA", "#F472B6", "#34D399", "#FB923C", "#A78BFA", "#22D3EE", "#F87171"]


class DataError(Exception):
    pass


def topics() -> list:
    return json.loads((config.ROOT / "channels" / "suuji_topics.json").read_text(encoding="utf-8-sig"))


def _cache_path(key: str) -> Path:
    return config.DATA / "_cache" / "wb" / (re.sub(r"[^A-Za-z0-9_.-]", "_", key) + ".json")


def fetch(indicator: str, countries: list, start: int, end: int, opener=None, max_age_days: int = 3) -> dict:
    """{iso3: {year: value}}。1日に何度も呼ばないよう、3日キャッシュする。"""
    key = f"{indicator}_{'-'.join(sorted(countries))}_{start}_{end}"
    cp = _cache_path(key)
    if cp.exists() and time.time() - cp.stat().st_mtime < max_age_days * 86400:
        raw = json.loads(cp.read_text(encoding="utf-8"))
    else:
        url = WB_URL.format(c=";".join(countries), i=indicator, a=start, b=end)
        last = None
        for _ in range(4):
            try:
                with (opener or urllib.request.urlopen)(urllib.request.Request(url, headers={"User-Agent": "post-tool/1.0"}), timeout=60) as r:
                    raw = json.load(r)
                break
            except (urllib.error.URLError, TimeoutError, ValueError) as e:
                last = e
                time.sleep(3)
        else:
            raise DataError(f"世界銀行のデータを取れませんでした: {last}")
        cp.parent.mkdir(parents=True, exist_ok=True)
        cp.write_text(json.dumps(raw), encoding="utf-8")
    if not isinstance(raw, list) or len(raw) < 2 or not raw[1]:
        raise DataError("世界銀行のデータが空です")
    out = {}
    for rec in raw[1]:
        if rec.get("value") is None or rec.get("countryiso3code") not in countries:
            continue
        out.setdefault(rec["countryiso3code"], {})[int(rec["date"])] = float(rec["value"])
    return out


def fv(v: float, dec: int = 1) -> str:
    """数字を、画面と文章で同じ書き方にそろえる(例: 34,000 / 1.2)。"""
    if dec <= 0 or abs(v) >= 1000:
        return f"{round(v):,}"
    s = f"{v:.{dec}f}"
    return s.rstrip("0").rstrip(".") if "." in s else s


def name(iso: str, lang: str = "ja") -> str:
    return COUNTRY[iso][0 if lang == "ja" else 1]


def latest_year(data: dict, countries: list) -> int:
    """全部の国に値がある、いちばん新しい年。"""
    common = set.intersection(*[set(data[c]) for c in countries if c in data]) if data else set()
    if not common:
        raise DataError("共通する年がありません")
    return max(common)


def facts(topic: dict, data: dict) -> tuple:
    """(文章の事実の一覧, 使ってよい数字の集合)。文章に使えるのは、ここにある数字と年だけ。"""
    dec = topic.get("decimals", 1)
    unit = topic["unit"]
    cs = [c for c in topic["countries"] if c in data]
    last = latest_year(data, cs)
    lines, nums = [], set()

    def add(text: str, *vals):
        lines.append(text)
        for x in vals:
            nums.add(x)

    for c in cs:
        ys = sorted(data[c])
        first_y, v0 = ys[0], data[c][ys[0]]
        v1 = data[c][last]
        pk_y = max(data[c], key=data[c].get)
        pv = data[c][pk_y]
        mn_y = min(data[c], key=data[c].get)
        mv = data[c][mn_y]
        add(f"{name(c)}: {first_y}年は{fv(v0, dec)}{unit}、{last}年は{fv(v1, dec)}{unit}", str(first_y), fv(v0, dec), str(last), fv(v1, dec))
        add(f"{name(c)}: 最も高かったのは{pk_y}年の{fv(pv, dec)}{unit}、最も低かったのは{mn_y}年の{fv(mv, dec)}{unit}",
            str(pk_y), fv(pv, dec), str(mn_y), fv(mv, dec))
        if v0:
            r = v1 / v0
            add(f"{name(c)}: {first_y}年から{last}年で{r:.1f}倍(変化 {((r - 1) * 100):+.0f}%)", f"{r:.1f}", f"{abs((r - 1) * 100):.0f}")
    rank = sorted(cs, key=lambda c: -data[c][last])
    add(f"{last}年の高い順: " + "、".join(f"{i + 1}位{name(c)}({fv(data[c][last], dec)})" for i, c in enumerate(rank)),
        *[fv(data[c][last], dec) for c in rank])
    return lines, nums


def numbers_in(text: str) -> list:
    return re.findall(r"\d[\d,]*\.?\d*", text)


def check_numbers(text: str, allowed: set, years: range) -> list:
    """文章の数字が、渡した数字に含まれるか照合する。含まれないものの一覧を返す。"""
    bad = []
    for tok in numbers_in(text):
        t = tok.rstrip(".").rstrip(",")
        if not t:
            continue
        plain = t.replace(",", "")
        try:
            if float(plain) <= 10 and float(plain) == int(float(plain)) and "." not in plain:
                continue   # 1〜10 の整数(「3つ」「2位」など)はよい
            if "." not in plain and int(plain) in years:
                continue
        except ValueError:
            pass
        if t in allowed or plain in {a.replace(",", "") for a in allowed}:
            continue
        bad.append(t)
    return bad


# ---- グラフ用データ ----

def _color(i: int, iso: str, highlight: str) -> str:
    return HIGHLIGHT if iso == highlight else PALETTE[i % len(PALETTE)]


def chart_line(topic: dict, data: dict, countries: list, y0: int, y1: int, highlight: str = "JPN", title: str = None) -> dict:
    dec = topic.get("decimals", 1)
    series = []
    for i, c in enumerate([c for c in countries if c in data]):
        pts = [[y, round(v, 3)] for y, v in sorted(data[c].items()) if y0 <= y <= y1]
        if len(pts) < 2:
            continue
        series.append({"name": name(c), "name_en": name(c, "en"), "color": _color(i, c, highlight), "highlight": c == highlight,
                       "points": pts, "last": fv(pts[-1][1], dec)})
    if not series:
        raise DataError("グラフにする点がありません")
    return {"type": "line", "title": title or topic["title"], "title_en": topic.get("title_en", ""), "unit": topic["unit"],
            "unit_en": topic.get("unit_en", ""), "source": SOURCE, "series": series}


def chart_bar(topic: dict, data: dict, countries: list, year: int, highlight: str = "JPN", title: str = None) -> dict:
    dec = topic.get("decimals", 1)
    rows = [(c, data[c][year]) for c in countries if c in data and year in data[c]]
    rows.sort(key=lambda r: -r[1])
    if not rows:
        raise DataError("棒グラフにする値がありません")
    return {"type": "bar", "title": title or f"{topic['title']}({year}年)", "title_en": f"{topic.get('title_en', '')} ({year})",
            "unit": topic["unit"], "unit_en": topic.get("unit_en", ""), "source": SOURCE, "year": year,
            "bars": [{"name": name(c), "name_en": name(c, "en"), "color": _color(i, c, highlight), "value": round(v, 3), "label": fv(v, dec)}
                     for i, (c, v) in enumerate(rows)]}


def chart_number(topic: dict, data: dict, country: str, year: int, label: str = None) -> dict:
    dec = topic.get("decimals", 1)
    v = data[country][year]
    return {"type": "number", "title": topic["title"], "title_en": topic.get("title_en", ""),
            "unit": f"{name(country)} {year}年", "unit_en": f"{name(country, 'en')} {year}", "source": SOURCE,
            "big": {"value": fv(v, dec) + topic.get("short_unit", ""), "label": label or f"{name(country)}の{topic['title']}",
                    "label_en": f"{name(country, 'en')}: {topic.get('title_en', '')}"}}
