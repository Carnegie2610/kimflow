"""Step 5: timeline plus voice in, finished MP4 files out.

Each clip is rendered as its own short piece, including the transition into the next clip. The pieces are then
joined without re-encoding, so memory use stays low however long the video is.
"""
import json
import os
import random
import shutil
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from .. import db, ff, settings
from ..db import StepError
from . import assemble

FPS = 30
RATIOS = {"16:9": (16, 9), "9:16": (9, 16), "1:1": (1, 1)}
SLUG = {"16:9": "wide", "9:16": "short", "1:1": "square", "custom": "custom"}


LONGEST = 3840  # pixels, for a custom shape


def size(name, quality, custom):
    if name == "custom":
        a, b = settings.ratio(custom)
        scale = min(quality / min(a, b), LONGEST / max(a, b))
        return round(a * scale / 2) * 2, round(b * scale / 2) * 2
    a, b = RATIOS[name]
    return quality * a // min(a, b) // 2 * 2, quality * b // min(a, b) // 2 * 2


def options(video, s):
    """The choices an export was made with, so the page can tell when they have changed since."""
    pick = lambda key: video[key] if video.get(key) is not None else s[key]
    formats = [n for n in (video.get("formats") or s["formats"]) if n in SLUG]
    return {"formats": formats, "quality": int(pick("quality")), "music_on": bool(pick("music_on")),
            "subtitles_wide": pick("subtitles_wide"), "subtitles_tall": pick("subtitles_tall"),
            "custom_ratio": pick("custom_ratio") if "custom" in formats else None}


# ---------- subtitles ----------

def cues(words, longest):
    """Group words into short subtitle lines. A line ends at the end of a sentence or when it is full."""
    out = []
    for text, start, end in words:
        line = out[-1] if out else None
        if (line is None or line["text"][-1] in ".!?…" or start - line["end"] > 0.8
                or len(line["text"]) + len(text) + 1 > longest):
            out.append({"text": text, "start": start, "end": end})
        else:
            line["text"] += " " + text
            line["end"] = end
    for a, b in zip(out, out[1:]):  # keep a line up through short pauses
        if b["start"] - a["end"] < 0.6:
            a["end"] = b["start"]
    return out


def stamp(t, sep):
    ms = max(0, round(t * 1000))
    h, m, s, ms = ms // 3600000, ms // 60000 % 60, ms // 1000 % 60, ms % 1000
    return f"{h:02}:{m:02}:{s:02},{ms:03}" if sep == "," else f"{h}:{m:02}:{s:02}.{ms // 10:02}"


def srt(lines):
    return "\n".join(f"{n}\n{stamp(c['start'], ',')} --> {stamp(c['end'], ',')}\n{c['text']}\n"
                     for n, c in enumerate(lines, 1))


def ass(lines, w, h):
    tall = h > w
    font = round(w * 0.075 if tall else h * 0.055)
    margin = round(h * (0.24 if tall else 0.07))
    head = (
        f"[Script Info]\nScriptType: v4.00+\nPlayResX: {w}\nPlayResY: {h}\nWrapStyle: 0\nScaledBorderAndShadow: yes\n\n"
        "[V4+ Styles]\nFormat: Name, Fontname, Fontsize, PrimaryColour, OutlineColour, BackColour, Bold, BorderStyle, "
        "Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding\n"
        f"Style: Main,Arial,{font},&H00FFFFFF,&H00101010,&H80000000,-1,1,{max(2, font // 14)},0,2,"
        f"{w // 14},{w // 14},{margin},1\n\n[Events]\nFormat: Layer, Start, End, Style, Text\n")
    safe = lambda t: t.replace("\\", "/").replace("{", "(").replace("}", ")").replace("\n", " ")
    return head + "".join(f"Dialogue: 0,{stamp(c['start'], '.')},{stamp(c['end'], '.')},Main,{safe(c['text'])}\n"
                          for c in lines)


def short_end(words, limit):
    """The end of the last full sentence before the limit, so a Short never stops mid-sentence."""
    ends = [end for text, _, end in words if end <= limit and text[-1] in ".!?…"]
    return ends[-1] if ends and ends[-1] > limit * 0.4 else limit


# ---------- picture ----------

def pieces(items, total, overlap):
    """Frame-exact plan. Piece i runs from the end of its own fade-in to the end of the fade into clip i+1."""
    fade, end = round(overlap * FPS), round(total * FPS)
    plan, at = [], 0
    for i, item in enumerate(items):
        skip = fade if i else 0
        frames = max(round(item["seconds"] * FPS), 2 * fade + 1) - skip
        nxt = items[i + 1] if i + 1 < len(items) else None
        if at + frames >= end or nxt is None:
            plan.append({"item": item, "next": None, "skip": skip, "frames": max(1, end - at), "at": at})
            break
        plan.append({"item": item, "next": nxt, "skip": skip, "frames": frames, "at": at})
        at += frames
    return plan


