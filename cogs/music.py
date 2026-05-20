"""
Cog principal con todos los comandos de música.

Notas:
- discord.py llama al callback `after=` de voice_client.play() desde un thread
  separado, así que para schedule de nuevas coroutinas usamos
  `asyncio.run_coroutine_threadsafe`.
- Las URLs de stream de YouTube expiran rápido, por eso re-extraemos la URL
  fresca justo antes de cada reproducción (get_stream_url).
"""

from __future__ import annotations

import asyncio
import time
import traceback
from typing import Optional

import discord
from discord import app_commands
from discord.ext import commands

from utils.embeds import (
    build_now_playing_embed,
    build_track_embed,
    error_embed,
    format_duration,
    ok_embed,
)
from utils.player import (
    FFMPEG_BIN,
    FFMPEG_OPTS,
    Track,
    get_stream_url,
    search_youtube,
)
from utils.queue import delete_queue, get_queue

INACTIVITY_SEC = 120  # 2 minutos sin reproducir => abandonar el canal


class Music(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot

    # ------------------------------------------------------------------ helpers

    def cancel_inactivity(self, queue) -> None:
        if queue.inactivity_task and not queue.inactivity_task.done():
            queue.inactivity_task.cancel()
            queue.inactivity_task = None

    def schedule_inactivity(self, queue) -> None:
        self.cancel_inactivity(queue)
        queue.inactivity_task = asyncio.create_task(self._inactivity_disconnect(queue))

    async def _inactivity_disconnect(self, queue) -> None:
        try:
            await asyncio.sleep(INACTIVITY_SEC)
        except asyncio.CancelledError:
            return
        if queue.voice_client and queue.voice_client.is_connected():
            try:
                await queue.voice_client.disconnect()
            except Exception:
                pass
        delete_queue(queue.guild_id)

    async def play_next(self, guild_id: int, announce: bool = True) -> None:
        """
        Decide qué reproducir a continuación y lo arranca.
        Si loop está activo, vuelve a poner la misma. Si no, saca la siguiente
        de la cola. Si no hay nada más, programa el timeout de inactividad.
        """
        queue = get_queue(guild_id)
        if queue.voice_client is None or not queue.voice_client.is_connected():
            return

        if queue.loop and queue.current:
            track = queue.current
        elif queue.tracks:
            track = queue.tracks.pop(0)
            queue.current = track
        else:
            queue.current = None
            queue.started_at = None
            self.schedule_inactivity(queue)
            return

        self.cancel_inactivity(queue)

        # Re-extraer URL con hasta 2 reintentos (red flaky / URLs expiradas).
        stream_url = None
        last_err: Optional[Exception] = None
        for attempt in range(3):
            try:
                stream_url = await get_stream_url(track.url)
                break
            except Exception as e:
                last_err = e
                await asyncio.sleep(0.8)

        if not stream_url:
            print(f"[play_next] Fallaron 2 reintentos en {track.url}: {last_err}")
            if queue.text_channel:
                try:
                    await queue.text_channel.send(
                        f"No pude reproducir **{track.title}** tras 2 intentos. Salto a la siguiente."
                    )
                except Exception:
                    pass
            await self.play_next(guild_id, announce=announce)
            return

        try:
            source = discord.FFmpegPCMAudio(
                stream_url, executable=FFMPEG_BIN, **FFMPEG_OPTS
            )
            source = discord.PCMVolumeTransformer(source, volume=queue.volume / 100)
        except Exception as e:
            print(f"[play_next] No pude crear el source: {e}")
            await self.play_next(guild_id, announce=announce)
            return

        def after_play(error):
            # Este callback corre en un thread aparte: schedule en el loop del bot.
            # Fire-and-forget: no esperamos el resultado para no bloquear el thread.
            if error:
                print(f"[after_play] {error}")
                traceback.print_exception(type(error), error, error.__traceback__)
            asyncio.run_coroutine_threadsafe(
                self.play_next(guild_id, announce=True), self.bot.loop
            )

        queue.voice_client.play(source, after=after_play)
        queue.started_at = time.time()
        queue.paused = False

        if announce and queue.text_channel:
            try:
                await queue.text_channel.send(embed=build_now_playing_embed(track, queue))
            except Exception:
                pass

    # ------------------------------------------------------------------ /play

    @app_commands.command(name="play", description="Reproduce una canción de YouTube (URL o búsqueda)")
    @app_commands.describe(query="URL de YouTube o texto para buscar")
    async def play(self, interaction: discord.Interaction, query: str):
        voice_state = interaction.user.voice if isinstance(interaction.user, discord.Member) else None
        if not voice_state or not voice_state.channel:
            return await interaction.response.send_message(
                embed=error_embed("Tenés que estar en un canal de voz para usar este comando."),
                ephemeral=True,
            )
        voice_channel = voice_state.channel

        await interaction.response.defer()

        try:
            track = await search_youtube(query)
        except Exception as e:
            return await interaction.followup.send(
                embed=error_embed(f"No pude buscar el video: {e}")
            )
        if not track:
            return await interaction.followup.send(
                embed=error_embed("No encontré ningún resultado para esa búsqueda.")
            )

        track.requested_by = interaction.user.id

        queue = get_queue(interaction.guild.id)
        queue.text_channel = interaction.channel

        # Conectar (o reutilizar) al canal de voz
        vc = interaction.guild.voice_client
        if vc is None or not vc.is_connected():
            try:
                vc = await voice_channel.connect(timeout=20.0, self_deaf=True)
            except asyncio.TimeoutError:
                return await interaction.followup.send(
                    embed=error_embed("No pude conectar al canal de voz (timeout).")
                )
            except discord.ClientException as e:
                return await interaction.followup.send(
                    embed=error_embed(f"Error conectando: {e}")
                )
        elif vc.channel.id != voice_channel.id:
            await vc.move_to(voice_channel)
        queue.voice_client = vc

        if queue.current:
            # Ya hay algo sonando -> encolar
            queue.add(track)
            return await interaction.followup.send(
                embed=build_track_embed(
                    track,
                    titulo=f"📥 Agregada a la cola (posición #{len(queue.tracks)})",
                    requested_by=interaction.user.id,
                )
            )

        # Nada sonando -> encolar y arrancar. Mostramos el "now playing" como
        # respuesta del comando; pasamos announce=False para no duplicar mensajes.
        queue.add(track)
        await interaction.followup.send(embed=build_now_playing_embed(track))
        await self.play_next(interaction.guild.id, announce=False)

    # ------------------------------------------------------------------ /skip

    @app_commands.command(name="skip", description="Salta la canción actual")
    async def skip(self, interaction: discord.Interaction):
        queue = get_queue(interaction.guild.id)
        if not queue.current or not queue.voice_client:
            return await interaction.response.send_message(
                embed=error_embed("No hay nada sonando."), ephemeral=True
            )
        titulo = queue.current.title
        queue.loop = False  # skip explícito desactiva el loop
        queue.voice_client.stop()  # dispara `after_play` -> play_next
        await interaction.response.send_message(
            embed=ok_embed(f"⏭️ Salté **{titulo}**.")
        )

    # ------------------------------------------------------------------ /stop

    @app_commands.command(name="stop", description="Detiene la reproducción y desconecta el bot")
    async def stop(self, interaction: discord.Interaction):
        queue = get_queue(interaction.guild.id)
        vc = queue.voice_client or interaction.guild.voice_client
        if not vc and not queue.current:
            return await interaction.response.send_message(
                embed=error_embed("El bot no está en ningún canal."), ephemeral=True
            )
        queue.tracks = []
        queue.current = None
        queue.loop = False
        self.cancel_inactivity(queue)
        try:
            if vc:
                if vc.is_playing() or vc.is_paused():
                    vc.stop()
                await vc.disconnect()
        except Exception:
            pass
        delete_queue(interaction.guild.id)
        await interaction.response.send_message(
            embed=ok_embed("⏹️ Reproducción detenida y bot desconectado.")
        )

    # ------------------------------------------------------------------ /queue

    @app_commands.command(name="queue", description="Muestra la cola de canciones")
    async def queue_cmd(self, interaction: discord.Interaction):
        queue = get_queue(interaction.guild.id)
        if not queue.current and not queue.tracks:
            return await interaction.response.send_message(
                embed=error_embed("La cola está vacía."), ephemeral=True
            )

        lineas = []
        if queue.current:
            t = queue.current
            req = f"(pedida por <@{t.requested_by}>)" if t.requested_by else ""
            lineas.append(
                f"**Ahora sonando:** [{t.title}]({t.url}) — `{t.duration_str}` {req}"
            )
        if queue.tracks:
            lineas.append("\n**Siguientes:**")
            for i, t in enumerate(queue.tracks[:10], start=1):
                req = f"(<@{t.requested_by}>)" if t.requested_by else ""
                lineas.append(f"`{i}.` [{t.title}]({t.url}) — `{t.duration_str}` {req}")
            if len(queue.tracks) > 10:
                lineas.append(f"*…y {len(queue.tracks) - 10} más.*")

        total = len(queue.tracks) + (1 if queue.current else 0)
        embed = discord.Embed(
            color=0x5865F2,
            title=f"📜 Cola — {total} canción(es)",
            description="\n".join(lineas),
        )
        if queue.loop:
            embed.set_footer(text="🔁 Loop activado")
        await interaction.response.send_message(embed=embed)

    # ------------------------------------------------------------------ /pause

    @app_commands.command(name="pause", description="Pausa la reproducción")
    async def pause(self, interaction: discord.Interaction):
        queue = get_queue(interaction.guild.id)
        if not queue.voice_client or not queue.current:
            return await interaction.response.send_message(
                embed=error_embed("No hay nada sonando."), ephemeral=True
            )
        if queue.paused or queue.voice_client.is_paused():
            return await interaction.response.send_message(
                embed=error_embed("Ya está en pausa."), ephemeral=True
            )
        queue.voice_client.pause()
        queue.paused = True
        await interaction.response.send_message(embed=ok_embed("⏸️ Pausado."))

    # ------------------------------------------------------------------ /resume

    @app_commands.command(name="resume", description="Reanuda la reproducción pausada")
    async def resume(self, interaction: discord.Interaction):
        queue = get_queue(interaction.guild.id)
        if not queue.voice_client or not queue.voice_client.is_paused():
            return await interaction.response.send_message(
                embed=error_embed("No está pausado."), ephemeral=True
            )
        queue.voice_client.resume()
        queue.paused = False
        await interaction.response.send_message(embed=ok_embed("▶️ Reanudado."))

    # ------------------------------------------------------------------ /nowplaying y /np

    @app_commands.command(name="nowplaying", description="Muestra la canción que está sonando")
    async def nowplaying(self, interaction: discord.Interaction):
        queue = get_queue(interaction.guild.id)
        if not queue.current:
            return await interaction.response.send_message(
                embed=error_embed("No hay nada sonando."), ephemeral=True
            )
        await interaction.response.send_message(
            embed=build_now_playing_embed(queue.current, queue)
        )

    @app_commands.command(name="np", description="Alias de /nowplaying")
    async def np(self, interaction: discord.Interaction):
        # Delegamos al mismo handler
        await self.nowplaying.callback(self, interaction)

    # ------------------------------------------------------------------ /volume

    @app_commands.command(name="volume", description="Ajusta el volumen (0-100)")
    @app_commands.describe(nivel="Volumen entre 0 y 100")
    async def volume(self, interaction: discord.Interaction, nivel: app_commands.Range[int, 0, 100]):
        queue = get_queue(interaction.guild.id)
        queue.set_volume(nivel)
        if queue.voice_client and queue.voice_client.source and hasattr(queue.voice_client.source, "volume"):
            queue.voice_client.source.volume = nivel / 100
        await interaction.response.send_message(
            embed=ok_embed(f"🔊 Volumen ajustado a **{nivel}%**.")
        )

    # ------------------------------------------------------------------ /loop

    @app_commands.command(name="loop", description="Alterna el modo loop de la canción actual")
    async def loop(self, interaction: discord.Interaction):
        queue = get_queue(interaction.guild.id)
        if not queue.current:
            return await interaction.response.send_message(
                embed=error_embed("No hay nada sonando."), ephemeral=True
            )
        ahora = queue.toggle_loop()
        msg = "🔁 Loop **activado** para la canción actual." if ahora else "➡️ Loop **desactivado**."
        await interaction.response.send_message(embed=ok_embed(msg))

    # ------------------------------------------------------------------ /clear

    @app_commands.command(name="clear", description="Limpia la cola (sin detener la canción actual)")
    async def clear(self, interaction: discord.Interaction):
        queue = get_queue(interaction.guild.id)
        if not queue.tracks:
            return await interaction.response.send_message(
                embed=error_embed("La cola ya está vacía."), ephemeral=True
            )
        n = len(queue.tracks)
        queue.clear()
        await interaction.response.send_message(
            embed=ok_embed(f"🧹 Cola limpiada ({n} canción(es) removidas).")
        )


async def setup(bot: commands.Bot):
    await bot.add_cog(Music(bot))
