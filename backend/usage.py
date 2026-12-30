"""Anonymous usage numbers for the maker's private dashboard (site/dashboard). On unless the user turns it off.
Nothing is sent before the page has shown the notice about it.

What is sent: a random number for this installation, the version, the kind of system, and per day how often KimFlow was opened,
which steps finished and where a step failed. Never links, titles, scripts, file names, messages or keys.
"""
import logging
import os
import platform
import re
import threading
import traceback
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

import httpx

from . import db, settings, updates

# Where site/ is online, for example https://kimflow.vercel.app/api/usage. While it is empty, KimFlow does not ask or send.
ADDRESS = os.environ.get("KIMFLOW_USAGE_URL", "")
KEEP_DAYS = 14  # numbers from days without internet are sent later
HERE = Path(__file__).resolve().parent
log = logging.getLogger("kimflow")
_lock, _sending = threading.Lock(), threading.Lock()


def on():
    return bool(ADDRESS) and settings.load()["share_usage"] in ("shown", "yes")


def count(what):
    """Adds one to today's number and sends it in the background. A problem here must never stop the user's work."""
    try:
        if not on():
            return
        now = datetime.now(timezone.utc)
        today, oldest = now.date().isoformat(), (now.date() - timedelta(days=KEEP_DAYS)).isoformat()
        with _lock:
            state = db.kv_get("usage") or {"id": uuid.uuid4().hex, "days": {}, "unsent": []}
            state["days"] = {d: n for d, n in state["days"].items() if d > oldest}
            numbers = state["days"].setdefault(today, {})
            numbers[what] = numbers.get(what, 0) + 1
            state["unsent"] = [d for d in state["days"] if d in state["unsent"] or d == today]
            db.kv_set("usage", state)
        threading.Thread(target=send, daemon=True).start()
    except Exception as e:
        log.warning("Usage was not counted: %r", e)


def failed(step, error):
    """Counts a failure by its place in the code. The message stays here, because it can hold a link or a file name."""
    place = "unknown"
    for frame in traceback.extract_tb(error.__traceback__):
        if HERE in Path(frame.filename).resolve().parents:
            place = f"{Path(frame.filename).stem}.{frame.name}"
    count(f"failed:{step}:" + re.sub(r"[^\w.]", "", f"{place}.{type(error).__name__}", flags=re.ASCII)[:80])


def send():
    """Sends whole days, not changes, so sending the same day twice does no harm."""
    with _sending:
        try:
            with _lock:
                state = db.kv_get("usage")
            if not on() or not state or not state["unsent"]:
                return
            days = {d: state["days"][d] for d in state["unsent"]}
            system = "Windows " + platform.release() if platform.system() == "Windows" else platform.system()
            httpx.post(ADDRESS, timeout=10, json={"id": state["id"], "version": updates.current() or "source",
                                                  "system": system, "days": days}).raise_for_status()
            with _lock:
                state = db.kv_get("usage")
                state["unsent"] = [d for d in state["unsent"] if state["days"].get(d) != days.get(d)]
                db.kv_set("usage", state)
        except Exception as e:  # offline, for example: the next count tries again
            log.info("Usage was not sent: %r", e)
