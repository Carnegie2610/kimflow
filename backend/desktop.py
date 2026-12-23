"""The KimFlow window. The page inside it is the same one that a browser would show.

Windows shows it with WebView2, which is part of Windows. On Linux an installed Chrome or Chromium shows it as an app.
If neither works, KimFlow opens in the normal browser instead.
"""
import logging
import os
import shutil
import subprocess
import sys
import webbrowser
from html import escape
from pathlib import Path

from . import db

TITLE = "KimFlow"
SIZE = (1240, 760)
ICON = next((p for p in (db.ROOT / "kimflow.ico", db.ROOT / "packaging" / "kimflow.ico") if p.exists()), None)
CHROMES = ("google-chrome", "google-chrome-stable", "chromium", "chromium-browser", "brave-browser", "microsoft-edge")
log = logging.getLogger("kimflow")

show = None  # brings the open window to the front; set while there is one


def page(text):
    return ("<!doctype html><meta charset=utf-8><style>body{font:18px 'Segoe UI',sans-serif;background:#f5f4f0;color:#1d1d1b;"
            "display:grid;place-items:center;height:90vh;margin:0 40px;white-space:pre-wrap}</style><p>" + escape(text))


def ask(text, kind):
    """A plain Windows message. Returns the number of the button that was pressed."""
    import ctypes

    return ctypes.windll.user32.MessageBoxW(None, text, TITLE, kind | 0x10000)  # in front of other windows


def tell(text):
    ask(text, 0x10)


def busy():
    from . import pipeline

    return any(pipeline.busy(v) for v in db.all_videos())


def may_close():
    return not busy() or ask("KimFlow is still working on a video. If you close it now, that step stops and you have to run "
                             "it again.\n\nClose KimFlow?", 0x4 | 0x30 | 0x100) == 6


def windows(address, wait):
    global show
    import webview
    from webview.platforms import winforms

    if winforms.renderer != "edgechromium":
        raise RuntimeError("WebView2 is not installed")
    from System import Action

    webview.settings["ALLOW_DOWNLOADS"] = True
    if os.environ.get("KIMFLOW_DEBUG_PORT"):  # lets packaging/smoke.py use the real window
        webview.settings["REMOTE_DEBUGGING_PORT"] = int(os.environ["KIMFLOW_DEBUG_PORT"])
    try:  # small laptops have less room than SIZE
        screen = webview.screens[0]
        width, height = min(SIZE[0], int(screen.width * 0.95)), min(SIZE[1], int(screen.height * 0.88))
        x, y = screen.x + (screen.width - width) // 2, screen.y + (screen.height - height) // 3  # above the taskbar
    except Exception:
        (width, height), x, y = SIZE, None, None
    window = webview.create_window(TITLE, html=page("Starting KimFlow…"), width=width, height=height, x=x, y=y,
                                   min_size=(600, 400), text_select=True, background_color="#F5F4F0")
    window.events.closing += may_close

    def front():
        import ctypes

        user, handle = ctypes.windll.user32, window.native.Handle.ToInt32()
        if user.IsIconic(handle):
            user.ShowWindow(handle, 9)
        user.SetForegroundWindow(handle)

    def start():
        global show
        window.events.loaded.wait(60)

        def menus():  # right-click, so that people can paste their keys
            window.native.browser.webview.CoreWebView2.Settings.AreDefaultContextMenusEnabled = True
        try:
            window.native.Invoke(Action(menus))
        except Exception:
            log.exception("The right-click menu is not available")
        problem = wait()
        if problem:
            window.load_html(page(f"KimFlow could not start.\n\n{problem}\n\nMore details are in {db.DATA / 'kimflow.log'}"))
        else:
            window.load_url(address)
            show = front

    webview.start(start, gui="edgechromium", private_mode=False, storage_path=str(db.DATA / "window"),
                  icon=str(ICON) if ICON else None)
    show = None


def linux(address, wait):
    global show
    program = next(filter(None, map(shutil.which, CHROMES)), None)
    if not program:
        raise RuntimeError("Chrome or Chromium is not installed")
    if problem := wait():
        raise SystemExit("KimFlow could not start. " + problem)
    command = [program, "--app=" + address, f"--user-data-dir={Path(db.DATA).resolve() / 'window'}", "--no-first-run",
               "--no-default-browser-check", "--window-size={},{}".format(*SIZE)]
    show = lambda: subprocess.Popen(command, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    code = show().wait()
    show = None
    if code:
        raise RuntimeError(f"{program} stopped with code {code}")


def run(address, wait):
    """Shows KimFlow until the user closes it. wait() returns when the server is ready, with the problem if there is one."""
    try:
        return windows(address, wait) if sys.platform == "win32" else linux(address, wait)
    except Exception as e:
        log.warning("No own window (%s), using the browser", e)
    if problem := wait():
        raise SystemExit("KimFlow could not start. " + problem)
    webbrowser.open(address)
    if sys.platform == "win32":
        ask("KimFlow is open in your browser.\n\nPress OK here when you want to stop KimFlow.", 0x40)
    else:
        print(f"\n  KimFlow is open in your browser at {address}\n  Press Ctrl+C here to stop it.\n", flush=True)
        import threading

        threading.Event().wait()
