"""声を作る。第一候補は Microsoft のニューラル音声(edge-tts, キー不要・無料)。
失敗したときだけ、PC 標準の音声(Haruka)に切り替える。
送るのは公開する台本の読み仮名テキストだけ。秘密情報は送らない。"""
import asyncio
import subprocess
import shutil
import wave
from pathlib import Path

from . import config

VOICE = "ja-JP-NanamiNeural"
RATE = "+6%"   # 少し速めのほうが、ショート動画では自然に聞こえる
PITCH = "+0Hz"

# ノイズ対策: 低域のこもりを切り、ノイズを減らし、音量をそろえる(先に 44.1kHz にそろえる。ローパスは使わない: 24kHz の音声に 12kHz のローパスをかけると「キーン」という音が出た)
FILTER = "aresample=44100,silenceremove=start_periods=1:start_threshold=-45dB:stop_periods=-1:stop_duration=0.4:stop_threshold=-45dB,highpass=f=70,afftdn=nr=12:nf=-50,loudnorm=I=-16:TP=-1.5:LRA=9,apad=pad_dur=0.25"

PS = r"""
param($In, $Out, $Rate)
Add-Type -AssemblyName System.Speech
$s = New-Object System.Speech.Synthesis.SpeechSynthesizer
$v = $s.GetInstalledVoices() | Where-Object { $_.VoiceInfo.Culture.Name -eq 'ja-JP' } | Select-Object -First 1
if ($v) { $s.SelectVoice($v.VoiceInfo.Name) }
$s.Rate = [int]$Rate
$s.SetOutputToWaveFile($Out)
$s.Speak([IO.File]::ReadAllText($In, [Text.Encoding]::UTF8))
$s.Dispose()
"""


def wav_seconds(path: Path) -> float:
    with wave.open(str(path), "rb") as w:
        return w.getnframes() / float(w.getframerate())


def _ffmpeg() -> str:
    p = shutil.which("ffmpeg")
    if not p:
        raise RuntimeError("ffmpeg が見つかりません")
    return p


def _edge(text: str, out: Path) -> None:
    import edge_tts
    mp3 = out.with_suffix(".mp3")

    async def run():
        await edge_tts.Communicate(text, VOICE, rate=RATE, pitch=PITCH).save(str(mp3))

    asyncio.run(asyncio.wait_for(run(), timeout=90))
    if not mp3.exists() or mp3.stat().st_size < 1000:
        raise RuntimeError("edge-tts が音声を返しませんでした")
    r = subprocess.run([_ffmpeg(), "-y", "-loglevel", "error", "-i", str(mp3), "-af", FILTER,
                        "-ar", "44100", "-ac", "1", "-c:a", "pcm_s16le", str(out)],
                       capture_output=True, text=True, timeout=120)
    mp3.unlink(missing_ok=True)
    if r.returncode != 0 or not out.exists():
        raise RuntimeError("音声の整え直しに失敗しました: " + r.stderr[:200])


def _sapi(text: str, out: Path, rate: int) -> None:
    txt = out.with_suffix(".txt")
    txt.write_text(text, encoding="utf-8")
    ps1 = out.with_suffix(".ps1")
    ps1.write_text(PS, encoding="utf-8-sig")
    r = subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(ps1),
                        "-In", str(txt), "-Out", str(out), "-Rate", str(rate)],
                       capture_output=True, text=True, timeout=120)
    txt.unlink(missing_ok=True)
    ps1.unlink(missing_ok=True)
    if r.returncode != 0 or not out.exists():
        raise RuntimeError("読み上げに失敗しました: " + (r.stderr or r.stdout)[:300])


def speak(text: str, out: Path, rate: int = 1) -> float:
    """文を読み上げて wav を作り、長さ(秒)を返す。"""
    out.parent.mkdir(parents=True, exist_ok=True)
    try:
        _edge(text, out)
    except Exception as e:  # ネットワーク不調など: 標準音声に切り替える
        print("  (ニューラル音声に失敗、標準音声へ切替:", str(e)[:80], ")")
        _sapi(text, out, rate)
    return wav_seconds(out)


def make_scene_audio(scenes: list, audio_dir: Path) -> list:
    """各場面の wav を作り、{file, seconds} を返す。"""
    res = []
    for i, s in enumerate(scenes, 1):
        f = audio_dir / f"s{i:02d}.wav"
        res.append({"file": f.name, "seconds": speak(s.get("yomi") or s["text"], f)})
    return res
