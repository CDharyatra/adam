import numpy as np

from adam_voice.speaker import Player


def test_fill_plays_chunks_in_order_and_records_what_started():
    player = Player()
    player.play(np.ones(3, np.float32), "a")
    player.play(np.full(3, 2, np.float32), "b")
    out = np.zeros(2, np.float32)
    player.fill(out)
    assert list(out) == [1, 1] and player.started == ["a"] and not player.idle
    out = np.zeros(6, np.float32)
    player.fill(out)
    assert list(out) == [1, 2, 2, 2, 0, 0] and player.started == ["a", "b"] and player.idle


def test_flush_drops_what_has_not_played():
    player = Player()
    player.play(np.ones(100, np.float32), "a")
    player.flush()
    out = np.ones(4, np.float32)
    player.fill(out)
    assert not out.any() and player.started == [] and player.idle


def test_pause_outputs_silence_and_resume_continues():
    player = Player()
    player.play(np.ones(8, np.float32), "one")
    player.pause()
    out = np.full(4, 9.0, np.float32)
    player.fill(out)
    assert not out.any() and not player.idle
    player.resume()
    player.fill(out)
    assert out.all()


def test_flush_also_ends_a_pause():
    player = Player()
    player.pause()
    player.flush()
    player.play(np.ones(4, np.float32), "next")
    out = np.zeros(4, np.float32)
    player.fill(out)
    assert out.all()


def test_tap_receives_exactly_what_was_played():
    player, heard = Player(), []
    player.tap = lambda block: heard.append(block.copy())
    player.play(np.ones(2, np.float32), "one")
    player.fill(np.zeros(4, np.float32))
    assert heard[0].tolist() == [1, 1, 0, 0]
