"""Finding what is open and putting it in front, on a pretend desktop."""

import pytest

from adam_voice import screen
from adam_voice.screen import Tab, Window

YOUTUBE = {"open": "https://www.youtube.com", "site": "YouTube"}
NOTEPAD = {"open": "notepad.exe", "process": "Notepad.exe"}


class Desk:
    """Windows, their tabs, what is running, and whether Windows lets us take the front."""

    def __init__(self, windows=(), tabs=None, running=(), allow=True):
        self.open, self.tab_names = list(windows), dict(tabs or {})
        self.running, self.allow = list(running), allow
        self.front, self.selected = 0, []

    def windows(self):
        return list(self.open)

    def tabs(self, handle):
        names = self.tab_names.get(handle)
        return None if names is None else [
            Tab(n, lambda n=n: self.selected.append(n)) for n in names]

    def processes(self):
        return self.running + [w.process for w in self.open]

    def focus(self, handle):
        if self.allow:
            self.front = handle
        return self.allow


def edge(handle=1, title="News - Personal - Microsoft Edge", **more):
    return Window(handle, title, "msedge.exe", **more)


@pytest.mark.parametrize("tab", ["YouTube", "(3) Lofi beats - YouTube", "YouTube - Audio playing",
                                 "A song - YouTube - Memory usage - 120 MB"])
def test_a_youtube_tab_is_recognised_and_selected(tab):
    desk = Desk([edge()], {1: ["News", tab]})
    assert screen.bring(YOUTUBE, desk) == "front"
    assert desk.selected == [tab] and desk.front == 1


@pytest.mark.parametrize("tab", ["youtube - Search", "How YouTube works - Wikipedia"])
def test_a_page_that_only_mentions_the_site_is_not_it(tab):
    desk = Desk([edge()], {1: [tab]})
    assert screen.bring(YOUTUBE, desk) is None


def test_windows_refusing_is_reported_not_hidden():
    desk = Desk([Window(2, "Untitled - Notepad", "Notepad.exe")], allow=False)
    assert screen.bring(NOTEPAD, desk) == "behind"


def test_another_window_that_names_the_app_is_not_the_app():
    desk = Desk([edge(title="Notepad - Search - Microsoft Edge")], {1: ["Notepad - Search"]})
    assert screen.bring(NOTEPAD, desk) is None


def test_a_minimised_browser_is_brought_back_before_deciding_the_tab_is_not_there():
    class Hidden(Desk):
        def tabs(self, handle):
            return super().tabs(handle) if handle == self.front else None

    desk = Hidden([edge(minimised=True)], {1: ["News", "YouTube"]})
    assert screen.bring(YOUTUBE, desk) == "front" and desk.selected == ["YouTube"]
