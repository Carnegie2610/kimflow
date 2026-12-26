"""Thumbnails: a frame plus a short text, or an optional AI picture that only runs when the user asks."""
import base64
import time

import httpx
from PIL import Image, ImageDraw, ImageEnhance, ImageFont, ImageOps

from .. import db, ff, llm, settings
from ..db import StepError
from . import assemble
from .export import SLUG

YELLOW, WHITE = (255, 214, 10), (255, 255, 255)


def canvas(name, video):
    made = (video.get("exports") or {}).get(name)
    if name == "custom" and made:
        scale = 1280 / max(made["width"], made["height"])
        return round(made["width"] * scale), round(made["height"] * scale)
    return {"16:9": (1280, 720), "9:16": (1080, 1920), "1:1": (1080, 1080)}.get(name, (1280, 720))


def filename(name):
    return f"6_thumbnail_{SLUG[name]}.jpg"


def font(px):
    for name in ("DejaVuSans-Bold.ttf", "arialbd.ttf", "Arial Bold.ttf", "LiberationSans-Bold.ttf"):
        try:
            return ImageFont.truetype(name, px)
        except OSError:
            continue
    return ImageFont.load_default(px)


def wrap(draw, text, face, width):
    lines = []
    for word in text.split():
        if lines and draw.textlength(lines[-1] + " " + word, font=face) <= width:
            lines[-1] += " " + word
        else:
            lines.append(word)
    return lines


def save(picture, path):
    for quality in (90, 80, 65, 50):  # YouTube accepts at most 2 MB
        picture.save(path, "JPEG", quality=quality)
        if path.stat().st_size < 1_900_000:
            return


def background(video, second, media):
    folder = db.folder(video["id"])
    if media:
        path = assemble.inside(media)
        if path.suffix.lower() in assemble.IMAGE:
            return Image.open(path)
        src, at = path, 1.0
    else:
        timeline = video.get("timeline") or []
        if not timeline:
            raise StepError("Assemble the clips first.")
        item = timeline[int(second) % len(timeline)]
        src = assemble.inside(item["path"])
        if item["kind"] == "image":
            return Image.open(src)
        at = item["start"] + item["seconds"] / 2
    frame = folder / "frame.png"
    ff.run(["-ss", f"{at:.2f}", "-i", src, "-frames:v", 1, frame])
    with Image.open(frame) as im:
        picture = im.convert("RGB")
    frame.unlink()
    return picture


def make(video, name, text, clip=0, media=None):
    """clip is the number of the timeline clip whose middle frame is used."""
    w, h = canvas(name, video)
    picture = ImageOps.fit(ImageOps.exif_transpose(background(video, clip, media)).convert("RGB"), (w, h))
    picture = ImageEnhance.Color(picture).enhance(1.2)
    shade = Image.new("L", (1, h))
    for y in range(h):
        shade.putpixel((0, y), int(215 * max(0, (y / h - 0.35) / 0.65)))
    picture.paste((8, 8, 14), (0, 0), shade.resize((w, h)))
    draw, text = ImageDraw.Draw(picture), " ".join((text or "").upper().split())[:80]
    if text:
        px = int(min(w, h) * 0.19)
        while True:
            face = font(px)
            lines = wrap(draw, text, face, w * 0.9)
            fits = len(lines) * px * 1.08 < h * 0.5 and all(draw.textlength(x, font=face) <= w * 0.9 for x in lines)
            if fits or px < 24:
                break
            px = int(px * 0.92)
        y = h * (0.80 if h > w else 0.94) - len(lines) * px * 1.08
        for i, line in enumerate(lines):
            draw.text((w * 0.05, y), line, font=face, fill=YELLOW if i == len(lines) - 1 else WHITE,
                      stroke_width=max(2, px // 14), stroke_fill=(0, 0, 0))
            y += px * 1.08
    save(picture, db.folder(video["id"]) / filename(name))
    return {"file": filename(name), "version": time.time()}


def make_ai(video, name, text):
    s = settings.load()
    if not s["openai_key"]:
        raise StepError("AI thumbnails need your OpenAI key. Add it in Settings.")
    w, h = canvas(name, video)
    prompt = (s["prompts"]["thumbnail_tall" if h > w else "thumbnail_wide"]
              + f"\nVideo title: {video.get('meta', {}).get('title') or video['title']}"
              + (f'\nHeadline to show, spelled exactly: "{text}"' if text else "\nNo text in the image."))
    r = httpx.post("https://api.openai.com/v1/images/generations", timeout=300,
                   headers={"Authorization": "Bearer " + s["openai_key"]},
                   json={"model": s["openai_image_model"], "prompt": prompt, "quality": "medium", "n": 1,
                         "size": "1536x864" if w > h else "864x1536" if h > w else "1024x1024"})
    if r.status_code != 200:
        raise StepError("OpenAI images: " + llm.error_text(r))
    raw = db.folder(video["id"]) / "ai.png"
    raw.write_bytes(base64.b64decode(r.json()["data"][0]["b64_json"]))
    with Image.open(raw) as im:
        save(ImageOps.fit(im.convert("RGB"), (w, h)), db.folder(video["id"]) / filename(name))
    raw.unlink()
    return {"file": filename(name), "version": time.time()}
