"""Starts KimFlow and opens it in the browser."""
import os
import threading
import webbrowser

import uvicorn

PORT = int(os.environ.get("KIMFLOW_PORT", 8765))

if __name__ == "__main__":
    address = f"http://127.0.0.1:{PORT}"
    print(f"\n  KimFlow is running at {address}\n  Keep this window open. Press Ctrl+C to stop.\n")
    if not os.environ.get("KIMFLOW_NO_BROWSER"):
        threading.Timer(1.5, webbrowser.open, [address]).start()
    uvicorn.run("backend.main:app", host="127.0.0.1", port=PORT, log_level="warning")
