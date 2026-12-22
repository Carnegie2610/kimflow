"""Uses a running KimFlow like a person would: real voice, real speech-to-text, two real videos, and the page itself.

Run with:  python packaging/smoke.py http://127.0.0.1:8765 <media folder> <ffmpeg> <folder for screenshots>
Needs Playwright and Microsoft Edge. No AI key is used, and nothing is uploaded.
"""
import difflib
import json
import re
import subprocess
import sys
import time
import urllib.request
import uuid
from pathlib import Path

ADDRESS, MEDIA, FFMPEG, SHOTS = sys.argv[1], Path(sys.argv[2]), sys.argv[3], Path(sys.argv[4])
SCRIPT = ("What if breakfast vanished tomorrow? Tiny workers keep it on your table. Somebody once counted many homes "
          "for them beside a single farm. Look after them, and they will look after you.")


def call(method, path, body=None, file=None):
    headers, data = {"X-KimFlow": "1"}, None
    if file:
        edge = uuid.uuid4().hex
        headers["Content-Type"] = "multipart/form-data; boundary=" + edge
        data = (f'--{edge}\r\nContent-Disposition: form-data; name="file"; filename="{file.name}"\r\n\r\n'.encode()
                + file.read_bytes() + f"\r\n--{edge}--\r\n".encode())
    elif body is not None:
        headers["Content-Type"], data = "application/json", json.dumps(body).encode()
    request = urllib.request.Request(ADDRESS + "/api" + path, data, headers, method=method)
    try:
        with urllib.request.urlopen(request, timeout=300) as r:
            return json.loads(r.read())
    except urllib.error.HTTPError as e:
        raise SystemExit(f"{method} {path}: {e.code} {e.read().decode()}")


def wait(video_id, step, minutes=10):
    began = time.time()
    while time.time() - began < minutes * 60:
        video = call("GET", "/videos/" + video_id)
        now = video["steps"][step]
        if now["status"] == "error":
            raise SystemExit(f"{step}: {now['message']}")
        if now["status"] == "review":
            print(f"ok  {step} ({time.time() - began:.0f} s)", flush=True)
            return video
        time.sleep(1)
    raise SystemExit(step + " took too long")


def main():
    folder = MEDIA / "library" / "Mga hayop ñ ünï"  # spaces and accents, like real folders
    folder.mkdir(parents=True, exist_ok=True)
    (MEDIA / "music").mkdir(parents=True, exist_ok=True)
    make = lambda *args: subprocess.run([FFMPEG, "-loglevel", "error", "-y", *map(str, args)], check=True)
    for i, src in enumerate(("testsrc2=s=1280x720", "mandelbrot=s=720x1280", "smptebars=s=1280x720")):
        make("-f", "lavfi", "-i", src + ":r=25", "-t", 6, "-pix_fmt", "yuv420p", folder / f"it's clip {i}.mp4")
    make("-f", "lavfi", "-i", "sine=frequency=90:duration=5", MEDIA / "music" / "tune é.mp3")
    assert [f["name"] for f in call("GET", "/library")["folders"]] == [folder.name]

    video = call("POST", "/videos", {})
    url = "/videos/" + video["id"]
    call("PUT", url + "/text/transcript", {"text": "A farm needs bees.", "language": "en"})
    call("POST", url + "/approve/transcript")
    call("PUT", url + "/text/script", {"text": SCRIPT})
    call("POST", url + "/approve/script")
    call("PATCH", url, {"subtitles_wide": "both", "subtitles_tall": "burn", "quality": 1080})
    for step in ("voice", "assemble", "export"):
        call("POST", f"{url}/run/{step}")
        video = wait(video["id"], step)
        if step != "export":
            call("POST", f"{url}/approve/{step}")
    assert set(video["exports"]) == {"16:9", "9:16"} and all(x["seconds"] > 8 for x in video["exports"].values()), video["exports"]

    from playwright.sync_api import sync_playwright

    SHOTS.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="msedge")
        page = browser.new_page(viewport={"width": 1300, "height": 900})
        problems = []
        page.on("pageerror", lambda e: problems.append(str(e)))
        page.goto(f"{ADDRESS}/#video/{video['id']}")
        page.locator(".steps button").nth(4).click()
        player = page.locator("video").first
        player.wait_for()
        player.evaluate("v => { v.muted = true; return v.play() }")
        page.wait_for_timeout(1500)
        assert player.evaluate("v => v.currentTime") > 0.3, "the finished video does not play"
        page.screenshot(path=SHOTS / "export.png")
        # Make it again while the browser has the old file open.
        call("POST", url + "/run/export")
        wait(video["id"], "export")
        page.goto(f"{ADDRESS}/#settings")
        page.get_by_role("button", name="Update the YouTube reader").click()
        page.get_by_text("is ready. Close KimFlow").wait_for(timeout=120_000)
        page.screenshot(path=SHOTS / "settings.png", full_page=True)
        assert not problems, problems
        browser.close()
    print("ok  the page in Microsoft Edge", flush=True)

    voice = SHOTS / "voice.wav"
    with urllib.request.urlopen(f"{ADDRESS}/api{url}/file/3_voice.wav") as r:
        voice.write_bytes(r.read())
    call("PUT", "/settings", {"whisper_model": "base"})  # a smaller download than the default
    heard = call("POST", "/videos", {})
    call("POST", f"/videos/{heard['id']}/audio/transcript", file=voice)
    heard = wait(heard["id"], "transcript")
    words = lambda t: re.findall(r"\w+", t.lower())
    same = difflib.SequenceMatcher(None, words(SCRIPT), words(heard["transcript"])).ratio()
    assert heard["transcript_source"] == "speech-to-text on your PC" and same > 0.8, heard["transcript"]
    print(f"ok  speech-to-text understood {same:.0%}", flush=True)


if __name__ == "__main__":
    main()
