"""The real desktop: windows, browser tabs and taking the front. No settings are changed."""

from __future__ import annotations

import ctypes
import time
from ctypes import wintypes
from pathlib import Path

from .screen import BROWSERS, Tab, Window

_user32 = ctypes.windll.user32
_user32.GetForegroundWindow.restype = wintypes.HWND
_TAB_ITEM, _DOCUMENT = 50019, 50030  # UI Automation control types
_SELECTION_ITEM = 10010


def _process(handle) -> str:
    pid = wintypes.DWORD()
    _user32.GetWindowThreadProcessId(handle, ctypes.byref(pid))
    kernel = ctypes.windll.kernel32
    kernel.OpenProcess.restype = wintypes.HANDLE
    process = kernel.OpenProcess(0x1000, False, pid.value)  # query limited information
    if not process:
        return ""
    try:
        path, size = ctypes.create_unicode_buffer(1024), wintypes.DWORD(1024)
        ok = kernel.QueryFullProcessImageNameW(
            wintypes.HANDLE(process), 0, path, ctypes.byref(size))
        return Path(path.value).name if ok else ""
    finally:
        kernel.CloseHandle(wintypes.HANDLE(process))


def windows() -> list[Window]:
    """Visible, titled windows, front to back. Hidden (cloaked) ones are not open to the user."""
    found = []

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def collect(handle, _):
        length = _user32.GetWindowTextLengthW(handle)
        if _user32.IsWindowVisible(handle) and length:
            cloaked = wintypes.DWORD()
            ctypes.windll.dwmapi.DwmGetWindowAttribute(
                wintypes.HWND(handle), 14, ctypes.byref(cloaked), ctypes.sizeof(cloaked))
            if not cloaked.value:
                title = ctypes.create_unicode_buffer(length + 1)
                _user32.GetWindowTextW(handle, title, length + 1)
                found.append(Window(handle, title.value.replace("\u200b", ""), _process(handle),
                                    bool(_user32.IsIconic(handle))))
        return True

    _user32.EnumWindows(collect, 0)
    return found


def tabs(handle: int) -> list[Tab] | None:
    """The window's tabs from its own toolbar, never from page content. None if unreadable."""
    try:
        import comtypes
        import comtypes.client
        comtypes.CoInitialize()  # each server thread needs its own
        comtypes.client.GetModule("UIAutomationCore.dll")
        from comtypes.gen import UIAutomationClient as uia
        auto = comtypes.client.CreateObject(uia.CUIAutomation, interface=uia.IUIAutomation)
        walker, found = auto.ControlViewWalker, []

        def select(element):
            element.GetCurrentPattern(_SELECTION_ITEM).QueryInterface(
                uia.IUIAutomationSelectionItemPattern).Select()

        def walk(element, depth):
            child = walker.GetFirstChildElement(element)
            while child:
                kind = child.CurrentControlType
                if kind == _TAB_ITEM:
                    found.append(Tab(child.CurrentName, lambda c=child: select(c)))
                elif kind != _DOCUMENT and depth < 12:
                    walk(child, depth + 1)
                child = walker.GetNextSiblingElement(child)

        walk(auto.ElementFromHandle(handle), 0)
        return found or None
    except Exception as e:  # accessibility can fail in many ways
        print(f"\n  could not read tabs: {e}")
        return None


def _is_front(handle: int, wait: float = 0.6) -> bool:
    deadline = time.monotonic() + wait
    while _user32.GetForegroundWindow() != handle:
        if time.monotonic() >= deadline:
            return False
        time.sleep(0.05)
    return True


def focus(handle: int) -> bool:
    """Restore and bring forward, then check it really is in front."""
    if _user32.IsIconic(handle):
        _user32.ShowWindow(handle, 9)  # restore
    _user32.SetForegroundWindow(handle)
    if _is_front(handle, 0.2):
        return True
    # Windows lets the process that sent the last input take the front: send a key that does nothing
    for flags in (0, 2):
        _user32.keybd_event(0xE8, 0, flags, 0)
    _user32.SetForegroundWindow(handle)
    if _is_front(handle, 0.3):
        return True
    ours = ctypes.windll.kernel32.GetCurrentThreadId()
    theirs = _user32.GetWindowThreadProcessId(_user32.GetForegroundWindow(), None)
    _user32.AttachThreadInput(ours, theirs, True)
    try:
        _user32.BringWindowToTop(handle)
        _user32.SetForegroundWindow(handle)
    finally:
        _user32.AttachThreadInput(ours, theirs, False)
    return _is_front(handle)
