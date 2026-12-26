"""Smart Turn v3.2: probability that the speaker has finished their turn."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import onnxruntime as ort

from ._whisper_features import compute_whisper_log_mel_features

_SAMPLES = 8 * 16000


class SmartTurn:
    def __init__(self, model: Path):
        options = ort.SessionOptions()
        options.intra_op_num_threads = 1
        self._session = ort.InferenceSession(str(model), options, providers=["CPUExecutionProvider"])

    def probability(self, audio: np.ndarray) -> float:
        audio = audio[-_SAMPLES:]
        audio = np.pad(audio, (_SAMPLES - len(audio), 0))  # pad at the start
        features = compute_whisper_log_mel_features(audio, do_normalize=True)
        return float(self._session.run(None, {"input_features": features[None]})[0][0].item())
