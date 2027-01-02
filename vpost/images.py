"""背景の画像。Wikimedia Commons から、使ってよい許諾の画像だけを探して入れる。

許諾は「パブリックドメイン / CC0 / CC BY」だけ。
CC BY-SA(同じ許諾で配る条件)・ND(改変禁止)・NC(商用禁止)は使わない。
画像ごとに、作者と許諾を © 付きで画面の下に出す。
ファイル名が検索語と関係ない画像(関係ない人の写真など)は使わない。
"""
import hashlib
import html
import json
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

API = "https://commons.wikimedia.org/w/api.php"
UA = "vpost/1.0 (personal video project; contact: owner)"
OK_LICENSE = re.compile(r"^(CC BY \d|CC BY-?\d|CC0|Public domain|PD\b)", re.I)
BAD_LICENSE = re.compile(r"(SA|ND|NC)", re.I)
MIN_WIDTH = 700
WATERMARK = re.compile(r"500px|watermark|shutterstock|istock|alamy|getty ?images|dreamstime|depositphotos", re.I)


def _get(url: str, timeout: int = 30) -> bytes:
    """混んでいる時(429)は、待ってからやり直す。"""
    for wait in (0, 5, 15, 30):
        time.sleep(wait)
        req = urllib.request.Request(url, headers={"User-Agent": UA})
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            if e.code not in (429, 503):
                raise
    raise RuntimeError("Commons が混んでいて取れませんでした")


def _json(url: str) -> dict:
    """APIを呼ぶ。「混んでいる」という返事(エラー)は、待ってやり直す。"""
    for wait in (0, 4, 10, 25, 45):
        time.sleep(wait)
        data = json.loads(_get(url))
        err = data.get("error", {}).get("code", "")
        if not err:
            return data
        if not re.search(r"busy|ratelimit|maxlag|overload", err, re.I):
            raise RuntimeError(f"Commons がエラーを返しました: {err}")
    raise RuntimeError("Commons が混んでいて取れませんでした")


def license_ok(name: str) -> bool:
    return bool(name) and bool(OK_LICENSE.match(name.strip())) and not BAD_LICENSE.search(name)


def _strip(s: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", "", s or ""))).strip()


def credit_text(artist: str, lic: str) -> str:
    artist = _strip(artist)[:40]
    if re.match(r"(?i)(public domain|pd)", lic or "") or lic.upper().startswith("CC0"):
        return f"{artist + ' ' if artist else ''}({lic}) / Wikimedia Commons"
    return f"© {artist or '作者不明'} / {lic} / Wikimedia Commons"


def _info(titles: list) -> list:
    """タイトルの束(10件まで)から、許諾の合う画像だけを返す。"""
    params = {"action": "query", "format": "json", "titles": "|".join(titles), "prop": "imageinfo",
              "iiprop": "url|size|mime|extmetadata", "iiurlwidth": "1600"}
    data = _json(API + "?" + urllib.parse.urlencode(params))
    out = []
    for p in (data.get("query", {}).get("pages", {}) or {}).values():
        ii = (p.get("imageinfo") or [{}])[0]
        md = ii.get("extmetadata", {})
        lic = _strip(md.get("LicenseShortName", {}).get("value", ""))
        if not license_ok(lic) or ii.get("mime") not in ("image/jpeg", "image/png"):
            continue
        if ii.get("width", 0) < MIN_WIDTH or not ii.get("thumburl"):
            continue
        meta = " ".join(_strip(md.get(k, {}).get("value", "")) for k in ("Credit", "ImageDescription", "Artist", "Categories", "Copyrighted"))
        if WATERMARK.search(meta):   # 透かしの入った写真は使わない(例: 500px)
            continue
        out.append({"title": p.get("title", ""), "url": ii["thumburl"], "license": lic,
                    "credit": credit_text(md.get("Artist", {}).get("value", ""), lic)})
    return out


def relevant(title: str, query: str) -> bool:
    """画像のファイル名に、検索語の半分以上の語が入っているものだけ使う(関係ない人の写真を避ける)。"""
    toks = [t for t in re.findall(r"[a-z0-9]+", query.lower()) if len(t) >= 3]
    if not toks:
        return False
    name = title.lower()
    return sum(t in name for t in toks) * 2 >= len(toks)


def _search(query: str, want: int = 6, pages: int = 4) -> list:
    out, order, offset = [], {}, 0
    for _ in range(pages):
        params = {"action": "query", "format": "json", "list": "search", "srnamespace": "6",
                  "srsearch": f"{query} filetype:bitmap", "srlimit": "50", "sroffset": str(offset)}
        data = _json(API + "?" + urllib.parse.urlencode(params))
        titles = [x["title"] for x in data.get("query", {}).get("search", [])]
        for t in titles:
            order.setdefault(t, len(order))
        for i in range(0, len(titles), 10):
            out += [c for c in _info(titles[i:i + 10]) if relevant(c["title"], query)]
        nxt = data.get("continue", {}).get("sroffset")
        if len(out) >= want or not nxt:
            break
        offset = nxt
    return sorted(out, key=lambda x: order.get(x["title"], 999))


def search(query: str, want: int = 6, pages: int = 4) -> list:
    """許諾の合う画像の候補を返す: [{title, url, credit, license}]。7日キャッシュつき。"""
    from . import config
    f = config.DATA / "_cache" / ("commons-" + hashlib.sha1(query.lower().encode()).hexdigest()[:16] + ".json")
    if f.exists() and time.time() - f.stat().st_mtime < 7 * 86400:
        return json.loads(f.read_text(encoding="utf-8"))
    res = _search(query, want, pages)
    if res:
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(json.dumps(res, ensure_ascii=False), encoding="utf-8")
    return res


def fetch_for_scenes(queries: list, dest: Path, search_fn=search, get_fn=_get, fallback: bool = True) -> list:
    """場面ごとの検索語から画像を集める。まず未使用の画像、なければ他の場面の候補、
    それでもなければ使った画像を(続けてでなければ)くり返す。候補が全くなければ None。
    返り値: 場面ごとに {file, credit} または None。"""
    dest.mkdir(parents=True, exist_ok=True)
    cache, used, files, res = {}, {}, {}, []   # used: url -> 使った回数, files: url -> 保存名
    prev = None
    for q in queries:
        if q and q not in cache:
            try:
                cache[q] = search_fn(q)
            except Exception as e:
                print(f"画像の検索に失敗({q}): {e}", file=sys.stderr)
                cache[q] = []
    everything = [c for q in queries if q for c in cache.get(q, [])]
    for i, q in enumerate(queries, 1):
        own = cache.get(q, []) if q else []
        pick = next((c for c in own if c["url"] not in used), None)
        if fallback:
            pick = (pick or next((c for c in everything if c["url"] not in used), None)
                    or next((c for c in own + everything if c["url"] != prev), None))
        if not pick:
            res.append(None)
            prev = None
            continue
        url = pick["url"]
        if url not in files:
            ext = ".png" if url.lower().split("?")[0].endswith(".png") else ".jpg"
            f = dest / f"i{i:02d}{ext}"
            try:
                f.write_bytes(get_fn(url, 60))
            except Exception:
                res.append(None)
                prev = None
                continue
            files[url] = f.name
        used[url] = used.get(url, 0) + 1
        prev = url
        res.append({"file": files[url], "credit": pick["credit"]})
    return res
