import numpy as np
import pytest

pytest.importorskip("pywebrtc_audio")

from adam_voice.echo import EchoCanceller, needs_echo_cancel


def noise(seconds, rate, seed=0):
    return (np.random.default_rng(seed).standard_normal(int(seconds * rate)) * 0.1).astype(np.float32)


def test_returns_frames_of_the_same_length():
    canceller = EchoCanceller()
    assert len(canceller.clean(np.zeros(512, np.float32))) == 512


def test_removes_the_echo_of_what_was_played():
    far = noise(6, 24000)
    echo = np.interp(np.arange(6 * 16000) * 1.5, np.arange(len(far)), far).astype(np.float32)
    echo = 0.3 * np.concatenate([np.zeros(640, np.float32), echo])[:len(echo)]  # 40 ms later
    canceller, out = EchoCanceller(), []
    for i in range(0, len(echo) - 511, 512):
        canceller.reference(far[i * 3 // 2:(i + 512) * 3 // 2])
        out.append(canceller.clean(echo[i:i + 512]))
    last = 2 * 16000
    rms = lambda x: float(np.sqrt(np.mean(np.square(x))))
    # White noise is the hard case (about -15 dB); speech is removed far better.
    assert rms(np.concatenate(out)[-last:]) < 0.25 * rms(echo[-last:])


def test_old_reference_is_dropped_so_it_cannot_drift():
    canceller = EchoCanceller()
    canceller.reference(noise(5, 24000))
    assert canceller.buffered <= 0.5 * 16000


def test_cancellation_is_chosen_from_the_output_device():
    assert needs_echo_cancel("auto", "Speaker (Realtek(R) Audio)")
    assert not needs_echo_cancel("auto", "Speakers (Logitech G733 Gaming Headset)")
    assert not needs_echo_cancel("auto", "Headphones (WH-1000XM4)")
    assert needs_echo_cancel("on", "Headphones (WH-1000XM4)")
    assert not needs_echo_cancel("off", "Speaker (Realtek(R) Audio)")