def source(item, skip, frames, w, h, fit, label, index):
    """FFmpeg input and filters for one clip or image, giving exactly `frames` frames."""
    path = str(assemble.inside(item["path"]))
    cover = f"scale={w}:{h}:force_original_aspect_ratio=increase:flags=bicubic,crop={w}:{h}"
    if item["kind"] == "image":
        whole = max(round(item["seconds"] * FPS), skip + frames)
        step = f"0.14*(on+{skip})/{whole}"
        zoom = f"1+{step}" if item.get("zoom") != "out" else f"1.14-{step}"
        args = ["-i", path]
        # Zoom on a double-size picture: this hides the small jumps zoompan makes.
        move = (f"zoompan=z='{zoom}':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d={frames}:s={w}x{h}:fps={FPS}")
        cover2 = f"scale={2 * w}:{2 * h}:force_original_aspect_ratio=increase:flags=bicubic,crop={2 * w}:{2 * h}"
        if fit == "blur":
            chain = (f"[{index}:v]format=yuv420p,split[{label}1][{label}2];[{label}1]{cover},boxblur=20:2,scale={2 * w}:{2 * h}[{label}3];"
                     f"[{label}2]scale={2 * w}:{2 * h}:force_original_aspect_ratio=decrease[{label}4];"
                     f"[{label}3][{label}4]overlay=(W-w)/2:(H-h)/2,{move}")
        else:
            chain = f"[{index}:v]{cover2},{move}"
    else:
        args = ["-ss", f"{item['start'] + skip / FPS:.3f}", "-t", f"{frames / FPS + 0.5:.3f}", "-i", path]
        if fit == "blur":
            chain = (f"[{index}:v]fps={FPS},split[{label}1][{label}2];[{label}1]{cover},boxblur=20:2[{label}3];"
                     f"[{label}2]scale={w}:{h}:force_original_aspect_ratio=decrease[{label}4];"
                     f"[{label}3][{label}4]overlay=(W-w)/2:(H-h)/2")
        else:
            chain = f"[{index}:v]fps={FPS},{cover}"
    # If a clip runs out early, hold its last frame.
    chain += (f",setsar=1,format=yuv420p,tpad=stop_mode=clone:stop_duration={frames / FPS + 1:.2f},"
              f"trim=end_frame={frames},setpts=N/{FPS}/TB,settb=1/{FPS},fps={FPS}[{label}]")
    return args, chain


def render_piece(n, p, work, w, h, fit, fade, subtitles, quick):
    args, graph = source(p["item"], p["skip"], p["frames"], w, h, fit, "a", 0)
    out = "[a]"
    if p["next"] and fade:
        more, graph2 = source(p["next"], 0, fade, w, h, fit, "b", 1)
        args += more
        graph += (f";{graph2};[a][b]xfade=transition={p['item']['transition']}:duration={fade / FPS:.5f}:"
                  f"offset={(p['frames'] - fade) / FPS:.5f}[x]")
        out = "[x]"
    if subtitles:
        at = p["at"] / FPS
        graph += f";{out}setpts=PTS+{at:.5f}/TB,ass=subs.ass,setpts=PTS-{at:.5f}/TB[s]"
        out = "[s]"
    ff.run([*args, "-filter_complex", graph, "-map", out, "-an", "-frames:v", p["frames"], "-r", FPS,
            "-c:v", "libx264", "-preset", "ultrafast" if quick else "veryfast", "-crf", 30 if quick else 21,
            "-pix_fmt", "yuv420p", "-video_track_timescale", 15360, f"p{n:04}.mp4"], cwd=work)


def pick_music(video, s):
    if not video.get("music_on", s["music_on"]):
        return None
    folder = Path(s["music_folder"]).expanduser()
    tracks = sorted(p for p in folder.rglob("*") if p.suffix.lower() in assemble.AUDIO) if folder.is_dir() else []
    # The same video always gets the same track, so both formats and the preview match.
    return random.Random(video["id"] + str(video.get("music_seed", 0))).choice(tracks) if tracks else None


