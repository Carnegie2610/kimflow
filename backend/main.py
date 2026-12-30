"""The local web server. It only listens on this computer."""
import logging
import mimetypes
import re
import time
import uuid
from contextlib import asynccontextmanager
from pathlib import Path
from urllib.parse import quote, urlparse

from fastapi import Body, FastAPI, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from . import db, desktop, ff, pipeline, settings, updates, usage
from .db import StepError
from .steps import assemble, export, publish, script, thumbnail, transcript, voice

# Some Windows PCs have a wrong type for .js in the registry, and then the browser shows an empty page.
mimetypes.add_type("text/javascript", ".js")
mimetypes.add_type("text/css", ".css")

DIST = db.ROOT / "frontend" / "dist"
OPTIONS = {"title", "url", "angle", "script_language", "voice", "voice_speed", "folders", "clip_picking",
           "formats", "custom_ratio", "quality", "music_on", "music_seed", "subtitles_wide", "subtitles_tall", "meta", "channel"}


@asynccontextmanager
async def lifespan(_):
    for name in ("library", "music"):
        try:
            (db.MEDIA / name).mkdir(parents=True, exist_ok=True)
        except OSError as e:  # the Clips step tells the user when the folder is missing
            logging.getLogger("kimflow").warning("Could not create the %s folder: %s", name, e)
    pipeline.recover()
    usage.count("opened")
    yield


app = FastAPI(title="KimFlow", lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)


@app.middleware("http")
async def only_this_page(request: Request, call_next):
    """Other websites open in the same browser must not be able to use this server."""
    if urlparse("//" + request.headers.get("host", "")).hostname not in ("127.0.0.1", "localhost"):
        return JSONResponse({"error": "Open KimFlow at http://127.0.0.1:8765"}, 403)
    if request.method not in ("GET", "HEAD") and request.headers.get("x-kimflow") != "1":
        return JSONResponse({"error": "Blocked"}, 403)
    return await call_next(request)


@app.exception_handler(StepError)
async def step_error(_, e):
    return JSONResponse({"error": str(e)}, 400)


@app.exception_handler(KeyError)
async def missing(_, e):
    return JSONResponse({"error": "Not found"}, 404)


# ---------- settings, voices, channels ----------

@app.get("/api/settings")
def get_settings():
    return {**settings.public(), "usage_ready": bool(usage.ADDRESS)}


@app.put("/api/settings")
def put_settings(change: dict = Body()):
    was_on = usage.on()
    settings.save(change)
    if usage.on() and not was_on:
        usage.count("opened")
    return get_settings()


@app.get("/api/choices")
def choices():
    return {"voices": voice.VOICES, "engines": voice.ENGINES, "transitions": assemble.TRANSITIONS}


@app.post("/api/show")
def show_window():
    """A second start of KimFlow asks the first one to come to the front."""
    if desktop.show:
        desktop.show()
    return {"shown": bool(desktop.show)}


@app.get("/api/reader")
def reader():
    return {"version": transcript.reader_version()}


@app.post("/api/reader/update")
def reader_update():
    if any(pipeline.busy(v) for v in db.all_videos()):
        raise StepError("Wait for the current step to finish before updating.")
    return {"version": transcript.update_reader(), "updated": True}


@app.get("/api/update")
def update_status():
    return updates.first_look()


@app.post("/api/update/{action}")
def update_action(action: str):
    return {"check": updates.check, "download": updates.download, "stop": updates.stop, "install": updates.install}[action]()


@app.post("/api/voices/preview")
def voice_preview(data: dict = Body()):
    lang = "fil" if data.get("lang") == "fil" else "en"
    return FileResponse(voice.preview(data.get("voice", ""), lang), media_type="audio/wav")


@app.get("/api/channels")
def channels():
    return {"channels": publish.public_channels(), "client": publish.CLIENT.exists()}


@app.post("/api/channels/client")
async def channel_client(file: UploadFile):
    publish.save_client(await file.read(100_000))
    return channels()


@app.post("/api/channels/connect")
def channel_connect():
    publish.connect()
    return channels()


@app.delete("/api/channels/{channel_id}")
def channel_remove(channel_id: str):
    publish.disconnect(channel_id)
    return channels()


# ---------- media library ----------

