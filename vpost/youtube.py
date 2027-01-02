"""YouTube への投稿。チャンネルごとにサインインを1回だけ行い、鍵は資格情報マネージャーに入れる。

権限は「動画を上げる」だけ(youtube.upload)。見る・消す・直す権限は取らない。
クライアントID/シークレットは .env(post-tool か video-ai-tool)から読む。
"""
import base64
import hashlib
import http.client
import http.server
import json
import os
import re
import secrets
import time
import urllib.error
import urllib.parse
import urllib.request
import webbrowser
from pathlib import Path

from . import config

AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_URL = "https://oauth2.googleapis.com/token"
# 投稿(upload)と、自分のチャンネルの数字を読む(analytics.readonly)だけ。消す・書き換える権限は持たない
SCOPE = "https://www.googleapis.com/auth/youtube.upload https://www.googleapis.com/auth/yt-analytics.readonly"
ANALYTICS_URL = "https://youtubeanalytics.googleapis.com/v2/reports"
UPLOAD_URL = ("https://www.googleapis.com/upload/youtube/v3/videos"
              "?uploadType=resumable&part=snippet,status")
SERVICE = "vpost"
DISCLOSURE = "※この動画はAIで台本・音声・映像を作っています。"


class YouTubeError(Exception):
    pass


def _env() -> dict:
    env = {}
    for p in (config.ROOT.parent / "video-ai-tool" / ".env", config.ROOT / ".env"):
        if p.exists():
            for line in p.read_text(encoding="utf-8-sig").splitlines():
                m = re.match(r"\s*([A-Z_]+)\s*=\s*(.*?)\s*$", line)
                if m and not line.lstrip().startswith("#"):
                    env[m.group(1)] = m.group(2).strip("'\"")
    return env


def _client(channel: str = "") -> tuple:
    """チャンネル専用の鍵(GOOGLE_CLIENT_ID__<チャンネル>)があればそれを、なければ共通の鍵を使う。
    Google Cloud のプロジェクトごとに、1日の投稿数の上限があるため、チャンネルを分けて使えるようにする。"""
    e = _env()
    sfx = "__" + re.sub(r"[^A-Z0-9]", "_", channel.upper()) if channel else ""
    cid = (sfx and (os.environ.get("GOOGLE_CLIENT_ID" + sfx) or e.get("GOOGLE_CLIENT_ID" + sfx))) \
        or os.environ.get("GOOGLE_CLIENT_ID") or e.get("GOOGLE_CLIENT_ID")
    sec = (sfx and (os.environ.get("GOOGLE_CLIENT_SECRET" + sfx) or e.get("GOOGLE_CLIENT_SECRET" + sfx))) \
        or os.environ.get("GOOGLE_CLIENT_SECRET") or e.get("GOOGLE_CLIENT_SECRET")
    if not cid or not sec:
        raise YouTubeError("GOOGLE_CLIENT_ID と GOOGLE_CLIENT_SECRET が .env にありません")
    return cid, sec


def _post_form(url: str, data: dict) -> dict:
    req = urllib.request.Request(url, data=urllib.parse.urlencode(data).encode(), method="POST",
                                 headers={"Content-Type": "application/x-www-form-urlencoded"})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return json.loads(r.read())
    except urllib.error.HTTPError as e:
        raise YouTubeError(f"Googleの認証でエラーになりました(HTTP {e.code})") from None
    except urllib.error.URLError:
        raise YouTubeError("Googleに接続できませんでした") from None


def token_name(channel: str) -> str:
    return f"youtube-{channel}"


