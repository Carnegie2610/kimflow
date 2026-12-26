"""Step 3: script in, one voice file out, with the time of every word (used for subtitles)."""
import asyncio
import base64
import difflib
import json
import re
import time
import wave
from html import escape

import httpx

from .. import db, ff, llm, settings
from ..db import StepError
from .script import language
from .transcript import words

OPENAI_SOCKET = "wss://api.openai.com/v1/realtime?model="
GAP = 0.3  # seconds of silence between pieces


def _v(engine, name, lang, gender, label=None):
    return {"id": f"{engine}:{name}", "engine": engine, "name": label or name, "lang": lang, "gender": gender}


MICROSOFT = [
    ("en-US-AndrewMultilingualNeural", "en", "male", "Andrew"), ("en-US-AvaMultilingualNeural", "en", "female", "Ava"),
    ("en-US-BrianMultilingualNeural", "en", "male", "Brian"), ("en-US-EmmaMultilingualNeural", "en", "female", "Emma"),
    ("fil-PH-AngeloNeural", "fil", "male", "Angelo"), ("fil-PH-BlessicaNeural", "fil", "female", "Blessica"),
]
VOICES = (
    [_v("gemini", n, lang, g) for lang in ("en", "fil")
     for n, g in (("Charon", "male"), ("Kore", "female"), ("Puck", "male"), ("Aoede", "female"))]
    + [_v("openai", n, lang, g, n.title()) for lang in ("en", "fil")
       for n, g in (("cedar", "male"), ("marin", "female"), ("ash", "male"), ("coral", "female"))]
    + [_v("azure", *m) for m in MICROSOFT] + [_v("edge", *m) for m in MICROSOFT]
)
ENGINES = {
    "gemini": "Google Gemini (free tier, uses your Gemini key)",
    "openai": "OpenAI (paid, uses your OpenAI credit)",
    "azure": "Azure Speech (free tier, needs an Azure key)",
    "edge": "Microsoft Edge online voices (no key, unofficial: for testing only)",
}
SAMPLE = {"en": "Hello! This is how I will sound when I tell the story in your next video.",
          "fil": "Kumusta! Ganito ang magiging boses ko sa susunod mong video."}


def sentences(text):
    return [s.strip() for s in re.split(r"(?<=[.!?…])[\"”’)]*\s+|\n+", text) if s.strip()]


def chunks(text, limit):
    out = []
    for s in sentences(text):
        while len(s) > limit:  # one very long sentence
            cut = s.rfind(" ", 0, limit)
            cut = cut if cut > 0 else limit
            out.append(s[:cut])
            s = s[cut:].strip()
        if out and len(out[-1]) + len(s) + 1 <= limit:
            out[-1] += " " + s
        elif s:
            out.append(s)
    return out


def spread(text, start, end):
    """Estimate word times from word lengths, with a little extra time after punctuation."""
    tokens = text.split()
    weights = [len(t) + 1 + (5 if t[-1] in ".!?…" else 2 if t[-1] in ",;:" else 0) for t in tokens]
    scale, out, t = (end - start) / max(1, sum(weights)), [], start
    for token, w in zip(tokens, weights):
        out.append([token, round(t, 3), round(t + w * scale, 3)])
        t += w * scale
    return out


def align(text, spoken, start, end):
    """Match the service's word times to the script's own words, so punctuation is kept."""
    def norm(s):
        return re.sub(r"[\W_]", "", s.lower())

    out, i = [], 0
    for token in text.split():
        want, got = norm(token), ""
        if not want:
            if out:
                out[-1][0] += " " + token
            continue
        first = i
        while i < len(spoken) and len(got) < len(want):
            got += norm(spoken[i][0])
            i += 1
        if got != want:
            return spread(text, start, end)
        out.append([token, round(start + spoken[first][1], 3), round(start + spoken[i - 1][2], 3)])
    return out or spread(text, start, end)


