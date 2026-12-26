"""Uses a running KimFlow like a person would: real voice, real speech-to-text, two real videos, and the page itself.

Run with:  python packaging/smoke.py http://127.0.0.1:8765 <media folder> <ffmpeg> <folder for screenshots>
Start KimFlow with KIMFLOW_DEBUG_PORT=9222 first, so that this can use its window. Needs Playwright and Pillow. No AI key is used, and nothing is uploaded.
"""
import base64
import ctypes
import difflib
import io
import json
import re
import subprocess
import sys
import threading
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


def top_windows():
    """(handle, class, title) of every visible window."""
    user, found = ctypes.windll.user32, []

    @ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)
    def each(handle, _):
        if user.IsWindowVisible(ctypes.c_void_p(handle)):
            kind, title = ctypes.create_unicode_buffer(200), ctypes.create_unicode_buffer(200)
            user.GetClassNameW(ctypes.c_void_p(handle), kind, 200)
            user.GetWindowTextW(ctypes.c_void_p(handle), title, 200)
            found.append((handle, kind.value, title.value))
        return True

    user.EnumWindows(each, None)
    return found


def consoles():
    return {w for w in top_windows() if w[1] in ("ConsoleWindowClass", "CASCADIA_HOSTING_WINDOW_CLASS")}


def kimflow_window():
    return next((h for h, kind, title in top_windows() if title == "KimFlow" and kind.startswith("WindowsForms")), None)


def message_box():
    return next((h for h, kind, title in top_windows() if title == "KimFlow" and kind == "#32770"), None)


def until(check, what, seconds=20):
    for _ in range(seconds * 5):
        if value := check():
            return value
        time.sleep(0.2)
    raise SystemExit("Waited too long for: " + what)


def post(handle, message, value=0):
    ctypes.windll.user32.PostMessageW(ctypes.c_void_p(handle), message, ctypes.c_void_p(value), None)


def picture(name):
    """The whole desktop, also printed small into the log."""
    from PIL import ImageGrab

    shot = ImageGrab.grab()
    shot.save(SHOTS / f"{name}.png")
    small = io.BytesIO()
    shot.convert("RGB").resize((900, 900 * shot.height // shot.width)).save(small, "JPEG", quality=45)
    print(f"PICTURE {name} {base64.b64encode(small.getvalue()).decode()}", flush=True)


def close_window(url):
    """Closing while KimFlow is working asks first. After that, nothing may keep running."""
    call("POST", url + "/run/export")
    until(lambda: call("GET", url)["steps"]["export"]["progress"] > 5, "the export to start")
    post(kimflow_window(), 0x10)  # WM_CLOSE
    box = until(message_box, "the question before closing")
    picture("closing")
    post(box, 0x111, 7)  # No
    until(lambda: not message_box(), "the question to go away")
    time.sleep(1)
    assert kimflow_window() and call("GET", url)["steps"]["export"]["status"] == "running", "No must keep KimFlow open"
    post(kimflow_window(), 0x10)
    post(until(message_box, "the question before closing"), 0x111, 6)  # Yes

    def left():
        names = subprocess.run(["powershell", "-NoProfile", "-Command", "Get-CimInstance Win32_Process | Where-Object { "
                                "$_.ExecutablePath -like '*\\Programs\\KimFlow\\*' -or $_.CommandLine -like '*\\KimFlow\\window*' } "
                                "| Where-Object ProcessId -ne $PID | ForEach-Object Name"], capture_output=True, text=True).stdout.split()
        return names
    for _ in range(15):
        if not left():
            print("ok  closing the window stops everything", flush=True)
            return
        time.sleep(1)
    raise SystemExit(f"Still running after closing: {left()}")


def main():
    SHOTS.mkdir(parents=True, exist_ok=True)
    before, black, done = consoles(), set(), threading.Event()

    def watch():
        while not done.wait(0.03):
            black.update(consoles() - before)
    threading.Thread(target=watch, daemon=True).start()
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

    with sync_playwright() as p:
        browser = p.chromium.connect_over_cdp("http://127.0.0.1:9222")
        page = browser.contexts[0].pages[0]
        assert page.url.startswith(ADDRESS), page.url
        picture("start")
        box = (ctypes.c_long * 4)()
        ctypes.windll.user32.GetWindowRect(ctypes.c_void_p(kimflow_window()), box)
        wide, high = (ctypes.windll.user32.GetSystemMetrics(i) for i in (0, 1))
        print(f"window {list(box)} on a {wide}x{high} screen", flush=True)
        assert box[0] >= 0 and box[1] >= 0 and box[2] <= wide and box[3] <= high, "the window does not fit on the screen"
        problems = []
        page.on("pageerror", lambda e: problems.append(str(e)))
        page.goto(f"{ADDRESS}/#video/{video['id']}")
        page.locator(".steps button").nth(4).click()
        player = page.locator("video").first
        player.wait_for()
        player.evaluate("v => { v.muted = true; return v.play() }")
        page.wait_for_timeout(1500)
        assert player.evaluate("v => v.currentTime") > 0.3, "the finished video does not play"
        picture("export")
        # Make it again while the browser has the old file open.
        call("POST", url + "/run/export")
        wait(video["id"], "export")
        page.goto(f"{ADDRESS}/#settings/app")
        page.get_by_role("button", name="Update the YouTube reader").click()
        page.get_by_text("is ready. Close KimFlow").wait_for(timeout=120_000)
        assert not problems, problems
    print("ok  the page in the KimFlow window", flush=True)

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

    close_window(url)
    done.set()
    assert not black, f"black windows appeared: {black}"
    print("ok  no black windows", flush=True)


if __name__ == "__main__":
    main()
