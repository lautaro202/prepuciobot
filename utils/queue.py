"""
Cola de reproducción por servidor. Una instancia de MusicQueue por guild,
manejada vía el dict global `_queues` (clave: guild_id).
"""

from __future__ import annotations

from typing import List, Optional

import discord

from .player import Track


class MusicQueue:
    def __init__(self, guild_id: int):
        self.guild_id: int = guild_id
        self.tracks: List[Track] = []          # próximas a reproducir
        self.current: Optional[Track] = None   # la que está sonando
        self.loop: bool = False                # loop de la actual
        self.volume: int = 100                 # 0-100
        self.voice_client: Optional[discord.VoiceClient] = None
        self.text_channel: Optional[discord.abc.Messageable] = None
        self.started_at: Optional[float] = None  # time.time() del start actual
        self.paused: bool = False
        self.inactivity_task: Optional["asyncio.Task"] = None

    def add(self, track: Track) -> None:
        self.tracks.append(track)

    def clear(self) -> None:
        self.tracks = []

    def toggle_loop(self) -> bool:
        self.loop = not self.loop
        return self.loop

    def set_volume(self, vol: int) -> int:
        self.volume = max(0, min(100, vol))
        return self.volume

    def is_empty(self) -> bool:
        return not self.tracks and self.current is None


_queues: dict[int, MusicQueue] = {}


def get_queue(guild_id: int) -> MusicQueue:
    if guild_id not in _queues:
        _queues[guild_id] = MusicQueue(guild_id)
    return _queues[guild_id]


def delete_queue(guild_id: int) -> None:
    _queues.pop(guild_id, None)