@app.get("/api/library")
def library():
    return {"root": str(assemble.root()), "folders": assemble.folders()}


@app.get("/api/videos/{video_id}/suggest")
def suggest(video_id: str, at: float = 0, search: str = ""):
    """Files for the timeline's swap and add buttons."""
    return assemble.suggest(db.get(video_id), at, search)


@app.post("/api/library/pick")
def library_pick(data: dict = Body()):
    """The timeline item for a chosen file. Swapping keeps the old length, so later clips stay in time."""
    seconds = data.get("seconds")
    return assemble.pick(db.get(data["id"]), data.get("path"), float(seconds) if seconds else None)


@app.get("/api/library/thumb")
def library_thumb(path: str, large: bool = False, at: float | None = None):
    """A still picture of a clip or image. `at` is the second of the clip to show."""
    src = assemble.inside(path)
    if not src.is_file() or src.suffix.lower() not in assemble.VIDEO | assemble.IMAGE:
        raise KeyError(path)
    import hashlib

    folder = db.DATA / "thumbs"
    folder.mkdir(parents=True, exist_ok=True)
    out = folder / (hashlib.sha1(f"{src}{src.stat().st_mtime_ns}{at}{large}".encode()).hexdigest() + ".jpg")
    if not out.exists():
        seek = []
        if src.suffix.lower() not in assemble.IMAGE:
            length = assemble.describe(src)["clip_seconds"]
            seek = ["-ss", min(1, length / 2) if at is None else max(0, min(at, length - 0.2))]
        new = folder / f"{uuid.uuid4().hex}.jpg"  # the page can ask for the same picture twice at once
        ff.run([*seek, "-i", src, "-frames:v", 1, "-vf", f"scale={960 if large else 240}:-2", new])
        db.replace(new, out)
    return FileResponse(out, headers={"Cache-Control": "max-age=3600"})


# ---------- videos ----------

@app.get("/api/videos")
def videos():
    return [{**{k: v.get(k) for k in ("id", "title", "created", "steps", "uploads")}, "picture": picture(v)}
            for v in db.all_videos()]


def picture(video):
    """The address of a picture for the list of videos: its thumbnail, or else its first clip."""
    for name in video.get("exports") or {}:
        file = db.folder(video["id"]) / thumbnail.filename(name)
        if file.is_file():
            return f"/api/videos/{video['id']}/file/{file.name}?v={file.stat().st_mtime_ns}"
    if video.get("timeline"):
        return "/api/library/thumb?large=true&path=" + quote(video["timeline"][0]["path"])
    return None


@app.post("/api/videos")
def create_video(data: dict = Body()):
    url = (data.get("url") or "").strip()
    if url:
        transcript.video_id(url)
    video = db.create({"title": "", "url": url, "angle": str(data.get("angle") or "")})
    usage.count("started")
    if url:
        return pipeline.start(video["id"], "transcript")
    return db.update(video["id"], {"title": "New video"})


@app.get("/api/videos/{video_id}")
def one_video(video_id: str):
    return db.get(video_id)


@app.delete("/api/videos/{video_id}")
def delete_video(video_id: str):
    if pipeline.busy(db.get(video_id)):
        raise StepError("Wait for the current step to finish before deleting this video.")
    db.delete(video_id)
    return {}


@app.patch("/api/videos/{video_id}")
def patch_video(video_id: str, change: dict = Body()):
    if change.get("custom_ratio"):
        settings.ratio(change["custom_ratio"])
    return db.update(video_id, {k: v for k, v in change.items() if k in OPTIONS})


@app.post("/api/videos/{video_id}/run/{step}")
def run_step(video_id: str, step: str):
    return pipeline.start(video_id, step)


@app.post("/api/videos/{video_id}/approve/{step}")
def approve_step(video_id: str, step: str):
    return pipeline.approve(video_id, step)


@app.put("/api/videos/{video_id}/text/{step}")
def save_text(video_id: str, step: str, data: dict = Body()):
    text, video = str(data.get("text", "")).strip(), db.get(video_id)
    if not text:
        raise StepError("The text is empty.")
    if step == "transcript":
        values, name = {"transcript": text}, "1_transcript.txt"
        if not video.get("transcript"):
            values["transcript_source"] = "pasted by you"
        if data.get("language") in ("en", "fil"):
            values["language"] = data["language"]
    elif step == "script":
        if not video.get("transcript"):
            raise StepError("Add the transcript first.")
        values, name = {"script": text, "check": script.check(text, video["transcript"], video.get("angle", ""))}, "2_script.txt"
    else:
        raise StepError("This step has no text.")
    video = pipeline.ready(video_id, step, values)
    (db.folder(video_id) / name).write_text(text, encoding="utf-8")
    return video


