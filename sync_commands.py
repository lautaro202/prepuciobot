"""
Sincroniza los slash commands con Discord SIN arrancar el gateway del bot.

- Con GUILD_ID en .env: registra en ese guild puntual (aparecen al instante).
  Igualmente bot.py ya hace este sync automáticamente al startup.
- Sin GUILD_ID: registra globalmente. Esto NO lo hace bot.py automáticamente
  para no martillar la API de Discord en cada arranque.

Uso:
    python sync_commands.py
"""

from __future__ import annotations

import asyncio
import os

import discord
from discord.ext import commands
from dotenv import load_dotenv

load_dotenv()
TOKEN = os.getenv("DISCORD_TOKEN")
GUILD_ID = os.getenv("GUILD_ID")

if not TOKEN:
    raise SystemExit("Falta DISCORD_TOKEN en .env")

intents = discord.Intents.default()
bot = commands.Bot(command_prefix="!", intents=intents)


async def main():
    async with bot:
        await bot.load_extension("cogs.music")
        await bot.load_extension("cogs.lyrics")
        await bot.login(TOKEN)

        if GUILD_ID:
            guild = discord.Object(id=int(GUILD_ID))
            bot.tree.copy_global_to(guild=guild)
            synced = await bot.tree.sync(guild=guild)
            print(f"{len(synced)} comandos sincronizados en guild {GUILD_ID}")
        else:
            synced = await bot.tree.sync()
            print(
                f"{len(synced)} comandos sincronizados globalmente. "
                "Puede tardar hasta 1 hora en aparecer en todos los servers."
            )


if __name__ == "__main__":
    asyncio.run(main())