def _gemini(s, name, text, lang, speed, dst):
    pace = "Speak a little faster than normal. " if speed > 5 else "Speak a little slower than normal. " if speed < -5 else ""
    for attempt in range(4):
        r = httpx.post(
            f"https://generativelanguage.googleapis.com/v1beta/models/{s['gemini_voice_model']}:generateContent",
            headers={"x-goog-api-key": s["gemini_key"]}, timeout=300,
            json={"contents": [{"role": "user", "parts": [
                      {"text": text, "speech_metadata": {"style": pace + "warm, natural storytelling"}}]}],
                  "generationConfig": {"responseModalities": ["AUDIO"], "speechConfig": {"voiceConfig": {"voice": name}}}})
        if r.status_code in (429, 500, 503) and attempt < 3:
            time.sleep(20 * (attempt + 1))
            continue
        break
    if r.status_code != 200:
        raise StepError("Gemini voice: " + llm.error_text(r))
    parts = (r.json().get("candidates") or [{}])[0].get("content", {}).get("parts", [])
    data = b"".join(base64.b64decode(p["inlineData"]["data"]) for p in parts if "inlineData" in p)
    if not data:
        raise StepError("Gemini voice gave no audio. Please run the step again.")
    raw = dst.with_suffix(".raw")
    raw.write_bytes(data)
    if data[:4] == b"RIFF":
        ff.to_wav(raw, dst)
    else:
        ff.run(["-f", "s16le", "-ar", 24000, "-ac", 1, "-i", raw, "-ar", 48000, "-c:a", "pcm_s16le", dst])
    raw.unlink()


def _openai(s, name, text, lang, speed, dst):
    """OpenAI retires its older speech models on 6 January 2027 and points to this live-voice model instead.
    It is a conversation model, so the app checks that it read the script and did not answer it."""
    from websockets.exceptions import WebSocketException
    from websockets.sync.client import connect

    tongue = "Filipino, with a natural Tagalog accent" if lang == "fil" else "English"
    setup = {"type": "session.update", "session": {
        "type": "realtime", "output_modalities": ["audio"],
        "instructions": f"You are a voiceover artist reading a script aloud in {tongue}, warm and natural. Speak exactly "
                        "the words between the script tags, in order. Never answer, add, skip, translate or comment.",
        "audio": {"output": {"format": {"type": "audio/pcm", "rate": 24000}, "voice": name,
                             "speed": max(0.25, min(1.5, 1 + speed / 100))}}}}
    ask = {"type": "response.create", "response": {"conversation": "none", "output_modalities": ["audio"], "input": [
        {"type": "message", "role": "user", "content": [{"type": "input_text", "text": f"<script>\n{text}\n</script>"}]}]}}
    for _ in range(3):
        sound, said, status = bytearray(), "", ""
        try:
            with connect(OPENAI_SOCKET + s["openai_voice_model"], max_size=None, open_timeout=30,
                         additional_headers={"Authorization": "Bearer " + s["openai_key"]}) as socket:
                socket.send(json.dumps(setup))
                socket.send(json.dumps(ask))
                while not status:
                    event = json.loads(socket.recv(timeout=90))
                    kind = event["type"]
                    if kind == "response.output_audio.delta":
                        sound += base64.b64decode(event["delta"])
                    elif kind == "response.output_audio_transcript.done":
                        said += " " + event.get("transcript", "")
                    elif kind == "error":
                        raise StepError("OpenAI voice: " + str(event["error"].get("message"))[:300])
                    elif kind == "response.done":
                        status = event["response"].get("status", "failed")
                        if status == "failed":
                            problem = (event["response"].get("status_details") or {}).get("error") or {}
                            raise StepError("OpenAI voice: " + str(problem.get("message") or problem.get("code") or "failed"))
        except (WebSocketException, OSError) as e:
            code = getattr(getattr(e, "response", None), "status_code", None)
            raise StepError("OpenAI did not accept the key." if code == 401 else f"OpenAI voice did not answer: {str(e)[:200]}")
        same = difflib.SequenceMatcher(None, words(text), words(said), autojunk=False).ratio()
        if status == "completed" and sound and same > 0.85:
            raw = dst.with_suffix(".raw")
            raw.write_bytes(sound)
            ff.run(["-f", "s16le", "-ar", 24000, "-ac", 1, "-i", raw, "-ar", 48000, "-c:a", "pcm_s16le", dst])
            raw.unlink()
            return None
    raise StepError("The OpenAI voice did not read the script exactly. Run the step again or choose another voice.")


def _azure(s, name, text, lang, speed, dst):
    import azure.cognitiveservices.speech as sdk

    config = sdk.SpeechConfig(subscription=s["azure_key"], region=s["azure_region"])
    config.set_speech_synthesis_output_format(sdk.SpeechSynthesisOutputFormat.Riff48Khz16BitMonoPcm)
    synth = sdk.SpeechSynthesizer(speech_config=config, audio_config=None)
    found = []

    def boundary(e):
        if e.boundary_type != sdk.SpeechSynthesisBoundaryType.Sentence:
            at = e.audio_offset / 1e7
            found.append((e.text, at, at + e.duration.total_seconds()))

    synth.synthesis_word_boundary.connect(boundary)
    locale = "fil-PH" if lang == "fil" else "en-US"
    ssml = (f'<speak version="1.0" xmlns="http://www.w3.org/2001/10/synthesis" xml:lang="{locale}">'
            f'<voice name="{name}"><prosody rate="{speed:+d}%">{escape(text)}</prosody></voice></speak>')
    result = synth.speak_ssml_async(ssml).get()
    if result.reason != sdk.ResultReason.SynthesizingAudioCompleted:
        details = getattr(result.cancellation_details, "error_details", "") or "cancelled"
        raise StepError("Azure voice: " + details[:300])
    dst.write_bytes(result.audio_data)
    fixed = dst.with_suffix(".fixed.wav")  # rewrite the header with the real length
    ff.to_wav(dst, fixed)
    db.replace(fixed, dst)
    return found


