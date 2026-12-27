import numpy as np

from adam_voice.turns import End, Start, TurnDetector, TurnSettings

FRAME = np.zeros(512, np.float32)  # 32 ms


def run(detector, pattern):
    """pattern: list of (speech probability, frame count); returns (frame index, event)."""
    events, i = [], 0
    for probability, count in pattern:
        for _ in range(count):
            if event := detector.feed(FRAME, probability):
                events.append((i, event))
            i += 1
    return events


def detector(*answers, **settings):
    calls = []

    def turn_probability(audio):
        calls.append(len(audio))
        return answers[min(len(calls) - 1, len(answers) - 1)] if answers else 1.0

    d = TurnDetector(turn_probability, TurnSettings(**settings))
    d.calls = calls
    return d


def kinds(events):
    return [type(e).__name__ for _, e in events]


def test_short_noise_burst_does_not_start_a_turn():
    assert run(detector(), [(0.9, 2), (0.0, 30)]) == []


def test_start_includes_preroll_before_speech():
    [(_, start)] = run(detector(), [(0.0, 20), (0.9, 3)])
    assert isinstance(start, Start)
    assert len(start.audio) == (10 + 3) * 512  # 320 ms pre-roll plus the onset


def test_complete_turn_ends_after_200ms_of_silence():
    events = run(detector(0.9), [(0.9, 20), (0.0, 20)])
    assert kinds(events) == ["Start", "End"]
    index, end = events[1]
    assert end.reason == "complete" and index == 20 + 7 - 1  # 7 frames = 224 ms


def test_incomplete_turn_survives_a_pause_and_is_asked_again():
    d = detector(0.1, 0.9)
    events = run(d, [(0.9, 20), (0.0, 30), (0.9, 20), (0.0, 20)])
    assert kinds(events) == ["Start", "End"]
    assert events[1][0] > 70 and len(d.calls) == 2


def test_incomplete_turn_ends_after_two_seconds_of_silence():
    events = run(detector(0.1), [(0.9, 20), (0.0, 80)])
    index, end = events[1]
    assert end.reason == "timeout" and index == 20 + 63 - 1  # 63 frames = 2.016 s


def test_middle_probability_keeps_speech_going_but_cannot_start_it():
    assert run(detector(), [(0.4, 30)]) == []
    assert kinds(run(detector(), [(0.9, 5), (0.4, 30)])) == ["Start"]


def test_endless_speech_hits_the_cap_and_detector_recovers():
    d = detector(max_turn_s=1.0)
    events = run(d, [(0.9, 40)])
    assert kinds(events)[:2] == ["Start", "End"] and events[1][1].reason == "max"
    assert kinds(run(d, [(0.0, 40), (0.9, 5), (0.0, 20)]))[-1] == "End"


def test_unfinished_verdict_is_reconsidered_after_one_second():
    d = detector(0.1, 0.9)
    index, end = run(d, [(0.9, 20), (0.0, 80)])[1]
    assert end.reason == "complete" and index == 20 + 32 - 1 and len(d.calls) == 2  # 1.02 s


def test_barging_needs_longer_speech_to_start_a_turn():
    d = detector(barge_onset_frames=8)
    d.barging = True
    assert run(d, [(0.9, 7), (0.0, 5)]) == []
    assert kinds(run(d, [(0.9, 8)])) == ["Start"]


def test_without_speaker_echo_a_quick_word_is_enough_to_barge_in():
    d = detector(barge_onset_frames=8)
    d.barging, d.echo = True, False
    assert kinds(run(d, [(0.9, 6)])) == ["Start"]  # a 192 ms "stop"
