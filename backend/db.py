"""Storage: one SQLite file plus one ordinary folder per video."""
import json
import os
import shutil
import sqlite3
import threading
import time
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = Path(os.environ.get("KIMFLOW_DATA", ROOT / "data"))
MEDIA = Path(os.environ.get("KIMFLOW_MEDIA", ROOT))  # holds the default library and music folders
STEPS = ["transcript", "script", "voice", "assemble", "export", "publish"]

_lock = threading.RLock()
_con = None


class StepError(Exception):
    """A problem the user can read and act on."""


def con():
    global _con
    if _con is None:
        (DATA / "videos").mkdir(parents=True, exist_ok=True)
        path = DATA / "kimflow.db"
        _con = sqlite3.connect(path, check_same_thread=False)
        os.chmod(path, 0o600)  # it holds API keys
        _con.executescript(
            "CREATE TABLE IF NOT EXISTS videos(id TEXT PRIMARY KEY, created REAL, data TEXT);"
            "CREATE TABLE IF NOT EXISTS kv(key TEXT PRIMARY KEY, value TEXT);"
        )
    return _con


def kv_get(key, default=None):
    with _lock:
        row = con().execute("SELECT value FROM kv WHERE key=?", (key,)).fetchone()
    return json.loads(row[0]) if row else default


def kv_set(key, value):
    with _lock, con() as c:
        c.execute("INSERT OR REPLACE INTO kv VALUES(?,?)", (key, json.dumps(value)))


def folder(video_id) -> Path:
    path = DATA / "videos" / video_id
    path.mkdir(parents=True, exist_ok=True)
    return path


def replace(src: Path, dst: Path):
    """Like src.replace(dst), but it also works on Windows while the browser is still playing dst."""
    try:
        src.replace(dst)
    except PermissionError:
        shutil.copyfile(src, dst)
        src.unlink(missing_ok=True)


def create(data) -> dict:
    video = {
        "id": uuid.uuid4().hex[:10],
        "created": time.time(),
        "steps": {s: {"status": "todo", "message": "", "progress": 0} for s in STEPS},
        **data,
    }
    with _lock, con() as c:
        c.execute("INSERT INTO videos VALUES(?,?,?)", (video["id"], video["created"], json.dumps(video)))
    folder(video["id"])
    return video


def get(video_id) -> dict:
    with _lock:
        row = con().execute("SELECT data FROM videos WHERE id=?", (video_id,)).fetchone()
    if not row:
        raise KeyError(video_id)
    return json.loads(row[0])


def all_videos():
    with _lock:
        rows = con().execute("SELECT data FROM videos ORDER BY created DESC").fetchall()
    return [json.loads(r[0]) for r in rows]


def update(video_id, change) -> dict:
    """Apply change (a dict to merge, or a function that edits the video) in one go."""
    with _lock:
        video = get(video_id)
        if callable(change):
            change(video)
        else:
            video.update(change)
        with con() as c:
            c.execute("UPDATE videos SET data=? WHERE id=?", (json.dumps(video), video_id))
        return video


def delete(video_id):
    get(video_id)
    with _lock, con() as c:
        c.execute("DELETE FROM videos WHERE id=?", (video_id,))
    path = folder(video_id)
    shutil.rmtree(path, ignore_errors=True)
    for left in path.rglob("*"):  # Windows cannot delete a file that is still playing, so free its space instead
        if left.is_file():
            try:
                open(left, "wb").close()
            except OSError:
                pass
