import numpy as np
import pytest

from adam_voice.mic import MicError, Microphone, frames_from


def test_blocks_of_any_size_become_512_sample_frames():
    blocks = [np.full(300, 1, np.float32), np.full(800, 2, np.float32), np.full(436, 3, np.float32)]
    frames = list(frames_from(blocks))
    assert [len(f) for f in frames] == [512, 512, 512]
    assert np.array_equal(np.concatenate(frames), np.concatenate(blocks))


def test_unknown_device_gives_a_plain_message():
    with pytest.raises(MicError, match="microphone"):
        with Microphone(device=9999):
            pass
