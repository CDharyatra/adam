"""The few things Adam asks of Windows."""

from __future__ import annotations

import csv
import ctypes
import shutil
import subprocess
from pathlib import Path


def press(code: int) -> None:
    for flags in (0, 2):  # down, up
        ctypes.windll.user32.keybd_event(code, 0, flags, 0)


def process_names() -> list[str]:
    listing = subprocess.run(["tasklist", "/fo", "csv", "/nh"], capture_output=True, text=True,
                             errors="replace", timeout=10, creationflags=subprocess.CREATE_NO_WINDOW)
    return [row[0] for row in csv.reader(listing.stdout.splitlines()) if row]


def vscode() -> str | None:
    """Code.exe itself, so that no command shell reads the folder name."""
    found = shutil.which("code")
    exe = Path(found).parent.parent / "Code.exe" if found else None
    return str(exe) if exe and exe.exists() else None


def run(args: list[str]) -> None:
    subprocess.Popen(args, close_fds=True)
