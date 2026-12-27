"""sherpa-onnx keyword spotter, for "Hey Adam" and for "stop".

It only listens for the words in its keywords file, which also suits single
short words that the dictation model often returns nothing for.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import sherpa_onnx


class KeywordSpotter:
    def __init__(self, model_dir: Path, keywords: Path):
        d = Path(model_dir)
        parts = {name: str(d / f"{name}-epoch-12-avg-2-chunk-16-left-64.int8.onnx")
                 for name in ("encoder", "decoder", "joiner")}
        self._spotter = sherpa_onnx.KeywordSpotter(
            tokens=str(d / "tokens.txt"), keywords_file=str(keywords), num_threads=1, **parts)
        self.reset()

    def reset(self) -> None:
        self._stream = self._spotter.create_stream()

    def feed(self, frame: np.ndarray) -> bool:
        self._stream.accept_waveform(16000, frame)
        found = False
        while self._spotter.is_ready(self._stream):
            self._spotter.decode_stream(self._stream)
            found = bool(self._spotter.get_result(self._stream)) or found
        if found:
            self.reset()
        return found