def authorize(channel: str, open_browser=webbrowser.open, timeout: int = 300,
              scope: str = None, store: bool = True) -> str:
    """ブラウザでサインインして、更新用の鍵を得る。store=False なら保管庫には入れず、鍵を返すだけ(1回きりの用事用)。"""
    """本人がブラウザでサインインし、投稿先のチャンネルを選ぶ。"""
    cid, sec = _client(channel)
    verifier = secrets.token_urlsafe(64)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    state = secrets.token_urlsafe(24)
    got = {}

    class H(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            q = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
            ok = q.get("state", [""])[0] == state and "code" in q
            if ok:
                got["code"] = q["code"][0]
            body = ("サインインできました。このタブは閉じて大丈夫です。" if ok
                    else "このリクエストは受け付けません。").encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *a):
            pass

    srv = http.server.HTTPServer(("127.0.0.1", 0), H)  # このPCからしか入れない
    srv.timeout = timeout
    redirect = f"http://127.0.0.1:{srv.server_port}"
    auth_url = AUTH_URL + "?" + urllib.parse.urlencode({
        "client_id": cid, "redirect_uri": redirect, "response_type": "code", "scope": scope or SCOPE,
        "state": state, "code_challenge": challenge, "code_challenge_method": "S256",
        "access_type": "offline", "prompt": "consent select_account"})
    print("ブラウザが開かない・許可されない時は、次の住所を、いつも使っている Chrome にはりつけてください:")
    print(auth_url)   # 秘密は入っていない(鍵そのものではなく、サインインの入口)
    open_browser(auth_url)
    deadline = time.time() + timeout
    while "code" not in got and time.time() < deadline:
        srv.handle_request()
    srv.server_close()
    if "code" not in got:
        raise YouTubeError("サインインが完了しませんでした")
    tok = _post_form(TOKEN_URL, {"code": got["code"], "client_id": cid, "client_secret": sec,
                                 "redirect_uri": redirect, "grant_type": "authorization_code",
                                 "code_verifier": verifier})
    if "refresh_token" not in tok:
        raise YouTubeError("リフレッシュトークンが返りませんでした")
    if not store:
        return tok["refresh_token"]
    import keyring
    keyring.set_password(SERVICE, token_name(channel), tok["refresh_token"])
    return tok["refresh_token"]


def analytics(channel: str, start: str, end: str, max_results: int = 50) -> list:
    """自分のチャンネルの、動画ごとの数字(読むだけ)。[{video, views, ...}] を返す。"""
    q = {"ids": "channel==MINE", "startDate": start, "endDate": end, "dimensions": "video", "sort": "-views",
         "maxResults": str(max_results),
         "metrics": "views,averageViewDuration,averageViewPercentage,likes,comments,subscribersGained"}
    req = urllib.request.Request(ANALYTICS_URL + "?" + urllib.parse.urlencode(q),
                                 headers={"Authorization": "Bearer " + _access_token(channel)})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            data = json.load(r)
    except urllib.error.HTTPError as e:
        raise YouTubeError(f"アナリティクスを読めませんでした: {_reason(e)}")
    cols = [c["name"] for c in data.get("columnHeaders", [])]
    return [dict(zip(cols, row)) for row in data.get("rows", [])]


def set_thumbnail(channel: str, video_id: str, png: Path) -> None:
    """動画のサムネイルを付ける(アップロードの権限でできる)。2MB まで。"""
    data = png.read_bytes()
    if len(data) > 2 * 1024 * 1024:
        raise YouTubeError("サムネイルが 2MB を超えています")
    req = urllib.request.Request(
        "https://www.googleapis.com/upload/youtube/v3/thumbnails/set?uploadType=media&videoId="
        + urllib.parse.quote(video_id), data=data, method="POST",
        headers={"Authorization": "Bearer " + _access_token(channel), "Content-Type": "image/png"})
    try:
        urllib.request.urlopen(req, timeout=120).read()
    except urllib.error.HTTPError as e:
        raise YouTubeError(f"サムネイルを付けられませんでした(HTTP {e.code}){_reason(e)}") from None


def _env_refresh(channel: str) -> str:
    """クラウド用: 環境変数(GitHub の秘密)から更新用の鍵を読む。名前に TOKEN を含むので AI には渡らない。"""
    return os.environ.get("YT_REFRESH_TOKEN_" + re.sub(r"[^A-Z0-9]", "_", channel.upper()), "")


def is_signed_in(channel: str) -> bool:
    if _env_refresh(channel):
        return True
    import keyring
    return bool(keyring.get_password(SERVICE, token_name(channel)))


