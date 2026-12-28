"""Files only this Windows user account can read (Windows Data Protection)."""

from __future__ import annotations

import ctypes
import json
import os
from ctypes import wintypes
from pathlib import Path


class _Blob(ctypes.Structure):
    _fields_ = [("size", wintypes.DWORD), ("data", ctypes.POINTER(ctypes.c_char))]


def _crypt(function, data: bytes) -> bytes:
    buffer = ctypes.create_string_buffer(data, len(data))
    given = _Blob(len(data), ctypes.cast(buffer, ctypes.POINTER(ctypes.c_char)))
    made = _Blob()
    if not function(ctypes.byref(given), None, None, None, None, 0, ctypes.byref(made)):
        raise OSError("Windows could not encrypt or decrypt")
    try:
        return ctypes.string_at(made.data, made.size)
    finally:
        ctypes.windll.kernel32.LocalFree(made.data)


def protect(data: bytes) -> bytes:
    return _crypt(ctypes.windll.crypt32.CryptProtectData, data)


def unprotect(data: bytes) -> bytes:
    return _crypt(ctypes.windll.crypt32.CryptUnprotectData, data)


def write(path: Path, value) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    draft = path.with_suffix(f".{os.getpid()}.tmp")
    draft.write_bytes(protect(json.dumps(value, ensure_ascii=False).encode()))
    try:
        draft.replace(path)
    except OSError:  # the other process is reading it this instant
        draft.unlink(missing_ok=True)


def read(path: Path):
    try:
        return json.loads(unprotect(path.read_bytes()))
    except (OSError, ValueError):
        return None
