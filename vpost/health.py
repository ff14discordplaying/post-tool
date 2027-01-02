"""自動運転の健康診断。止まりそうなものを見つけて、人が読める問題の一覧を返す。

見るもの:
- 各チャンネルの YouTube の許可(鍵)が、まだ生きているか
- Claude の許可(鍵)が、まだ生きているか
- 近い公開枠(6時間以内)が、もう作ってあるか
- 作る仕事が、続けて失敗していないか(呼び出し側が件数を渡す)
問題の文に、鍵や秘密は入れない(公開の場所に出るため)。チャンネル名と、直し方だけ。
"""
import json
from datetime import timedelta

from . import daily, planner, script as sc, slots, youtube

CHANNELS = ["meigen", "hakken", "zatsugaku", "sekai", "suuji"]
LOOKAHEAD_H = 6


def check_tokens(channels=CHANNELS, access=youtube._access_token) -> list:
    out = []
    for c in channels:
        try:
            access(c)
        except youtube.YouTubeError as e:
            msg = str(e)
            hint = "サインインのし直しが必要です(yt-auth " + c + ")" if ("サインイン" in msg or "invalid_grant" in msg or "認証" in msg) else "鍵の確認が必要です"
            out.append(f"{c}: YouTube の許可が使えません。{hint}")
        except Exception:
            out.append(f"{c}: YouTube の許可を確認できませんでした(ネットワークの不調かもしれません)")
    return out


def check_claude(call=sc.call_claude) -> list:
    try:
        call('JSONだけで返す: {"ok": true}', "sonnet")
        return []
    except Exception as e:
        return ["Claude の許可が使えません。鍵の作り直しが必要です(claude setup-token と gh secret set CLAUDE_CODE_OAUTH_TOKEN)"]


def check_slots(channels=CHANNELS, now=None, load=daily.load_channel) -> list:
    out = []
    now = now or slots.jst_now()
    for c in channels:
        ch = load(c)
        late = planner.open_slots(ch, now=now, horizon_h=LOOKAHEAD_H, lead_min=0)
        if late:
            names = "、".join(f"{k}" for _, k, _ in late)
            out.append(f"{c}: {LOOKAHEAD_H}時間以内の枠が、まだ作れていません({names})")
    return out


def check_failures(failed_recent: int, limit: int = 4) -> list:
    return [f"作る仕事が、直近6時間で {failed_recent} 回失敗しています"] if failed_recent >= limit else []


def run(failed_recent: int = 0, with_claude: bool = True) -> list:
    problems = []
    problems += check_tokens()
    if with_claude:
        problems += check_claude()
    problems += check_slots()
    problems += check_failures(failed_recent)
    return problems


def render(problems: list) -> str:
    if not problems:
        return "問題は見つかりませんでした。"
    return "\n".join(f"- {p}" for p in problems)
