"""Streaming speech recognition: Nemotron through sherpa-onnx."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import sherpa_onnx


class NemotronStt:
    def __init__(self, model_dir: Path, threads: int = 4):
        d = Path(model_dir)
        self._recognizer = sherpa_onnx.OnlineRecognizer.from_transducer(
            tokens=str(d / "tokens.txt"),
            encoder=str(d / "encoder.int8.onnx"),
            decoder=str(d / "decoder.int8.onnx"),
            joiner=str(d / "joiner.int8.onnx"),
            num_threads=threads,
        )
        self.start()

    def start(self) -> None:
        self._stream = self._recognizer.create_stream()
        # Without silence in front, the model drops the first word.
        self._stream.accept_waveform(16000, np.zeros(6400, np.float32))

    def feed(self, frame: np.ndarray) -> str:
        self._stream.accept_waveform(16000, frame)
        while self._recognizer.is_ready(self._stream):
            self._recognizer.decode_stream(self._stream)
        return self._recognizer.get_result(self._stream)

    def finish(self) -> str:
        # The model needs trailing audio to emit the last words of a chunk.
        text = self.feed(np.zeros(16000, np.float32))
        if not text.strip():  # a single short word needs more; only then pay for it
            self.feed(np.zeros(19200, np.float32))
        self._stream.input_finished()
        while self._recognizer.is_ready(self._stream):
            self._recognizer.decode_stream(self._stream)
        return self._recognizer.get_result(self._stream).strip()