def render(video, name, progress, quick=False):
    s, folder = settings.load(), db.folder(video["id"])
    if not video.get("timeline"):
        raise StepError("Assemble the clips first.")
    w, h = size(name, 360 if quick else int(video.get("quality") or s["quality"]),
                video.get("custom_ratio") or s["custom_ratio"])
    words = json.loads((folder / "3_words.json").read_text(encoding="utf-8"))
    tall, total = h > w, assemble.needed(video)
    limit = float(s["short_max_seconds"] or 0)
    if name == "9:16" and limit and total > limit:
        total = short_end(words, limit - assemble.TAIL) + assemble.TAIL
        words = [x for x in words if x[2] <= total]
    mode = video.get("subtitles_tall" if tall else "subtitles_wide") or s["subtitles_tall" if tall else "subtitles_wide"]
    slug = "preview" if quick else SLUG[name]
    work = folder / f"work_{slug}"
    shutil.rmtree(work, ignore_errors=True)
    work.mkdir(exist_ok=True)
    try:
        lines = cues(words, 22 if tall else 42)
        if mode in ("burn", "both"):
            (work / "subs.ass").write_text(ass(lines, w, h), encoding="utf-8")
        plan = pieces(video["timeline"], total, float(s["transition_seconds"]))
        fade = round(float(s["transition_seconds"]) * FPS)
        done, workers = 0, max(1, min(3, (os.cpu_count() or 2) // 3 + 1))
        with ThreadPoolExecutor(workers) as pool:
            jobs = [pool.submit(render_piece, n, p, work, w, h, s["fit"], fade, mode in ("burn", "both"), quick)
                    for n, p in enumerate(plan)]
            try:
                for job in as_completed(jobs):
                    job.result()
                    done += 1
                    progress(int(88 * done / len(plan)), f"Rendering {name}: clip {done} of {len(plan)}")
            except Exception:
                pool.shutdown(cancel_futures=True)
                raise
        progress(90, f"Joining {name} and mixing the sound")
        (work / "list.txt").write_text("".join(f"file 'p{n:04}.mp4'\n" for n in range(len(plan))))
        music = pick_music(video, s)
        args = ["-f", "concat", "-safe", 0, "-i", "list.txt", "-i", str((folder / "3_voice.wav").resolve())]
        graph = f"[1:a]apad,atrim=0:{total:.3f},loudnorm=I=-15:TP=-1.5:LRA=11,aresample=48000[v]"
        if music:
            args += ["-stream_loop", -1, "-i", str(music.resolve())]
            volume = max(0, min(100, float(s["music_volume"]))) / 100
            graph += (f";[2:a]aresample=48000,atrim=0:{total:.3f},volume={volume:.3f},"
                      f"afade=t=out:st={max(0, total - 2):.3f}:d=2[m];"
                      "[v][m]amix=inputs=2:duration=first:normalize=0,alimiter=limit=0.95[out]")
        else:
            graph += ";[v]anull[out]"
        ff.run([*args, "-filter_complex", graph, "-map", "0:v", "-map", "[out]", "-c:v", "copy", "-c:a", "aac",
                "-b:a", "192k", "-ac", 2, "-t", f"{total:.3f}", "-movflags", "+faststart", "done.mp4"], cwd=work)
        final = folder / f"5_{slug}.mp4"
        db.replace(work / "done.mp4", final)
        subtitle_file = None
        if not quick:
            subtitle_file = f"5_{slug}.srt"
            (folder / subtitle_file).write_text(srt(lines), encoding="utf-8")
        return {"file": final.name, "srt": subtitle_file if mode in ("file", "both") else None, "width": w, "height": h,
                "seconds": round(total, 1), "mb": round(final.stat().st_size / 1e6, 1), "music": music.name if music else None}
    finally:
        shutil.rmtree(work, ignore_errors=True)


def run(video, progress):
    from . import publish, thumbnail

    made_with = options(video, settings.load())
    names = made_with["formats"]
    if not names:
        raise StepError("Tick at least one format.")
    results = {}
    for i, name in enumerate(names):
        results[name] = render(video, name, lambda p, m: progress(int((i + p / 100) / len(names) * 92), m))
        results[name]["version"] = int(os.path.getmtime(db.folder(video["id"]) / results[name]["file"]))
    progress(94, "Writing the title, description and tags")
    if "custom" in results:
        results["custom"]["ratio"] = made_with["custom_ratio"]
    video = {**video, "exports": results}
    out = {"exports": results, "export_options": made_with, "thumbs": {}, **publish.write_details(video)}
    if video["title"] == "New video":
        out["title"] = out["meta"]["title"]
    for name in names:
        try:
            thumbnail.make(video, name, out["meta"]["thumbnail_text"])
        except Exception:
            pass  # a thumbnail can always be made by hand on the next screen
    return out
