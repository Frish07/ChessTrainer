"""Resolve embedded native helpers in portable builds, or source-tree tools."""
from pathlib import Path
import os
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
FROZEN = bool(getattr(sys, "frozen", False))
SUFFIX = ".exe" if os.name == "nt" else ""
NO_WINDOW = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0

def helper(name):
    paths = {
        "engine": (ROOT / "bundle" / "engine" / ("enhanced" + SUFFIX),
                   ROOT / "engine" / "Chess" / "frishfish" / ".build" / ("enhanced" + SUFFIX)),
        "stats": (ROOT / "bundle" / "stats" / ("chess-stats" + SUFFIX),
                  ROOT / "tools" / "stats" / ("chess-stats" + SUFFIX)),
        "speech": (ROOT / "bundle" / "speech" / "Speech.exe",
                   ROOT / "tools" / "Speech" / "bin" / "Release" / "net8.0-windows" / "Speech.exe"),
    }
    env = {"engine": "FRISHFISH_ENGINE", "stats": "CHESS_STATS", "speech": "CHESS_SPEECH"}
    # Portable builds always use their embedded tools by default, independent of CWD/PATH.
    if os.environ.get(env[name]):
        return Path(os.environ[env[name]]).expanduser().resolve()
    for path in paths[name]:
        if path.is_file():
            return path
    return None

def run_helper(path, args=(), **kwargs):
    return subprocess.run([str(path), *args], cwd=path.parent, creationflags=NO_WINDOW, **kwargs)
