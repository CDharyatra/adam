"""Silero VAD (ONNX): speech probability for each 512-sample frame."""

from __future__ import annotations

from pathlib import Path

import sherpa_onnx  # noqa: F401  (loaded first so both use one onnxruntime)
import numpy as np
import onnxruntime as ort

FRAME = 512
_CONTEXT = 64


class SileroVad:
    def __init__(self, model: Path):
        options = ort.SessionOptions()
        options.intra_op_num_threads = 1
        self._session = ort.InferenceSession(str(model), options, providers=["CPUExecutionProvider"])
        self._inputs = {i.name for i in self._session.get_inputs()}
        self.reset()

    def reset(self) -> None:
        self._state = np.zeros((2, 1, 128), np.float32)
        self._h = np.zeros((2, 1, 64), np.float32)
        self._c = np.zeros((2, 1, 64), np.float32)
        self._context = np.zeros(_CONTEXT, np.float32)

    def feed(self, frame: np.ndarray) -> float:
        if "state" in self._inputs:  # v5 layout: 64 samples of context + frame
            x = np.concatenate([self._context, frame])[None].astype(np.float32)
            self._context = frame[-_CONTEXT:]
            out, self._state = self._session.run(
                None, {"input": x, "state": self._state, "sr": np.array(16000, np.int64)})
        else:  # v4 layout, which the sherpa-onnx release file uses
            feed = {"x": frame[None].astype(np.float32), "h": self._h, "c": self._c}
            out, self._h, self._c = self._session.run(None, feed)
        return float(np.squeeze(out))
