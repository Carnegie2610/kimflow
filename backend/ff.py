"""Small helpers around FFmpeg. The program comes with the imageio-ffmpeg package."""
import os
import re
import subprocess
import wave
from functools import lru_cache

from .db import StepError


@lru_cache
def exe():
    if os.environ.get("KIMFLOW_FFMPEG"):
        return os.environ["KIMFLOW_FFMPEG"]
    import imageio_ffmpeg

    return imageio_ffmpeg.get_ffmpeg_exe()


def _call(args, cwd=None):
    return subprocess.run(
        [exe(), "-hide_banner", "-nostdin", "-y", *map(str, args)],
        cwd=cwd, capture_output=True, text=True, encoding="utf-8", errors="replace",
    )


def run(args, cwd=None):
    result = _call(["-loglevel", "error", *args], cwd)
    if result.returncode:
        raise StepError("Video tool (FFmpeg) failed: " + result.stderr.strip()[-600:])


def probe(path) -> dict:
    """Length and size of a media file. Length is 0 when it is unknown or a still image."""
    text = _call(["-i", path]).stderr
    out = {"seconds": 0.0, "width": 0, "height": 0, "audio": "Audio:" in text}
    if m := re.search(r"Duration: (\d+):(\d+):([\d.]+)", text):
        out["seconds"] = int(m[1]) * 3600 + int(m[2]) * 60 + float(m[3])
    if m := re.search(r"Video:.*?(\d{2,5})x(\d{2,5})", text):
        out["width"], out["height"] = int(m[1]), int(m[2])
    return out


def to_wav(src, dst):
    run(["-i", src, "-vn", "-ac", 1, "-ar", 48000, "-c:a", "pcm_s16le", dst])


def wav_seconds(path) -> float:
    with wave.open(str(path)) as w:
        return w.getnframes() / w.getframerate()
