"""Text generation. Gemini's free tier goes first if its key is saved. An OpenAI key alone works too."""
import base64
import json
import re

import httpx

from . import settings
from .db import StepError

NO_KEY = ("No AI key is saved. Add a Gemini or OpenAI key in Settings, or use 'Copy prompt', "
          "paste it into any AI chat, and paste the answer back here.")


def available() -> bool:
    s = settings.load()
    return bool(s["gemini_key"] or s["openai_key"])


def error_text(response) -> str:
    try:
        return response.json()["error"]["message"][:300]
    except Exception:
        return response.text[:300]


def _gemini(s, model, prompt, images=()):
    parts = [{"inline_data": {"mime_type": "image/jpeg", "data": base64.b64encode(i).decode()}} for i in images]
    r = httpx.post(
        f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
        headers={"x-goog-api-key": s["gemini_key"]},
        json={"contents": [{"role": "user", "parts": [*parts, {"text": prompt}]}]},
        timeout=180,
    )
    if r.status_code != 200:
        raise StepError(f"Gemini ({model}): {error_text(r)}")
    candidate = (r.json().get("candidates") or [{}])[0]
    parts = candidate.get("content", {}).get("parts", [])
    text = "".join(p.get("text", "") for p in parts if not p.get("thought"))
    if not text.strip():
        raise StepError(f"Gemini ({model}) gave no answer ({candidate.get('finishReason', 'blocked')}).")
    return text.strip()


def _openai(s, prompt, images=()):
    content = [{"type": "image_url", "image_url": {
        "url": "data:image/jpeg;base64," + base64.b64encode(i).decode(), "detail": "low"}} for i in images]
    content = [*content, {"type": "text", "text": prompt}] if images else prompt
    r = httpx.post(
        "https://api.openai.com/v1/chat/completions",
        headers={"Authorization": "Bearer " + s["openai_key"]},
        json={"model": s["openai_model"], "messages": [{"role": "user", "content": content}]},
        timeout=180,
    )
    if r.status_code != 200:
        raise StepError(f"OpenAI: {error_text(r)}")
    return (r.json()["choices"][0]["message"]["content"] or "").strip()


def ask(prompt, light=False, images=()) -> tuple[str, str]:
    """Returns (answer, model used). light=True starts with the model that has the larger free allowance.
    images are JPEG files as bytes, shown in order before the prompt."""
    s = settings.load()
    if not available():
        raise StepError(NO_KEY)
    tries = []
    if s["gemini_key"]:
        models = [s["gemini_model"], s["gemini_light_model"]]
        for model in reversed(models) if light else models:
            tries.append((model, lambda m=model: _gemini(s, m, prompt, images)))
    if s["openai_key"] and (s["use_openai_backup"] or not s["gemini_key"]):
        tries.append((s["openai_model"], lambda: _openai(s, prompt, images)))
    problems = []
    for name, call in tries:
        try:
            if answer := call():
                return answer, name
        except (StepError, httpx.HTTPError) as e:
            problems.append(str(e) or type(e).__name__)
    raise StepError("The AI services did not answer. " + " | ".join(problems))


def parse_json(text) -> dict:
    m = re.search(r"\{.*\}", text, re.S)
    try:
        return json.loads(m[0])
    except (TypeError, ValueError):
        raise StepError("The AI answer was not in the expected form. Please run this step again.")
