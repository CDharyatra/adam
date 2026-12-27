"""The apps installed on this laptop, from the Start menu."""

from __future__ import annotations

import functools
import re
import subprocess

_MAKERS = ("microsoft ", "google ", "windows ")


@functools.lru_cache(maxsize=1)
def installed() -> tuple[tuple[str, str], ...]:
    """(name, id) pairs. Read once: it takes about a second."""
    out = subprocess.run(
        ["powershell", "-NoProfile", "-Command",
         "[Console]::OutputEncoding=[Text.Encoding]::UTF8; "
         "Get-StartApps | ForEach-Object { $_.Name + \"`t\" + $_.AppID }"],
        capture_output=True, encoding="utf-8", errors="replace", timeout=30).stdout
    return tuple(tuple(line.split("\t", 1)) for line in out.splitlines() if "\t" in line)


def match(name: str, apps) -> list[tuple[str, str]]:
    """The apps a spoken name could mean: exact, then without the maker, then as whole words."""
    name = name.lower().strip()

    def bare(label: str) -> str:
        label = label.lower()
        return next((label[len(m):] for m in _MAKERS if label.startswith(m)), label)

    for test in (lambda label: label.lower() == name, lambda label: bare(label) == name,
                 lambda label: re.search(rf"\b{re.escape(name)}\b", label.lower())):
        if found := [app for app in apps if test(app[0])]:
            return found
    return []
