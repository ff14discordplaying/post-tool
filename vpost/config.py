"""設定と場所。秘密(キー)はここに書かない。"""
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"            # 作業フォルダ(Gitに入れない)
REMOTION = ROOT / "remotion"
OUTBOX = DATA / "outbox"        # 人が確認して投稿するための置き場
HARNESS_API = ROOT.parent / "harness" / "api"
import os
CLOUD = os.environ.get("VPOST_CLOUD") == "1"   # GitHub Actions などのクラウドで動かすとき
# AIの作業場所は空のフォルダ
AI_CWD = (DATA / "_ai_cwd") if CLOUD else (HARNESS_API / "_ai_cwd")
# 「いつ誰を使ったか」の記録。クラウドでは Git に入れて次回に引き継ぐ(秘密は入れない)
STATE_DIR = (ROOT / "state" / "_channels") if CLOUD else (DATA / "_channels")

FPS = 30
WIDTH, HEIGHT = 1080, 1920       # 縦動画
MIN_SCENES, MAX_SCENES = 3, 12
MAX_SCENE_CHARS = 60
MAX_POST_WEIGHT = 280            # Xの文字数(日本語は1字=2)
RETENTION_DAYS = 30              # data\ の保存期間(DATA_RULES.md)
CLASSIFICATION = "社内"
