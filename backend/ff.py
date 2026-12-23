"""Small helpers around FFmpeg. The program comes with the imageio-ffmpeg package."""
import os
import re
import subprocess
import sys
import threading
import wave
from functools import lru_cache

from .db import StepError

HIDDEN = {"creationflags": subprocess.CREATE_NO_WINDOW} if sys.platform == "win32" else {}  # no black windows
_running, _lock, _closing = set(), threading.Lock(), False


@lru_cache
def exe():
    if os.environ.get("KIMFLOW_FFMPEG"):
        return os.environ["KIMFLOW_FFMPEG"]
    import imageio_ffmpeg

    return imageio_ffmpeg.get_ffmpeg_exe()


def _call(args, cwd=None):
    command = [exe(), "-hide_banner", "-nostdin", "-y", *map(str, args)]
    with _lock:
        if not _closing:
            process = subprocess.Popen(command, cwd=cwd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                       stderr=subprocess.PIPE, text=True, encoding="utf-8", errors="replace", **HIDDEN)
            _running.add(process)
    if not _closing:
        out, err = process.communicate()
        _running.discard(process)
    if _closing:  # KimFlow is about to end. Stay quiet, so the step is not saved as a failure of the video tool.
        threading.Event().wait()
    return subprocess.CompletedProcess(command, process.returncode, out, err)


def stop():
    """Ends every FFmpeg when KimFlow closes. They would carry on without it."""
    global _closing
    with _lock:
        _closing = True
        for process in list(_running):
            process.kill()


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
