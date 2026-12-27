from adam_voice.keys import Hotkey


def test_hotkey_fires_once_per_press_of_the_whole_combination():
    down = set()
    key = Hotkey("ctrl+alt+a", is_down=down.__contains__)
    down.update({0x11, 0x12})
    assert not key.pressed()
    down.add(ord("A"))
    assert key.pressed() and not key.pressed()
    down.clear()
    assert not key.pressed()
    down.update({0x11, 0x12, ord("A")})
    assert key.pressed()
