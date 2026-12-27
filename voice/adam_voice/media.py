"""What the laptop is playing, through Windows' own media controls (no key presses needed)."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
from datetime import datetime, timezone


@dataclass(frozen=True)
class Playing:
    app: str
    title: str
    artist: str
    playing: bool
    position: float  # seconds


def _name(source: str) -> str:
    for part, name in (("msedge", "Edge"), ("chrome", "Chrome"), ("spotify", "Spotify"),
                       ("firefox", "Firefox"), ("zune", "Media Player")):
        if part in source.lower():
            return name
    return source.split("!")[0].split(".")[0]


class WindowsSpeaker:
    """The laptop's mute switch, read and set rather than toggled."""

    def _volume(self):
        import comtypes
        from pycaw.pycaw import AudioUtilities
        comtypes.CoInitialize()  # each thread that asks needs this
        return AudioUtilities.GetSpeakers().EndpointVolume

    def muted(self) -> bool:
        return bool(self._volume().GetMute())

    def set(self, muted: bool) -> None:
        self._volume().SetMute(int(muted), None)


class WindowsMedia:
    async def _session(self):
        from winrt.windows.media.control import (
            GlobalSystemMediaTransportControlsSessionManager as Manager)
        manager = await Manager.request_async()
        sessions = list(manager.get_sessions())
        playing = [s for s in sessions if int(s.get_playback_info().playback_status) == 4]
        current = manager.get_current_session()
        if playing and (current is None or int(current.get_playback_info().playback_status) != 4):
            return playing[0]  # the one making sound is the one meant
        return current

    async def _now(self) -> Playing | None:
        session = await self._session()
        if session is None:
            return None
        try:
            media = await session.try_get_media_properties_async()
            title, artist = media.title, media.artist
        except OSError:  # just started: the session is there before its details are
            title, artist = "", ""
        playing = int(session.get_playback_info().playback_status) == 4
        line = session.get_timeline_properties()
        position = line.position.total_seconds()
        if playing and line.last_updated_time.year > 2000:  # reported once, then it moves on
            position += (datetime.now(timezone.utc) - line.last_updated_time).total_seconds()
        return Playing(_name(session.source_app_user_model_id), title, artist,
                       playing, position)

    async def _send(self, command: str, seconds: int) -> bool:
        session = await self._session()
        if session is None:
            return False
        if command == "seek":
            now = await self._now()
            target = max(now.position + seconds, 0.0)
            return await session.try_change_playback_position_async(int(target * 10_000_000))
        return await {"play": session.try_play_async, "pause": session.try_pause_async,
                      "next": session.try_skip_next_async,
                      "previous": session.try_skip_previous_async}[command]()

    def now(self) -> Playing | None:
        return asyncio.run(self._now())

    def send(self, command: str, seconds: int = 0) -> bool:
        return asyncio.run(self._send(command, seconds))
