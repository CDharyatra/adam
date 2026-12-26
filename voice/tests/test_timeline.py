from adam_voice.timeline import Timeline


def test_spans_are_between_consecutive_marks():
    ticks = iter([1.0, 1.25, 2.0])
    timeline = Timeline(clock=lambda: next(ticks))
    for name in ("speech_end", "stt", "llm"):
        timeline.mark(name)
    assert timeline.spans() == {"stt": 250.0, "llm": 750.0}
