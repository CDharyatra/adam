"""The few things Adam asks of Windows."""

from __future__ import annotations

import csv
import ctypes
import shutil
import subprocess
from ctypes import wintypes
from pathlib import Path


def press(code: int) -> None:
    for flags in (0, 2):  # down, up
        ctypes.windll.user32.keybd_event(code, 0, flags, 0)


def window_titles() -> list[str]:
    user32, titles = ctypes.windll.user32, []

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def collect(window, _):
        if user32.IsWindowVisible(window) and (length := user32.GetWindowTextLengthW(window)):
            title = ctypes.create_unicode_buffer(length + 1)
            user32.GetWindowTextW(window, title, length + 1)
            titles.append(title.value)
        return True

    user32.EnumWindows(collect, 0)
    return titles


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
