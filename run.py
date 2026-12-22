"""Starts KimFlow and opens it in the browser."""
import logging
import os
import socket
import sys
import threading
import time
import traceback
import urllib.request
import webbrowser
from logging.handlers import RotatingFileHandler
from pathlib import Path

ROOT = Path(__file__).resolve().parent
PORT = int(os.environ.get("KIMFLOW_PORT", 8765))

if (ROOT / "installed.txt").exists():  # put there by the Windows installer, which replaces ROOT on every update
    os.environ.setdefault("KIMFLOW_DATA", str(Path(os.environ["LOCALAPPDATA"]) / "KimFlow"))
    os.environ.setdefault("KIMFLOW_MEDIA", str(Path.home() / "Videos" / "KimFlow"))


def prepare_windows():
    """Clicking inside a Windows console selects text and freezes the program. Turn that off."""
    import ctypes

    kernel = ctypes.windll.kernel32
    kernel.SetConsoleTitleW("KimFlow (keep this window open)")
    kernel.CreateMutexW(None, False, "KimFlowIsRunning")  # the installer asks the user to close KimFlow first
    kernel.GetStdHandle.restype = ctypes.c_void_p
    handle, mode = ctypes.c_void_p(kernel.GetStdHandle(-10)), ctypes.c_uint()
    if kernel.GetConsoleMode(handle, ctypes.byref(mode)):
        kernel.SetConsoleMode(handle, (mode.value | 0x80) & ~0x40)


def answers(port):
    """'KimFlow', 'other' or '' for whatever is listening on this port."""
    with socket.socket() as s:
        s.settimeout(1)
        if s.connect_ex(("127.0.0.1", port)):
            return ""
    try:
        direct = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        page = direct.open(f"http://127.0.0.1:{port}/", timeout=5).read(5000)
        return "KimFlow" if b"<title>KimFlow" in page else "other"
    except Exception:
        return "other"


def usable(port):
    with socket.socket() as s:
        if sys.platform != "win32":  # there it means "share the port"; elsewhere "ignore old connections"
            s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            s.bind(("127.0.0.1", port))
            return True
        except OSError:
            return False


def open_browser(address, port=None):
    if os.environ.get("KIMFLOW_NO_BROWSER"):
        return
    for _ in range(240):  # the first start can be slow, so wait until the page is there
        if port is None or answers(port):
            webbrowser.open(address)
            return
        time.sleep(0.5)


def main():
    if sys.platform == "win32":
        prepare_windows()
    for port in range(PORT, PORT + 20):
        found = answers(port)
        if found == "KimFlow":
            print(f"KimFlow is already running at http://127.0.0.1:{port}")
            open_browser(f"http://127.0.0.1:{port}")
            return
        if not found and usable(port):
            break
    else:
        raise SystemExit(f"Ports {PORT} to {PORT + 19} are all in use. Restart your computer and try again.")

    address = f"http://127.0.0.1:{port}"
    print("\n  Starting KimFlow. The first start can take a minute.", flush=True)
    import uvicorn

    from backend import db

    db.con()  # creates the data folder
    log = RotatingFileHandler(db.DATA / "kimflow.log", maxBytes=1_000_000, backupCount=1, encoding="utf-8")
    log.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
    logging.basicConfig(level=logging.WARNING, handlers=[log, logging.StreamHandler()])
    print(f"\n  KimFlow opens at {address}\n  Keep this window open. Press Ctrl+C to stop.\n", flush=True)
    threading.Thread(target=open_browser, args=(address, port), daemon=True).start()
    uvicorn.run("backend.main:app", host="127.0.0.1", port=port, log_level="warning", log_config=None)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        pass
    except BaseException as e:
        if sys.platform != "win32" or not sys.stdin or not sys.stdin.isatty():
            raise
        # A double-clicked window closes at once, so give the user time to read the problem.
        print(e) if isinstance(e, SystemExit) else traceback.print_exc()
        input("\nKimFlow stopped. Press Enter to close this window.")
