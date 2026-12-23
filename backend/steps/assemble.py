"""Step 4: voice length plus chosen folders in, a list of clips (the timeline) out."""
import json
import random
import uuid
from collections import Counter
from pathlib import Path

from .. import db, ff, llm, settings
from ..db import StepError
from . import match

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


def shortest(s):
    return max(float(s["clip_min"]), 2 * float(s["transition_seconds"]) + 0.5)


def make_item(media, s, rng=random, seconds=None):
    if seconds is None:
        seconds = rng.uniform(shortest(s), max(shortest(s), float(s["clip_max"])))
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


def fill_matched(items, media, pieces, total, s, rng=random):
    """Like fill, but every clip shows what is being said and changes when the next part of the script starts."""
    items, overlap, known = list(items), float(s["transition_seconds"]), {m["path"]: m for m in media}
    used, least = Counter(i["path"] for i in items), 2 * overlap + 0.5
    while covered(items, overlap) < total:
        at = sum(i["seconds"] - overlap for i in items)
        part = match.part_at(pieces, at + least - overlap)
        need = total - at + 0.1 if part is pieces[-1] else part["end"] - at + overlap
        last = items[-1]["path"] if items else None
        fits = [p for p in part["picks"] if p in known and p != last and used[p] < 2]
        if fits:
            path = min(fits, key=lambda p: used[p])  # the best one that was used least
        else:
            others = [p for p in known if p != last] or list(known)
            fewest = min(used[p] for p in others)
            path = rng.choice([p for p in others if used[p] == fewest])
        item = make_item(known[path], s, rng, max(least, need))
        if path not in part["picks"]:
            item["weak_at"] = round(at, 2)  # nothing fitted here, which the page tells the user
        used[path] += 1
        items.append(item)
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
    s = settings.load()
    progress(2, "Looking through your clips and images")
    media, total, overlap = media_for(video), needed(video), float(s["transition_seconds"])
    pieces, note = [], None
    if (video.get("clip_picking") or s["clip_picking"]) == "match":
        words = json.loads((db.folder(video["id"]) / "3_words.json").read_text(encoding="utf-8"))
        # Each clip also runs through the transition into the next one, so the parts are that much shorter.
        low = shortest(s) - overlap
        pieces = match.parts(words, total, low, max(low, float(s["clip_max"]) - overlap))
    if pieces:
        if llm.available():
            notes, problem = match.look(media, inside, progress)
            progress(70, "Choosing clips that fit the words")
            problem = match.rank(pieces, media, notes) or problem
            if problem:
                note = f"The AI could not finish matching, so some clips were chosen by file name only. {problem}"
        else:
            match.rank(pieces, media, match.notes_for(media, inside))
            note = ("No AI key is saved, so clips were matched by file and folder names only. "
                    "Add a Gemini or OpenAI key in Settings and KimFlow can look at what is in them.")
        timeline = fill_matched([], media, pieces, total, s)
    else:
        progress(80, "Picking clips at random")
        timeline = fill([], media, total, s)
    return {"timeline": trim(timeline, total, overlap), "match": pieces, "match_note": note, "preview_version": 0}


def suggest(video, at, search="", limit=24):
    """Files for the moment `at` in the video, best first, for the swap window."""
    media = media_for(video)
    notes = match.notes_for(media, inside)
    known, part = {m["path"]: m for m in media}, match.part_at(video.get("match") or [], at)
    picks = [p for p in part["picks"] if p in known] if part else []
    order = picks + (match.by_words(part["text"], media, notes) if part else []) + list(known)
    wanted = search.lower().split()
    order = [p for p in dict.fromkeys(order) if all(w in match.about(known[p], notes).lower() for w in wanted)]
    return {"total": len(order),
            "files": [{**known[p], "about": notes.get(p, ""), "fits": p in picks} for p in order[:limit]]}


def pick(video, path=None, seconds=None):
    """One timeline item: the chosen file, or a random one."""
    media = media_for(video)
    if path is None:
        return make_item(random.choice(media), settings.load(), seconds=seconds)
    chosen = next((m for m in media if m["path"] == path), None)
    if not chosen:
        raise StepError("That file is not in the chosen folders any more.")
    return make_item(chosen, settings.load(), seconds=seconds)


def edit(video, items):
    """Save the user's changes. Every value is checked, and gaps at the end are filled with new clips."""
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
        if isinstance(i.get("weak_at"), (int, float)):
            clean[-1]["weak_at"] = i["weak_at"]
    total, media, pieces = needed(video), media_for(video), video.get("match")
    items = fill_matched(clean, media, pieces, total, s) if pieces else fill(clean, media, total, s)
    return trim(items, total, overlap)
