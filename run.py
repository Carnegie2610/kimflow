"""Starts KimFlow and shows its window. Closing the window stops everything."""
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
WINDOWS = sys.platform == "win32"
NO_WINDOW = bool(os.environ.get("KIMFLOW_NO_BROWSER"))


def media_folder(home):
    """Where a Windows user's clips and music go. Windows can stop unknown programs from writing to Videos, so new users
    get a folder beside it. Keep the choice in step with MediaDir in packaging/kimflow.iss."""
    earlier = home / "Videos" / "KimFlow"
    return earlier if (earlier / "library").is_dir() else home / "KimFlow"


if (ROOT / "installed.txt").exists():  # put there by the Windows installer, which replaces ROOT on every update
    os.environ.setdefault("KIMFLOW_DATA", str(Path(os.environ["LOCALAPPDATA"]) / "KimFlow"))
    os.environ.setdefault("KIMFLOW_MEDIA", str(media_folder(Path.home())))

for name in ("stdout", "stderr"):  # a Windows program without a console has neither, and some packages need them
    if getattr(sys, name) is None:
        setattr(sys, name, open(os.devnull, "w", encoding="utf-8"))


def prepare_windows():
    import ctypes

    ctypes.windll.kernel32.CreateMutexW(None, False, "KimFlowIsRunning")  # the installer asks the user to close KimFlow first
    ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("KimFlow")  # its own taskbar button, not Python's


def answers(port):
    """'KimFlow', 'other' or '' for whatever is listening on this port."""
    with socket.socket() as s:
        s.settimeout(1)
        if s.connect_ex(("127.0.0.1", port)):
            return ""
    try:
        return "KimFlow" if b"<title>KimFlow" in call(port, "/")[:5000] else "other"
    except Exception:
        return "other"


def call(port, path, data=None):
    request = urllib.request.Request(f"http://127.0.0.1:{port}{path}", data, {"X-KimFlow": "1"})
    return urllib.request.build_opener(urllib.request.ProxyHandler({})).open(request, timeout=5).read()


def usable(port):
    with socket.socket() as s:
        if not WINDOWS:  # there it means "share the port"; elsewhere "ignore old connections"
            s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            s.bind(("127.0.0.1", port))
            return True
        except OSError:
            return False


def show_running(port):
    """KimFlow is already open, so bring that window to the front."""
    print(f"KimFlow is already running at http://127.0.0.1:{port}")
    if NO_WINDOW:
        return
    if WINDOWS:
        import ctypes

        ctypes.windll.user32.AllowSetForegroundWindow(-1)
    try:
        shown = b"true" in call(port, "/api/show", b"")
    except Exception:
        shown = False
    if not shown:
        webbrowser.open(f"http://127.0.0.1:{port}")


def main():
    if WINDOWS:
        prepare_windows()
    for port in range(PORT, PORT + 20):
        found = answers(port)
        if found == "KimFlow":
            return show_running(port)
        if not found and usable(port):
            break
    else:
        raise SystemExit(f"Ports {PORT} to {PORT + 19} are all in use. Restart your computer and try again.")

    address = f"http://127.0.0.1:{port}"
    from backend import db, desktop, ff

    db.con()  # creates the data folder
    log = RotatingFileHandler(db.DATA / "kimflow.log", maxBytes=1_000_000, backupCount=1, encoding="utf-8")
    log.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
    logging.basicConfig(level=logging.WARNING, handlers=[log, logging.StreamHandler()])

    server, problem = None, []

    def serve():
        nonlocal server
        try:
            import uvicorn

            server = uvicorn.Server(uvicorn.Config("backend.main:app", host="127.0.0.1", port=port, log_level="warning",
                                                   log_config=None))
            server.run()
            problem.append("The server stopped. Restart KimFlow.")
        except BaseException as e:
            logging.getLogger("kimflow").exception("The server stopped")
            problem.append(f"{type(e).__name__}: {e}")

    def wait():
        while not problem and not (server and server.started):
            time.sleep(0.05)
        return "" if server and server.started else problem[0]

    if NO_WINDOW:
        print(f"KimFlow is running at {address}", flush=True)
        return serve()
    threading.Thread(target=serve, daemon=True).start()
    try:
        desktop.run(address, wait)
    except KeyboardInterrupt:
        pass
    except SystemExit:
        ff.stop()
        raise
    ff.stop()
    logging.shutdown()
    os._exit(0)  # a running step has its own thread, which would keep KimFlow alive


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        pass
    except BaseException as e:
        if WINDOWS and not NO_WINDOW:
            from backend.desktop import tell

            tell(str(e) if isinstance(e, SystemExit) else "KimFlow stopped.\n\n" + traceback.format_exc()[-1500:])
        elif isinstance(e, SystemExit):
            print(e)
        else:
            traceback.print_exc()
        os._exit(1)