def _access_token(channel: str) -> str:
    rt = _env_refresh(channel)
    if not rt:
        import keyring
        rt = keyring.get_password(SERVICE, token_name(channel))
    if not rt:
        raise YouTubeError(f"{channel} は YouTube にサインインしていません。yt-auth {channel} を実行してください")
    cid, sec = _client(channel)
    return _post_form(TOKEN_URL, {"client_id": cid, "client_secret": sec, "refresh_token": rt,
                                  "grant_type": "refresh_token"})["access_token"]


def build_meta(post: dict, privacy: str = "public", tags: list = None, suffix: str = " #Shorts", publish_at: str = None) -> dict:
    title = f"{post['title']}{suffix}"[:100]
    credits = "".join(f"\n- {c}" for c in dict.fromkeys(post.get("credits", [])))
    desc = (f"{post['text']}\n\n{post.get('disclosure', DISCLOSURE)}"
            + (f"\n\n画像:{credits}" if credits else "") + f"\n\n{suffix.strip()}")
    if "<" in title or ">" in title or "<" in desc or ">" in desc:
        raise YouTubeError("題名や説明に < > は使えません")
    if privacy not in ("public", "unlisted", "private"):
        raise YouTubeError("privacy は public / unlisted / private のどれか")
    meta = {"snippet": {"title": title, "description": desc[:4900], "tags": (tags or [])[:15],
                        "categoryId": "27"},  # 27 = 教育
            "status": {"privacyStatus": privacy, "selfDeclaredMadeForKids": False}}
    if publish_at:   # 予約公開: 非公開で上げて、時刻になったら YouTube が公開する
        meta["status"]["privacyStatus"] = "private"
        meta["status"]["publishAt"] = publish_at
    if post.get("language"):   # 元の言葉を伝える(自動吹き替えの精度のため)
        meta["snippet"]["defaultLanguage"] = post["language"]
        meta["snippet"]["defaultAudioLanguage"] = post["language"]
    loc = post.get("localizations") or {}
    if loc:
        meta["localizations"] = {}
        for lang, v in loc.items():
            t, d = str(v.get("title", ""))[:100], str(v.get("description", ""))[:4900]
            if t and "<" not in t + d and ">" not in t + d:
                meta["localizations"][lang] = {"title": t, "description": d}
        if not meta["localizations"]:
            meta.pop("localizations")
    return meta


def upload(channel: str, video: Path, meta: dict) -> str:
    """動画を上げて、動画IDを返す。"""
    token = _access_token(channel)
    size = video.stat().st_size
    url = UPLOAD_URL + (",localizations" if meta.get("localizations") else "")   # 英語の題名・説明つき
    req = urllib.request.Request(url, data=json.dumps(meta).encode(), method="POST", headers={
        "Authorization": f"Bearer {token}", "Content-Type": "application/json; charset=UTF-8",
        "X-Upload-Content-Type": "video/mp4", "X-Upload-Content-Length": str(size)})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            session = r.headers["Location"]
    except urllib.error.HTTPError as e:
        raise YouTubeError(f"アップロードを始められませんでした(HTTP {e.code}){_reason(e)}") from None
    u = urllib.parse.urlparse(session)
    conn = http.client.HTTPSConnection(u.netloc, timeout=900)
    try:
        with open(video, "rb") as f:
            conn.request("PUT", u.path + ("?" + u.query if u.query else ""), body=f,
                         headers={"Content-Length": str(size), "Content-Type": "video/mp4"})
            r = conn.getresponse()
            data = r.read()
    finally:
        conn.close()
    if r.status not in (200, 201):
        raise YouTubeError(f"アップロードに失敗しました(HTTP {r.status})")
    return json.loads(data)["id"]


def _reason(e: urllib.error.HTTPError) -> str:
    try:
        errs = json.loads(e.read())["error"]["errors"]
        return " 理由: " + ",".join(x.get("reason", "") for x in errs)
    except Exception:
        return ""
