"""Step 4: voice length plus chosen folders in, a list of clips (the timeline) out."""
import random
import uuid
from pathlib import Path

from .. import db, ff, settings
from ..db import StepError

VIDEO = {".mp4", ".mov", ".mkv", ".webm", ".avi", ".m4v"}
IMAGE = {".jpg", ".jpeg", ".png", ".webp", ".bmp"}
AUDIO = {".mp3", ".wav", ".m4a", ".aac", ".ogg", ".flac"}
TRANSITIONS = {
    "fade": "Fade", "fadeblack": "Fade through black", "dissolve": "Dissolve", "slideleft": "Slide left",
    "slideright": "Slide right", "slideup": "Slide up", "slidedown": "Slide down", "wipeleft": "Wipe left",
    "wiperight": "Wipe right", "smoothleft": "Smooth wipe", "zoomin": "Zoom", "hblur": "Blur",
    "circleopen": "Circle", "radial": "Clock", "pixelize": "Pixels",
}
TAIL = 0.6  # seconds of picture after the last word


def root() -> Path:
    path = Path(settings.load()["library_folder"]).expanduser().resolve()
    if not path.is_dir():
        raise StepError(f"The media folder {path} does not exist. Change it in Settings.")
    return path


def inside(name) -> Path:
    """A path in the media folder. Anything outside it is refused."""
    base = root()
    path = (base / name).resolve()
    if path != base and base not in path.parents:
        raise StepError("That file is not in your media folder.")
    return path


def media_in(folder: Path):
    try:
        return sorted(p for p in folder.iterdir() if p.is_file() and p.suffix.lower() in VIDEO | IMAGE)
    except PermissionError:
        return []


def folders():
    base, out = root(), []
    for path in [base, *sorted(p for p in base.rglob("*") if p.is_dir() and not p.name.startswith("."))]:
        files = media_in(path)
        if files:
            out.append({"name": path.relative_to(base).as_posix(),
                        "clips": sum(f.suffix.lower() in VIDEO for f in files),
                        "images": sum(f.suffix.lower() in IMAGE for f in files)})
    return out


def describe(path: Path) -> dict:
    kind = "image" if path.suffix.lower() in IMAGE else "clip"
    seconds = 0.0
    if kind == "clip":
        key = f"len:{path}:{path.stat().st_mtime_ns}"
        seconds = db.kv_get(key)
        if seconds is None:
            seconds = ff.probe(path)["seconds"]
            db.kv_set(key, seconds)
    return {"path": path.relative_to(root()).as_posix(), "kind": kind, "clip_seconds": round(seconds, 2)}


def pool(names):
    files = [describe(p) for name in names for p in media_in(inside(name))]
    return [f for f in files if f["kind"] == "image" or f["clip_seconds"] >= 2]


def covered(items, overlap):
    return sum(i["seconds"] for i in items) - overlap * max(0, len(items) - 1)


def make_item(media, s, rng=random):
    low, high = float(s["clip_min"]), float(s["clip_max"])
    low = max(low, 2 * float(s["transition_seconds"]) + 0.5)
    seconds = rng.uniform(low, max(low, high))
    item = {**media, "id": uuid.uuid4().hex[:8], "seconds": round(seconds, 2), "start": 0.0,
            "transition": rng.choice(s["transitions"] or ["fade"]), "zoom": rng.choice(["in", "out"])}
    if media["kind"] == "clip":
        item["seconds"] = round(min(seconds, media["clip_seconds"]), 2)
        item["start"] = round(rng.uniform(0, max(0, media["clip_seconds"] - item["seconds"])), 2)
    return item


def fill(items, media, total, s, rng=random):
    """Add random clips until the voice is covered. Every file is used once before any repeats."""
    items, bag, overlap = list(items), [], float(s["transition_seconds"])
    while covered(items, overlap) < total:
        if not bag:
            bag = rng.sample(media, len(media))
            if items and len(bag) > 1 and bag[-1]["path"] == items[-1]["path"]:
                bag.insert(0, bag.pop())
        items.append(make_item(bag.pop(), s, rng))
    return items


def trim(items, total, overlap):
    """Drop clips that would start after the video has ended."""
    out = []
    for item in items:
        if out and covered(out, overlap) >= total:
            break
        out.append(item)
    return out


def needed(video):
    if not video.get("voice_seconds"):
        raise StepError("Make the voiceover first.")
    return video["voice_seconds"] + TAIL


def media_for(video):
    names = video.get("folders") or [f["name"] for f in folders()]
    media = pool(names)
    if not media:
        raise StepError(f"No clips or images were found. Put some in {root()} (one folder per topic), then choose folders.")
    return media


def run(video, progress):
    progress(20, "Looking through your clips and images")
    s = settings.load()
    media, total = media_for(video), needed(video)
    progress(80, "Picking clips at random")
    return {"timeline": trim(fill([], media, total, s), total, float(s["transition_seconds"])), "preview_version": 0}


def edit(video, items):
    """Save the user's changes. Every value is checked, and gaps at the end are filled with random clips."""
    s, clean = settings.load(), []
    overlap = float(s["transition_seconds"])
    for i in items:
        path = inside(str(i["path"]))
        if not path.is_file():
            continue
        media = describe(path)
        seconds = max(2 * overlap + 0.5, min(60.0, float(i["seconds"])))
        start = 0.0
        if media["kind"] == "clip":
            seconds = min(seconds, media["clip_seconds"])
            start = max(0.0, min(float(i.get("start", 0)), media["clip_seconds"] - seconds))
        clean.append({**media, "id": str(i.get("id") or uuid.uuid4().hex[:8])[:16], "seconds": round(seconds, 2),
                      "start": round(start, 2), "zoom": "out" if i.get("zoom") == "out" else "in",
                      "transition": i["transition"] if i.get("transition") in TRANSITIONS else "fade"})
    total = needed(video)
    return trim(fill(clean, media_for(video), total, s), total, overlap)
