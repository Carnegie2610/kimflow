"""New versions of the installed Windows app: finds them, downloads them and starts the installer.

A version counts as new once it is published as a release on GitHub. Only the installed app updates itself this way:
people who run the source code get new versions with git.
"""
import hashlib
import logging
import os
import re
import subprocess
import threading
import time

import httpx

from . import db, ff, pipeline
from .db import StepError

SOURCE = os.environ.get("KIMFLOW_UPDATE_URL", "https://api.github.com/repos/Carnegie2610/kimflow/releases/latest")
INSTALLER = "KimFlow-Setup.exe"
FOLDER = db.DATA / "updates"
log = logging.getLogger("kimflow")

_lock, _stop = threading.Lock(), threading.Event()
_release = None  # the newer version, when there is one
_state = {"state": "idle", "done": 0, "error": ""}  # idle, downloading, ready or installing
_checked = False


def number(text):
    """'v1.0.12' -> (1, 0, 12), so that 1.0.12 is newer than 1.0.9."""
    found = re.search(r"\d+(\.\d+)+", text or "")
    return tuple(map(int, found[0].split("."))) if found else ()


def current():
    """The installed version, or '' when this is not the installed app."""
    try:
        return ".".join(map(str, number((db.ROOT / "installed.txt").read_text(encoding="utf-8-sig"))))
    except OSError:
        return ""


def newer(data):
    """What the page needs to know about a GitHub release, or None if it is not an update for this app."""
    file = next((a for a in data.get("assets", []) if a["name"] == INSTALLER), None)
    if not file or number(data["tag_name"]) <= number(current()):
        return None
    kind, _, digest = (file.get("digest") or "").partition(":")
    if kind != "sha256":
        raise ValueError("the release has no SHA-256")
    return {"version": ".".join(map(str, number(data["tag_name"]))), "notes": (data.get("body") or "").strip(),
            "size": file["size"], "sha256": digest, "url": file["browser_download_url"]}


def _file(release):
    return FOLDER / f"KimFlow-{release['version']}.exe"


def _part(release):
    return _file(release).with_suffix(".part")


def _good(path, release):
    if not path.is_file() or path.stat().st_size != release["size"]:
        return False
    return hashlib.sha256(path.read_bytes()).hexdigest() == release["sha256"]


def check():
    """Asks GitHub for the latest release."""
    global _release, _checked
    if not current():
        return status()
    with _lock:
        if _state["state"] in ("downloading", "installing"):
            return status()
        try:
            answer = httpx.get(SOURCE, timeout=10, follow_redirects=True, headers={"Accept": "application/vnd.github+json"})
            if answer.status_code != 404:  # 404 means that nothing is released yet
                answer.raise_for_status()
            _release = None if answer.status_code == 404 else newer(answer.json())
        except (httpx.HTTPError, ValueError, KeyError) as e:
            log.warning("Could not check for a new version: %s", e)
            raise StepError("KimFlow could not check for a new version. Check your internet connection and try again.")
        _checked = True
        keep = {_file(_release), _part(_release)} if _release else set()
        for old in FOLDER.glob("KimFlow-*"):
            if old not in keep:
                try:
                    old.unlink()
                except OSError:
                    pass  # this installer has only just finished, so the next start deletes it
        ready = bool(_release) and _good(_file(_release), _release)
        done = _part(_release).stat().st_size if _release and _part(_release).exists() else 0
        _state.update(state="ready" if ready else "idle", done=done, error="")
    return status()


def status():
    new = _release and {k: _release[k] for k in ("version", "notes", "size")}
    return {"current": current(), "new": new, **_state}


def first_look():
    """For when the page opens. Being offline is no reason to show an error then."""
    try:
        return status() if _checked else check()
    except StepError:
        return status()


def download():
    with _lock:
        if not _release:
            raise StepError("KimFlow is already up to date.")
        if _state["state"] == "idle":
            _stop.clear()
            _state.update(state="downloading", error="")
            threading.Thread(target=_work, args=(_release,), daemon=True).start()
    return status()


def stop():
    """What is already downloaded stays, so that the next try goes on from there."""
    _stop.set()
    return status()


def _work(release):
    try:
        _fetch(release)
        _state.update(state="ready" if _file(release).exists() else "idle")
    except Exception as e:
        log.warning("The update could not be downloaded: %r", e)
        if isinstance(e, StepError):
            text = str(e)
        elif isinstance(e, OSError):
            text = f"The update could not be saved: {e.strerror or e}."
        else:
            text = "The download stopped. Try again, and it goes on from where it stopped."
        _state.update(state="idle", error=text)


def _fetch(release):
    part, size, failures = _part(release), release["size"], 0
    part.parent.mkdir(parents=True, exist_ok=True)
    while (have := part.stat().st_size if part.exists() else 0) < size and not _stop.is_set():
        headers = {"Accept-Encoding": "identity", **({"Range": f"bytes={have}-"} if have else {})}
        try:
            with httpx.stream("GET", release["url"], headers=headers, timeout=30, follow_redirects=True) as answer:
                answer.raise_for_status()
                more = have and answer.status_code == 206
                with open(part, "ab" if more else "wb") as out:
                    _state["done"] = have if more else 0
                    for block in answer.iter_bytes():
                        out.write(block)
                        _state["done"] += len(block)
                        if more or not have:  # not when the server starts over each time
                            failures = 0
                        if _stop.is_set():
                            return
        except httpx.HTTPError:  # slow connections drop now and then
            failures += 1
            if failures > 4:
                raise
            _stop.wait(2 * failures)
    if _stop.is_set():
        return
    if not _good(part, release):
        part.unlink()
        _state["done"] = 0
        raise StepError("The download was damaged, so KimFlow deleted it. Try again.")
    db.replace(part, _file(release))


def install():
    """Closes KimFlow and lets the installer replace it. The installer opens the new version (see kimflow.iss)."""
    with _lock:
        if _state["state"] != "ready":
            raise StepError("Download the update first.")
        if any(pipeline.busy(v) for v in db.all_videos()):
            raise StepError("KimFlow is still working on a video. Install the update when that step is finished.")
        if not _good(_file(_release), _release):
            _state.update(state="idle", done=0)
            raise StepError("The downloaded update is damaged. Download it again.")
        _state.update(state="installing", error="")
        threading.Thread(target=_hand_over, args=(_file(_release),), daemon=True).start()
    return status()


def _hand_over(file):
    time.sleep(1)  # the page gets its answer first
    try:
        subprocess.Popen([str(file), "/SILENT", "/NORESTART", f"/WAITFOR={os.getpid()}", f"/LOG={db.DATA / 'update.log'}"],
                         cwd=FOLDER)
    except OSError as e:
        log.exception("The installer did not start")
        _state.update(state="ready", error=f"Windows did not start the installer: {e.strerror or e}.")
        return
    ff.stop()
    logging.shutdown()
    os._exit(0)
