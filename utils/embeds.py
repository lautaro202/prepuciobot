"""
Helpers para construir embeds visualmente consistentes.
"""

from __future__ import annotations

import time
from typing import Optional

import discord

from .player import Track, format_duration

COLOR = 0x5865F2        # azul Discord
COLOR_OK = 0x57F287     # verde para confirmaciones
COLOR_ERR = 0xED4245    # rojo para errores
COLOR_NP = 0xFEE75C     # amarillo para "now playing"


def progress_bar(current: float, total: float, size: int = 20) -> str:
    if not total or total <= 0:
        return "─" * size
    pct = max(0.0, min(1.0, current / total))
    pos = int(pct * size)
    return "▬" * pos + "🔘" + "▬" * max(0, size - pos - 1)


def build_track_embed(
    track: Track,
    *,
    titulo: str = "Agregada a la cola",
    requested_by: Optional[int] = None,
) -> discord.Embed:
    embed = discord.Embed(
        color=COLOR,
        title=titulo,
        description=f"[{track.title}]({track.url})",
    )
    embed.add_field(name="Duración", value=track.duration_str, inline=True)
    if requested_by:
        embed.add_field(name="Pedida por", value=f"<@{requested_by}>", inline=True)
    if track.thumbnail:
        embed.set_thumbnail(url=track.thumbnail)
    return embed


def build_now_playing_embed(track: Track, queue=None) -> discord.Embed:
    embed = discord.Embed(
        color=COLOR_NP,
        title="🎵 Reproduciendo ahora",
        description=f"[{track.title}]({track.url})",
    )
    if queue is not None and queue.started_at and track.duration:
        elapsed = time.time() - queue.started_at
        embed.add_field(
            name="Progreso",
            value=(
                f"`{format_duration(elapsed)}` "
                f"{progress_bar(elapsed, track.duration)} "
                f"`{track.duration_str}`"
            ),
            inline=False,
        )
    else:
        embed.add_field(name="Duración", value=track.duration_str, inline=True)

    if track.requested_by:
        embed.add_field(name="Pedida por", value=f"<@{track.requested_by}>", inline=True)
    if track.thumbnail:
        embed.set_thumbnail(url=track.thumbnail)
    return embed


def error_embed(msg: str) -> discord.Embed:
    return discord.Embed(color=COLOR_ERR, description=f"❌ {msg}")


def ok_embed(msg: str) -> discord.Embed:
    return discord.Embed(color=COLOR_OK, description=f"✅ {msg}")