@app.get("/api/videos/{video_id}/prompt")
def copy_prompt(video_id: str):
    video = db.get(video_id)
    if not video.get("transcript"):
        raise StepError("Add the transcript first.")
    return {"prompt": script.manual_prompt(video)}


@app.post("/api/videos/{video_id}/audio/{step}")
async def upload_audio(video_id: str, step: str, file: UploadFile):
    video = db.get(video_id)
    if pipeline.busy(video):
        raise StepError("Please wait for the current step to finish.")
    ending = Path(file.filename or "").suffix.lower()
    if ending not in assemble.AUDIO | assemble.VIDEO:
        raise StepError("Choose an audio or video file.")
    key, name = {"transcript": ("reference_audio", "reference"), "voice": ("own_voice", "own_voice")}[step]
    with open(db.folder(video_id) / (name + ending), "wb") as out:
        while block := await file.read(1 << 20):
            out.write(block)
    db.update(video_id, {key: name + ending})
    return pipeline.start(video_id, step)


@app.delete("/api/videos/{video_id}/audio/voice")
def remove_own_voice(video_id: str):
    return db.update(video_id, {"own_voice": None})


@app.put("/api/videos/{video_id}/timeline")
def save_timeline(video_id: str, items: list[dict] = Body()):
    return pipeline.ready(video_id, "assemble", {"timeline": assemble.edit(db.get(video_id), items), "preview_version": 0})


@app.post("/api/videos/{video_id}/preview")
def preview(video_id: str, data: dict = Body({})):
    def work(video, progress):
        names = [n for n in (video.get("formats") or settings.load()["formats"]) if n in export.SLUG] or ["16:9"]
        name = data.get("format") if data.get("format") in names else names[0]
        export.render(video, name, progress, quick=True)
        return {"preview_version": int(time.time()), "preview_format": name}

    return pipeline.submit(video_id, "assemble", work)


@app.post("/api/videos/{video_id}/thumbnail")
def make_thumbnail(video_id: str, data: dict = Body()):
    video, name = db.get(video_id), data.get("format")
    if name not in (video.get("exports") or {}):
        raise StepError("Export this format first.")
    text = str(data.get("text", ""))
    before = (video.get("thumbs") or {}).get(name) or {}
    ai, clip = bool(data.get("ai")), int(data.get("clip", before.get("clip", 0)))
    made = thumbnail.make_ai(video, name, text) if ai else thumbnail.make(video, name, text, clip)
    db.update(video_id, lambda v: v.setdefault("thumbs", {}).update({name: {"ai": ai, "clip": clip, "version": made["version"]}}))
    return made


@app.post("/api/videos/{video_id}/details")
def rewrite_details(video_id: str):
    video = db.get(video_id)
    return db.update(video_id, publish.write_details({**video, "meta": {}}))


@app.post("/api/videos/{video_id}/publish")
def publish_video(video_id: str, options: dict = Body()):
    video = db.get(video_id)
    if video["steps"]["export"]["status"] != "approved":
        raise StepError("Approve the exported video first.")
    publish.body(video.get("meta", {}), options, "en")  # show mistakes straight away

    def finished():
        pipeline.set_step(video_id, "publish", status="approved", message="", progress=100)
        usage.count("done:publish")

    return pipeline.submit(video_id, "publish", lambda v, progress: publish.upload(v, options, progress), finished)


@app.get("/api/videos/{video_id}/file/{name}")
def video_file(video_id: str, name: str, download: bool = False):
    db.get(video_id)
    path = db.folder(video_id) / name
    if not re.fullmatch(r"[1-6]_\w+\.(mp4|srt|txt|wav|jpg)|3_words\.json", name) or not path.is_file():
        raise KeyError(name)
    return FileResponse(path, filename=name if download else None, headers={"Cache-Control": "no-cache"})


if DIST.exists():
    app.mount("/", StaticFiles(directory=DIST, html=True))
