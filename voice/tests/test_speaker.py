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
