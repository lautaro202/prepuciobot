"""
Comando /lyrics — busca letra usando Genius vía lyricsgenius.

lyricsgenius hace scraping de la página del song porque la API oficial de
Genius no devuelve la letra, solo metadata. Es una librería bloqueante,
así que la llamada va a un thread.
"""

from __future__ import annotations

import asyncio
import os
from typing import Optional

import discord
from discord import app_commands
from discord.ext import commands

from utils.embeds import error_embed
from utils.queue import get_queue


def _search_lyrics(token: str, title: str):
    # Import perezoso para no fallar al cargar el cog si lyricsgenius no está.
    import lyricsgenius

    genius = lyricsgenius.Genius(
        token,
        verbose=False,
        remove_section_headers=True,
        timeout=10,
        retries=2,
    )
    # excluir resultados que típicamente no son canciones
    genius.excluded_terms = ["(Remix)", "(Live)"]
    try:
        return genius.search_song(title)
    except Exception as e:
        print(f"[lyrics] search_song error: {e}")
        return None


class Lyrics(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot

    @app_commands.command(name="lyrics", description="Busca la letra de una canción (Genius)")
    @app_commands.describe(cancion="Título (si se omite, usa la canción que está sonando)")
    async def lyrics(self, interaction: discord.Interaction, cancion: Optional[str] = None):
        token = os.getenv("GENIUS_TOKEN")
        if not token:
            return await interaction.response.send_message(
                embed=error_embed("`GENIUS_TOKEN` no está configurado en `.env`."),
                ephemeral=True,
            )

        title = cancion
        if not title:
            queue = get_queue(interaction.guild.id)
            if not queue.current:
                return await interaction.response.send_message(
                    embed=error_embed(
                        "No hay nada sonando. Pasá un título o reproducí una canción."
                    ),
                    ephemeral=True,
                )
            title = queue.current.title

        await interaction.response.defer()

        song = await asyncio.to_thread(_search_lyrics, token, title)
        if song is None or not song.lyrics:
            return await interaction.followup.send(
                embed=error_embed(f"No encontré letra para **{title}**.")
            )

        lyrics = song.lyrics
        # Discord limita description a 4096 chars
        if len(lyrics) > 4000:
            lyrics = lyrics[:4000] + "\n…(truncado)"

        embed = discord.Embed(
            color=0xFFFF64,
            title=song.title or title,
            description=lyrics,
        )
        if getattr(song, "url", None):
            embed.url = song.url
        if getattr(song, "song_art_image_thumbnail_url", None):
            embed.set_thumbnail(url=song.song_art_image_thumbnail_url)
        if getattr(song, "artist", None):
            embed.set_author(name=song.artist)

        await interaction.followup.send(embed=embed)


async def setup(bot: commands.Bot):
    await bot.add_cog(Lyrics(bot))