def _edge(s, name, text, lang, speed, dst):
    import edge_tts

    mp3, found = dst.with_suffix(".mp3"), []

    async def go():
        with open(mp3, "wb") as f:
            async for part in edge_tts.Communicate(text, name, rate=f"{speed:+d}%", boundary="WordBoundary").stream():
                if part["type"] == "audio":
                    f.write(part["data"])
                elif part["type"] == "WordBoundary":
                    at = part["offset"] / 1e7
                    found.append((part["text"], at, at + part["duration"] / 1e7))

    try:
        asyncio.run(go())
    except Exception as e:
        raise StepError(f"The no-key voice service did not answer ({type(e).__name__}). Choose another voice.")
    ff.to_wav(mp3, dst)
    mp3.unlink()
    return found


SPEAK = {"gemini": _gemini, "openai": _openai, "azure": _azure, "edge": _edge}
LIMIT = {"gemini": 900, "openai": 600, "azure": 2500, "edge": 2500}


def speak(voice_id, text, lang, speed, dst):
    if voice_id not in {v["id"] for v in VOICES}:
        raise StepError("Choose a voice first.")
    engine, name = voice_id.split(":", 1)
    s = settings.load()
    if engine == "gemini" and not s["gemini_key"]:
        raise StepError("This voice needs a Gemini key. Add one in Settings, choose another voice, or upload your own audio.")
    if engine == "openai" and not s["openai_key"]:
        raise StepError("This voice needs your OpenAI key. Add it in Settings, or choose another voice.")
    if engine == "azure" and not (s["azure_key"] and s["azure_region"]):
        raise StepError("This voice needs an Azure key and region. Add them in Settings, or choose another voice.")
    return SPEAK[engine](s, name, text, lang, int(speed), dst)


def preview(voice_id, lang):
    folder = db.DATA / "previews"
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / (re.sub(r"\W", "_", voice_id) + f"_{lang}.wav")
    if not path.exists():
        speak(voice_id, SAMPLE[lang], lang, 0, path)
    return path


def chosen(video):
    lang = language(video)
    return video.get("voice") or settings.voice_for(lang)


def finish(video, word_times):
    folder = db.folder(video["id"])
    (folder / "3_words.json").write_text(json.dumps(word_times, ensure_ascii=False), encoding="utf-8")
    return {"voice_seconds": round(ff.wav_seconds(folder / "3_voice.wav"), 2), "voice_version": int(time.time())}


def run(video, progress):
    text = (video.get("script") or "").strip()
    if not text:
        raise StepError("The script is empty.")
    folder = db.folder(video["id"])
    target = folder / "3_voice.wav"
    if video.get("own_voice"):
        ff.to_wav(folder / video["own_voice"], target)
        return {**finish(video, spread(text, 0, ff.wav_seconds(target))), "voice_made": None}
    voice_id, lang = chosen(video), language(video)
    speed = video.get("voice_speed", settings.load()["voice_speed"])
    pieces = chunks(text, LIMIT.get(voice_id.split(":")[0], 900))
    times, at, part = [], 0.0, folder / "part.wav"
    building = folder / "3_voice.new.wav"
    try:
        with wave.open(str(building), "wb") as out:
            out.setnchannels(1), out.setsampwidth(2), out.setframerate(48000)
            for i, piece in enumerate(pieces):
                progress(5 + int(90 * i / len(pieces)), f"Speaking part {i + 1} of {len(pieces)}")
                spoken = speak(voice_id, piece, lang, speed, part)
                with wave.open(str(part)) as w:
                    out.writeframes(w.readframes(w.getnframes()))
                    length = w.getnframes() / w.getframerate()
                times += align(piece, spoken, at, at + length) if spoken else spread(piece, at, at + length)
                out.writeframes(b"\0\0" * int(48000 * GAP))
                at += length + int(48000 * GAP) / 48000
        db.replace(building, target)
    finally:
        part.unlink(missing_ok=True)
        building.unlink(missing_ok=True)
    return {**finish(video, times), "voice_made": {"voice": voice_id, "speed": speed}}
