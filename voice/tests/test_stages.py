import wave

import numpy as np
import pytest

from adam_voice.audio import read_wav, resample
from adam_voice.config import MissingModel, load_config
from adam_voice.setup import ROOT


def test_read_wav_resamples_to_16k_mono(tmp_path):
    path = tmp_path / "a.wav"
    with wave.open(str(path), "wb") as w:
        w.setnchannels(2), w.setsampwidth(2), w.setframerate(8000)
        w.writeframes(np.full(16000, 16384, np.int16).tobytes())  # 1 s stereo
    audio = read_wav(path)
    assert audio.dtype == np.float32 and audio.shape == (16000,)
    assert audio[100] == pytest.approx(0.5)


config = load_config(ROOT / "config.toml")
have_models = (config.models_dir / "tts" / "kokoro-v1.0.onnx").is_file() and (
    config.models_dir / "stt" / "encoder.int8.onnx").is_file()
models = pytest.mark.skipif(not have_models, reason="models not downloaded")


@pytest.fixture(scope="module")
def speech():
    return read_wav(config.models_dir / "stt" / "test_wavs" / "0.wav")


def transcribe(stt, audio):
    stt.start()
    for i in range(0, len(audio), 512):
        stt.feed(audio[i:i + 512])
    return stt.finish()


@pytest.fixture(scope="module")
def stt():
    from adam_voice.stages.stt import NemotronStt
    return NemotronStt(config.require(config["stt"]["dir"])[0])


@models
def test_vad_separates_speech_from_silence(speech):
    from adam_voice.stages.vad import SileroVad
    vad = SileroVad(config.require(config["vad"]["model"])[0])
    frames = lambda a: [vad.feed(a[i:i + 512]) for i in range(0, len(a) - 511, 512)]
    assert max(frames(np.zeros(16000, np.float32))) < 0.1
    vad.reset()
    assert max(frames(speech)) > 0.5


@models
def test_smart_turn_returns_a_probability(speech):
    from adam_voice.stages.turn import SmartTurn
    turn = SmartTurn(config.require(config["turn"]["model"])[0])
    assert 0.0 <= turn.probability(speech) <= 1.0


@models
def test_stt_transcribes_speech(stt, speech):
    assert len(transcribe(stt, speech).split()) > 3


@models
def test_tts_output_is_understood_by_stt(stt):
    from adam_voice.audio import resample
    from adam_voice.stages.tts import KokoroTts
    model, voices = config.require(config["tts"]["model"], config["tts"]["voices"])
    samples, rate = KokoroTts(model, voices, config["tts"]["voice"]).synthesize(
        "The answer to your question is seven.")
    assert len(samples) / rate > 0.5
    text = transcribe(stt, resample(samples, rate)).lower()
    assert "seven" in text or "7" in text


@models
@pytest.mark.parametrize("phrase, first", [("Who wrote Romeo and Juliet?", "who"), ("Open Spotify.", "open"),
                                           ("What time is it?", "what")])
def test_first_word_survives_speech_that_starts_at_once(stt, phrase, first):
    from adam_voice.audio import resample
    from adam_voice.stages.tts import KokoroTts
    model, voices = config.require(config["tts"]["model"], config["tts"]["voices"])
    audio = resample(*KokoroTts(model, voices, config["tts"]["voice"]).synthesize(phrase))
    audio = audio[np.flatnonzero(np.abs(audio) > 0.01)[0]:]  # no leading silence
    assert transcribe(stt, audio).lower().startswith(first)


def test_a_single_short_word_is_not_lost():
    from adam_voice.stages.stt import NemotronStt
    from adam_voice.stages.tts import KokoroTts

    config = load_config(ROOT / "config.toml")
    tts_cfg = config["tts"]
    try:
        stt_dir, model, voices = config.require(
            config["stt"]["dir"], tts_cfg["model"], tts_cfg["voices"])
    except MissingModel:
        pytest.skip("models not downloaded")
    tts, stt = KokoroTts(model, voices, "af_bella"), NemotronStt(stt_dir, 4)
    for word in ("No.", "Wait."):
        samples, rate = tts.synthesize(word)
        stt.start()
        stt.feed(resample(samples, rate, 16000))
        assert stt.finish(), word


@pytest.fixture(scope="module")
def spotter():
    from adam_voice.stages.kws import KeywordSpotter
    return KeywordSpotter(config.require(config["kws"]["dir"])[0], ROOT / "keywords_stop.txt")


@pytest.fixture(scope="module")
def tts():
    from adam_voice.stages.tts import KokoroTts
    cfg = config["tts"]
    return KokoroTts(*config.require(cfg["model"], cfg["voices"]), cfg["voice"])


@models
def test_stop_is_spotted_in_a_fast_quiet_word_and_not_in_other_speech(spotter, tts):
    def fires(text, speed=1.0, volume=1.0):
        spotter.reset()
        audio, rate = tts._kokoro.create(text, voice="am_michael", speed=speed, lang="en-us")
        audio = volume * np.interp(np.arange(0, len(audio), rate / 16000), np.arange(len(audio)), audio)
        audio = np.concatenate([np.zeros(16000), audio, np.zeros(16000)]).astype(np.float32)
        return any([spotter.feed(audio[i:i + 512]) for i in range(0, len(audio) - 511, 512)])

    assert fires("Stop.") and fires("Stop.", speed=1.3, volume=0.1)
    assert not fires("Tell me about Tokyo and its trains.")


@models
def test_wake_phrase_is_spotted(tts):
    from adam_voice.stages.kws import KeywordSpotter
    wake = KeywordSpotter(config.require(config["kws"]["dir"])[0], ROOT / "keywords_wake.txt")

    def fires(text):
        wake.reset()
        audio, rate = tts._kokoro.create(text, voice="am_michael", speed=1.0, lang="en-us")
        audio = np.interp(np.arange(0, len(audio), rate / 16000), np.arange(len(audio)), audio)
        audio = np.concatenate([np.zeros(16000), audio, np.zeros(16000)]).astype(np.float32)
        return any([wake.feed(audio[i:i + 512]) for i in range(0, len(audio) - 511, 512)])

    assert fires("Hey Adam, what time is it?")
    assert not fires("I had them over yesterday.")
