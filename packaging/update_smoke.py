"""Updates the installed KimFlow from inside its own window, with a pretend GitHub on this computer.

Run with:  python packaging/update_smoke.py <installed app folder> <KimFlow-Setup.exe> <folder for screenshots>
Needs KIMFLOW_DEBUG_PORT=9222 and KIMFLOW_UPDATE_URL=http://127.0.0.1:9333/latest, Playwright and Pillow.
"""
import hashlib
import json
import re
import subprocess
import sys
import threading
import time
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

APP, SETUP, SHOTS = Path(sys.argv[1]), Path(sys.argv[2]).read_bytes(), Path(sys.argv[3])
ADDRESS = "http://127.0.0.1:8765"
sys.argv[1:] = [ADDRESS, ".", "", sys.argv[3]]  # smoke.py reads these when it is imported
from smoke import call, kimflow_window, picture, post, until  # noqa: E402

starts = []


class GitHub(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path == "/latest":
            body, start = json.dumps(RELEASE).encode(), 0
        else:
            start = int(self.headers.get("Range", "bytes=0-")[6:-1])
            starts.append(start)
            body = SETUP[start:]
        self.send_response(206 if start else 200)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        if self.path != "/latest" and not start:
            body = body[:30_000_000]  # the connection drops once
        self.wfile.write(body)

    def log_message(self, *_):
        pass


def version():
    return re.search(r"\d+\.\d+\.\d+", (APP / "installed.txt").read_text())[0]


def alive():
    try:
        return urllib.request.urlopen(ADDRESS + "/api/update", timeout=5).status == 200
    except OSError:
        return False


NEW = version()
RELEASE = {"tag_name": "v" + NEW, "body": "Clips now fit the script better.", "assets": [
    {"name": "KimFlow-Setup.exe", "size": len(SETUP), "digest": "sha256:" + hashlib.sha256(SETUP).hexdigest(),
     "browser_download_url": "http://127.0.0.1:9333/file"}]}


def main():
    from playwright.sync_api import sync_playwright

    SHOTS.mkdir(parents=True, exist_ok=True)
    threading.Thread(target=ThreadingHTTPServer(("127.0.0.1", 9333), GitHub).serve_forever, daemon=True).start()
    (APP / "installed.txt").write_text("KimFlow 0.0.1")  # the same app, pretending to be an old version
    leftover = APP / "backend" / "from_the_old_version.py"
    leftover.write_text("")
    subprocess.Popen([APP / "python" / "pythonw.exe", "-X", "utf8", APP / "run.py"], cwd=APP)
    until(alive, "KimFlow to start", 60)
    until(kimflow_window, "the window", 60)
    before = [v["id"] for v in call("GET", "/videos")]
    call("PUT", "/settings", {"disclosure": "Kept after the update"})
    assert before, "the earlier test left its videos"

    with sync_playwright() as p:
        browser = p.chromium.connect_over_cdp("http://127.0.0.1:9222")
        page = browser.contexts[0].pages[0]
        page.get_by_text("A new version of KimFlow is available").wait_for(timeout=60_000)
        picture("update-offer")
        page.get_by_role("button", name="Update now").click()
        page.get_by_text("is ready to install").wait_for(timeout=120_000)
        assert len(starts) == 2 and starts[1] > 0, f"the download did not go on from where it stopped: {starts}"
        picture("update-ready")
        page.get_by_role("button", name="Restart and install").click()
        began = time.time()
        until(lambda: not alive(), "KimFlow to close", 30)
    time.sleep(8)
    picture("update-installing")
    until(alive, "KimFlow to open again", 400)
    until(kimflow_window, "the window to open again", 60)
    print(f"ok  KimFlow was back after {time.time() - began:.0f} s", flush=True)
    now = call("GET", "/update")
    assert (now["current"], now["new"]) == (NEW, None), now
    assert not leftover.exists(), "files of the old version are still there"
    assert [v["id"] for v in call("GET", "/videos")] == before, "the videos are gone"
    assert call("GET", "/settings")["disclosure"] == "Kept after the update", "the settings are gone"
    time.sleep(5)
    picture("update-done")
    post(kimflow_window(), 0x10)  # WM_CLOSE
    until(lambda: not alive(), "KimFlow to close")
    print("ok  updated from inside the app", flush=True)


if __name__ == "__main__":
    main()
