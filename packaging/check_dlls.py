"""A fresh Windows has no Microsoft C++ files, so the app must load the copies that it brings along."""
import ctypes
import sys
from pathlib import Path

import av  # noqa: F401
import azure.cognitiveservices.speech  # noqa: F401
import ctranslate2  # noqa: F401
import faster_whisper  # noqa: F401
import onnxruntime  # noqa: F401

kernel, home, bad = ctypes.WinDLL("kernel32"), Path(sys.executable).parent, []
kernel.GetModuleHandleW.restype = ctypes.c_void_p
for name in ("vcruntime140.dll", "vcruntime140_1.dll", "msvcp140.dll", "msvcp140_1.dll"):
    handle = kernel.GetModuleHandleW(name)
    if not handle:
        print(name, "is not used")
        continue
    path = ctypes.create_unicode_buffer(1000)
    kernel.GetModuleFileNameW(ctypes.c_void_p(handle), path, 1000)
    print(name, "->", path.value)
    if home not in Path(path.value).parents:
        bad.append(name)
sys.exit(f"Loaded from outside the app: {bad}" if bad else 0)
