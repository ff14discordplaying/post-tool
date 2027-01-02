"""チャンネルの概要欄・キーワード・バナーを、YouTube に反映する(1回きりの用事)。

安全のための決まり:
- 広い権限(youtube.force-ssl)は、この用事のあいだだけ使う。保管庫には入れず、毎日の投稿の鍵とは別にする。
- 広い権限の鍵は、どこにも保存しない(この実行の間、メモリにあるだけ)。
- revoke(Google に返して無効にする)は、しない。同じ許可に結びついた毎日の投稿の鍵まで、すべて無効になってしまうため
  (2027-01-02 に、名言と発明・発見の投稿が止まった原因)。
- 動画・コメント・再生リストには触らない。書き換えるのは、チャンネルの概要・キーワード・バナーだけ。
- アイコン(プロフィール画像)は YouTube の API では変えられない。手で入れる。
"""
import json
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from . import config, youtube

SCOPE = "https://www.googleapis.com/auth/youtube.force-ssl"
API = "https://www.googleapis.com/youtube/v3"
UPLOAD = "https://www.googleapis.com/upload/youtube/v3"
REVOKE = "https://oauth2.googleapis.com/revoke"


def _call(method: str, url: str, token: str, body=None, raw: bytes = None, ctype: str = "application/json") -> dict:
    data = raw if raw is not None else (json.dumps(body).encode("utf-8") if body is not None else None)
    req = urllib.request.Request(url, data=data, method=method, headers={
        "Authorization": "Bearer " + token, **({"Content-Type": ctype} if data is not None else {})})
    try:
        with urllib.request.urlopen(req, timeout=120) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        raise youtube.YouTubeError(f"{method} {url.split('?')[0].rsplit('/', 1)[-1]} に失敗: {youtube._reason(e)}")


def keywords_string(words: list) -> str:
    return " ".join(f'"{w}"' if " " in w else w for w in words)


def apply(channel: str, token: str, profile: dict, banner: Path = None) -> list:
    """概要・キーワード(・バナー)を反映する。やったことの一覧を返す。"""
    done = []
    cur = _call("GET", f"{API}/channels?part=id,brandingSettings&mine=true", token)
    if not cur.get("items"):
        raise youtube.YouTubeError("チャンネルが見つかりません")
    item = cur["items"][0]
    bs = item.get("brandingSettings", {})
    ch = bs.setdefault("channel", {})
    ch["description"] = profile["description"]
    ch["keywords"] = keywords_string(profile["keywords"])
    if banner:
        size = banner.stat().st_size
        if size > 6 * 1024 * 1024:
            raise youtube.YouTubeError("バナーが 6MB を超えています")
        up = _call("POST", f"{UPLOAD}/channelBanners/insert?uploadType=media", token,
                   raw=banner.read_bytes(), ctype="image/png")
        bs.setdefault("image", {})["bannerExternalUrl"] = up["url"]
        done.append("バナー")
    body = {"id": item["id"], "brandingSettings": bs}
    part = "brandingSettings"
    loc = profile.get("localizations")
    if loc:   # 英語など、言葉ごとの名前と説明(海外の人には、その言葉で見える)
        ch["defaultLanguage"] = profile.get("language", "ja")
        body["localizations"] = {k: {"title": v["title"][:100], "description": v["description"][:4900]} for k, v in loc.items()}
        part += ",localizations"
        done.append("英語の名前と説明")
    _call("PUT", f"{API}/channels?part={part}", token, body)
    done[:0] = ["概要欄", "キーワード"]
    return done


def revoke(token: str) -> bool:
    try:
        req = urllib.request.Request(REVOKE, data=urllib.parse.urlencode({"token": token}).encode(), method="POST",
                                     headers={"Content-Type": "application/x-www-form-urlencoded"})
        urllib.request.urlopen(req, timeout=30)
        return True
    except Exception:
        return False


def run(channel: str, banner: Path = None) -> None:
    prof = json.loads((config.ROOT / "channels" / f"profile_{channel}.json").read_text(encoding="utf-8-sig"))
    rt = youtube.authorize(channel, scope=SCOPE, store=False)
    try:
        cid, sec = youtube._client(channel)
        tok = youtube._post_form(youtube.TOKEN_URL, {"client_id": cid, "client_secret": sec, "refresh_token": rt,
                                                    "grant_type": "refresh_token"})["access_token"]
        done = apply(channel, tok, prof, banner)
        print("反映しました:", "、".join(done))
    finally:
        print("広い権限の鍵は、保存していません。終わりです")
