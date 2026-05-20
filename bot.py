"""
Entry point del bot. Carga los cogs (música y letras) y conecta a Discord.

Si GUILD_ID está seteado en .env, sincroniza los slash commands en ese guild
al arrancar (aparecen al instante, ideal para desarrollo). Para registrar
globalmente correr `python sync_commands.py` (puede tardar hasta 1 hora en
propagar — los registros globales los hacemos aparte para no martillar la
API de Discord en cada start).
"""

from __future__ import annotations

import logging
import os

import discord
from discord.ext import commands
from dotenv import load_dotenv

load_dotenv()
logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
log = logging.getLogger("bot")

TOKEN = os.getenv("DISCORD_TOKEN")
GUILD_ID = os.getenv("GUILD_ID")

if not TOKEN:
    raise SystemExit("Falta DISCORD_TOKEN en .env")

intents = discord.Intents.default()
intents.voice_states = True
intents.guilds = True
intents.message_content = False  # no lo necesitamos: usamos solo slash commands

bot = commands.Bot(command_prefix="!", intents=intents)


@bot.event
async def setup_hook():
    # Cargar cogs
    await bot.load_extension("cogs.music")
    await bot.load_extension("cogs.lyrics")

    # Si hay GUILD_ID, sincronizamos al guild para que los slash commands
    # aparezcan al instante. El registro global se hace con sync_commands.py.
    if GUILD_ID:
        guild = discord.Object(id=int(GUILD_ID))
        bot.tree.copy_global_to(guild=guild)
        synced = await bot.tree.sync(guild=guild)
        log.info(f"Sincronizados {len(synced)} comandos en guild {GUILD_ID}")
    else:
        log.info("GUILD_ID no seteado — los comandos deben sincronizarse con sync_commands.py")


@bot.event
async def on_ready():
    log.info(f"Bot conectado como {bot.user} (id={bot.user.id})")


@bot.tree.error
async def on_app_command_error(interaction: discord.Interaction, error: Exception):
    cmd_name = interaction.command.name if interaction.command else "?"
    log.exception(f"Error en /{cmd_name}: {error}")
    payload = {
        "content": f"Hubo un error ejecutando el comando: `{error}`",
        "ephemeral": True,
    }
    try:
        if interaction.response.is_done():
            await interaction.followup.send(**payload)
        else:
            await interaction.response.send_message(**payload)
    except Exception:
        pass


if __name__ == "__main__":
    bot.run(TOKEN, log_handler=None)  # ya configuramos logging arriba
