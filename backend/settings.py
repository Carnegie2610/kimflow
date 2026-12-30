"""App settings, with the default prompts. Everything here can be changed on the Settings page."""
import math
import re

from . import db

SECRETS = ["gemini_key", "openai_key", "azure_key"]

DEFAULTS = {
    "gemini_key": "",
    "openai_key": "",
    "azure_key": "",
    "azure_region": "",
    "gemini_model": "gemini-3.8-flash",
    "gemini_light_model": "gemini-3.5-flash-lite",
    "openai_model": "gpt-6-luna",
    "openai_transcribe_model": "gpt-transcribe",
    "openai_image_model": "gpt-image-2.5-flare",
    "gemini_voice_model": "gemini-3.8-flash-tts",
    "openai_voice_model": "gpt-realtime-2.1-mini",
    "use_openai_backup": True,
    "whisper_model": "small",
    "auto": {"transcript": False, "script": False, "voice": False, "assemble": False, "export": False},
    "script_language": "same",
    "voice_en": "auto",
    "voice_fil": "auto",
    "voice_speed": 0,
    "library_folder": str(db.MEDIA / "library"),
    "music_folder": str(db.MEDIA / "music"),
    "clip_picking": "match",
    "clip_min": 3.0,
    "clip_max": 6.0,
    "transitions": ["fade", "slideleft", "slideup", "wiperight", "zoomin", "hblur", "circleopen"],
    "transition_seconds": 0.5,
    "fit": "crop",
    "music_on": True,
    "music_volume": 12,
    "formats": ["16:9", "9:16"],
    "custom_ratio": "4:5",
    "quality": 1080,
    "subtitles_wide": "file",
    "subtitles_tall": "burn",
    "short_max_seconds": 175,
    "disclosure": "The voice in this video is AI-generated.",
    "share_usage": "",  # shown (the notice is on the screen), yes, no, or empty before the notice
    "prompts": {
        "script": (
            "You write voiceover scripts for a YouTube channel.\n"
            "Tone: warm, clear storytelling, like explaining something interesting to a friend.\n"
            "Open with a hook in the first two sentences. Use short sentences that are easy to say aloud.\n"
            "Build your own structure and use fresh examples and commentary. Do not follow the order "
            "or the wording of the source.\n"
            "End with a short conclusion and one friendly invitation to subscribe."
        ),
        "title": "One YouTube title, under 70 characters. Specific and honest, no clickbait, no all caps.",
        "description": "A YouTube description of 2 short paragraphs, then 3 relevant hashtags on the last line.",
        "tags": "10 to 15 YouTube tags, each 1 to 3 words.",
        "thumbnail_text": "Text for the thumbnail: 2 to 5 words that create curiosity.",
        "thumbnail_wide": (
            "A bold, high-contrast YouTube thumbnail with one clear subject and lots of empty space for the "
            "headline. Do not copy any existing channel's branding."
        ),
        "thumbnail_tall": (
            "A bold vertical cover image with one clear subject in the centre and the headline in the top third."
        ),
    },
}


def check_key(name, key):
    """Catch a key pasted into the wrong box before it is sent to the wrong company."""
    if key.startswith("sk-ant-"):
        raise db.StepError("That is an Anthropic key. KimFlow needs an OpenAI or Gemini key.")
    if name != "openai_key" and key.startswith("sk-"):
        raise db.StepError("That looks like an OpenAI key. Paste it into the OpenAI box instead. It was not saved here.")
    if name == "openai_key" and key.startswith(("AIza", "AQ.")):
        raise db.StepError("That looks like a Google key. Paste it into the Gemini box instead. It was not saved here.")


def ratio(text):
    """The two sides of an aspect ratio like 4:5 or 2.35:1."""
    m = re.fullmatch(r"(\d{1,4}(?:\.\d{1,3})?):(\d{1,4}(?:\.\d{1,3})?)", str(text).replace(" ", ""))
    a, b = (float(m[1]), float(m[2])) if m else (0, 0)
    if not a or not b:
        raise db.StepError("Type the aspect ratio as two numbers, for example 4 and 5.")
    if not 0.25 <= a / b <= 4:
        raise db.StepError("That shape is too long. The aspect ratio must stay between 4:1 and 1:4.")
    return a, b


def old_custom_size(saved):
    """Earlier versions saved the custom size in pixels."""
    try:
        w, h = int(saved.pop("custom_width", 0)), int(saved.pop("custom_height", 0))
        shape = f"{w // math.gcd(w, h)}:{h // math.gcd(w, h)}"
        ratio(shape)
        saved.setdefault("custom_ratio", shape)
    except (ValueError, ZeroDivisionError, db.StepError):
        pass


def load() -> dict:
    saved = db.kv_get("settings", {})
    old_custom_size(saved)
    out = {**DEFAULTS, **saved}
    for group in ("auto", "prompts"):
        out[group] = {**DEFAULTS[group], **saved.get(group, {})}
    if out["gemini_key"].startswith("sk-"):  # saved in the wrong box by an earlier version
        out["openai_key"] = out["openai_key"] or out["gemini_key"]
        out["gemini_key"] = ""
    return out


def voice_for(lang, s=None) -> str:
    """The default voice. 'auto' follows whichever key is saved, free services first."""
    s = s or load()
    if s["voice_" + lang] != "auto":
        return s["voice_" + lang]
    if s["gemini_key"]:
        return {"en": "gemini:Charon", "fil": "gemini:Kore"}[lang]
    if s["azure_key"] and s["azure_region"]:
        return {"en": "azure:en-US-AndrewMultilingualNeural", "fil": "azure:fil-PH-BlessicaNeural"}[lang]
    if s["openai_key"]:
        return {"en": "openai:cedar", "fil": "openai:marin"}[lang]
    return {"en": "edge:en-US-AndrewMultilingualNeural", "fil": "edge:fil-PH-BlessicaNeural"}[lang]


def public() -> dict:
    """Settings for the page. Keys are never sent back, only whether one is saved."""
    out = load()
    for name in SECRETS:
        out[name] = ""
        out[name + "_saved"] = bool(load()[name])
    out["voice_now"] = {lang: voice_for(lang) for lang in ("en", "fil")}
    out["default_prompts"] = DEFAULTS["prompts"]
    return out


def save(change: dict) -> dict:
    current = load()
    for key, value in change.items():
        if key not in DEFAULTS:
            continue
        if key in SECRETS and not value:
            continue  # an empty box means "keep the saved key"
        if key in SECRETS and value == "-":
            value = ""  # a dash removes it
        if isinstance(value, str) and key not in SECRETS:
            value = value.strip()
            if key.endswith("_folder"):
                value = value.strip('"')  # Windows' "Copy as path" adds quotes
            if not value and key != "disclosure":
                value = DEFAULTS[key]
        elif isinstance(value, str):
            value = value.strip()
            check_key(key, value)
        if key == "custom_ratio":
            ratio(value)
        if key in ("auto", "prompts"):
            value = {**current[key], **{k: v for k, v in value.items() if k in DEFAULTS[key]}}
        current[key] = value
    if float(current["clip_max"]) < float(current["clip_min"]):
        current["clip_max"] = current["clip_min"]
    db.kv_set("settings", current)
    return public()
