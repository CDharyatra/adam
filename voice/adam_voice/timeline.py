from __future__ import annotations

import time


class Timeline:
    """Named instants within one turn; spans() gives the ms between neighbours."""

    def __init__(self, clock=time.perf_counter):
        self._clock = clock
        self._marks: list[tuple[str, float]] = []

    def mark(self, name: str) -> None:
        self._marks.append((name, self._clock()))

    def spans(self) -> dict[str, float]:
        return {name: round((t - previous) * 1000, 3)
                for (_, previous), (name, t) in zip(self._marks, self._marks[1:])}
