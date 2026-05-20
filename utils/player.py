"""
Extracción de audio de YouTube vía yt-dlp y configuración de ffmpeg.

yt-dlp es bloqueante (usa requests síncronos), así que cada llamada va a un
executor para no bloquear el event loop del bot.
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
from typing import Optional

import yt_dlp

# Binario de ffmpeg embebido — evita que el usuario lo tenga que instalar aparte.
try:
    import imageio_ffmpeg
    FFMPEG_BIN = imageio_ffmpeg.get_ffmpeg_exe()
except ImportError:
    FFMPEG_BIN = "ffmpeg"

YDL_OPTS = {
    "format": "bestaudio/best",
    "noplaylist": True,
    "quiet": True,
    "no_warnings": True,
    # ytsearch1 = devuelve solo el primer resultado cuando el input no es URL
    "default_search": "ytsearch1",
    "skip_download": True,
    "extract_flat": False,
    "source_address": "0.0.0.0",
}

FFMPEG_OPTS = {
    # -reconnect: tolera cortes de red mientras streamea
    "before_options": "-reconnect 1 -reconnect_streamed 1 -reconnect_delay_max 5",
    # -vn: ignorar el track de video, solo audio
    "options": "-vn",
}


@dataclass
class Track:
    title: str
    url: str               # URL del video en YouTube (la que el usuario ve)
    duration: int          # segundos
    duration_str: str      # formato HH:MM:SS o MM:SS
    thumbnail: Optional[str]
    requested_by: int = 0  # user id de quien lo pidió


def format_duration(sec) -> str:
    if not sec or sec < 0:
        return "00:00"
    sec = int(sec)
    s = sec % 60
    m = (sec // 60) % 60
    h = sec // 3600
    if h:
        return f"{h}:{m:02d}:{s:02d}"
    return f"{m:02d}:{s:02d}"


def _extract_info(query: str) -> Optional[dict]:
    """Llamada bloqueante a yt-dlp. Llamar desde un executor."""
    with yt_dlp.YoutubeDL(YDL_OPTS) as ydl:
        info = ydl.extract_info(query, download=False)
        if info is None:
            return None
        # default_search=ytsearch1 envuelve el resultado en entries[]
        if "entries" in info:
            entries = info["entries"]
            if not entries:
                return None
            info = entries[0]
        return info


async def search_youtube(query: str) -> Optional[Track]:
    """Resuelve una URL o búsqueda por texto a un Track. None si no encontró nada."""
    loop = asyncio.get_running_loop()
    info = await loop.run_in_executor(None, _extract_info, query)
    if not info:
        return None

    duration = info.get("duration") or 0
    return Track(
        title=info.get("title", "Sin título"),
        url=info.get("webpage_url") or info.get("original_url") or query,
        duration=duration,
        duration_str=format_duration(duration),
        thumbnail=info.get("thumbnail"),
    )


async def get_stream_url(track_url: str) -> str:
    """
    Re-extrae para obtener una URL de stream fresca. Las URLs de googlevideo
    expiran a las pocas horas, así que conviene resolverlas justo antes de
    reproducir, no al momento de encolar.
    """
    loop = asyncio.get_running_loop()
    info = await loop.run_in_executor(None, _extract_info, track_url)
    if not info or "url" not in info:
        raise RuntimeError("No pude extraer la URL de stream.")
    return info["url"]
