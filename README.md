# Discord Music Bot (Python)

Bot de Discord para reproducir audio de YouTube en canales de voz. Cola por servidor, búsqueda por texto, control de volumen, loop, pausa/resume, barra de progreso y letras vía Genius.

## Stack

- [discord.py](https://discordpy.readthedocs.io/) 2.4+ (slash commands con `app_commands`)
- [yt-dlp](https://github.com/yt-dlp/yt-dlp) — extracción de audio de YouTube (sucesor mantenido de `youtube-dl`)
- [PyNaCl](https://pypi.org/project/PyNaCl/) — cifrado de voz (requerido por discord.py para voz)
- [imageio-ffmpeg](https://pypi.org/project/imageio-ffmpeg/) — binario de ffmpeg embebido (no hace falta instalarlo aparte en Windows)
- [lyricsgenius](https://lyricsgenius.readthedocs.io/) — letras desde Genius (opcional)
- [python-dotenv](https://pypi.org/project/python-dotenv/) — carga del `.env`

## Requisitos

- **Python 3.10+** (uso syntax `dict[int, X]` y `X | None` en algunos lados — funciona desde 3.10).
- Aplicación de bot en https://discord.com/developers/applications con:
  - **Scopes** al invitar: `bot` + `applications.commands`.
  - **Permisos**: `Connect`, `Speak`, `Send Messages`, `Embed Links`.
  - No requiere ningún **Privileged Intent**.

## Instalación

```powershell
cd discord-music-bot-py
python -m venv .venv
.venv\Scripts\activate            # en Windows
# source .venv/bin/activate       # en Linux/Mac
pip install -r requirements.txt
copy .env.example .env            # cp en Linux/Mac
# Editá .env con tus credenciales
```

### `.env`

```
DISCORD_TOKEN=...        # Bot token (Developer Portal → Bot → Reset Token)
CLIENT_ID=...            # Application ID (Developer Portal → General Information)
GUILD_ID=...             # OPCIONAL: ID del server para registro instantáneo de comandos
GENIUS_TOKEN=...         # OPCIONAL: para /lyrics (genius.com/api-clients)
```

## Uso

```powershell
# Arrancar el bot
python bot.py
```

- Con `GUILD_ID` seteado, `bot.py` sincroniza los slash commands automáticamente en ese guild al startup — aparecen al instante.
- Sin `GUILD_ID`, hay que hacer una sincronización **global** manual una vez:

```powershell
python sync_commands.py
```

> Los registros globales pueden tardar **hasta 1 hora** en propagar a todos los servers. Para desarrollo siempre conviene usar `GUILD_ID`.

## Comandos

| Comando | Descripción |
|---|---|
| `/play <query>` | Reproduce una URL de YouTube o busca por texto. Si ya hay algo sonando, encola. |
| `/skip` | Salta a la siguiente. |
| `/stop` | Detiene la reproducción, limpia la cola y desconecta el bot. |
| `/queue` | Muestra la cola (actual + próximas 10). |
| `/pause` | Pausa la reproducción. |
| `/resume` | Reanuda la reproducción pausada. |
| `/nowplaying` (`/np`) | Canción actual con barra de progreso en texto. |
| `/volume <0-100>` | Ajusta el volumen en vivo. |
| `/loop` | Toggle del loop de la canción actual. |
| `/clear` | Limpia la cola (sin detener la actual). |
| `/lyrics [canción]` | Letra desde Genius. Sin argumento usa la canción actual. |

## Comportamiento

- **Cola por server**: cada guild tiene su propia `MusicQueue`, independiente del resto.
- **Validación de canal**: si el usuario no está en un canal de voz, recibe un embed de error claro.
- **URLs inválidas**: si el video no existe o la búsqueda no devuelve nada, se notifica sin crashear.
- **Reintentos**: si yt-dlp falla al extraer la URL de stream, reintenta hasta 2 veces antes de saltar a la siguiente.
- **URLs frescas**: la URL del stream de YouTube se re-extrae justo antes de cada reproducción, no al encolar (las URLs de `googlevideo.com` expiran a las pocas horas).
- **Inactividad**: el bot abandona el canal automáticamente tras **2 minutos** sin reproducir nada.
- **Embeds**: respuestas con thumbnail del video, título como link, duración y quién la pidió.

## Estructura

```
discord-music-bot-py/
├── bot.py                # entry point — carga cogs y arranca el bot
├── sync_commands.py      # sync global de slash commands (one-off)
├── requirements.txt
├── .env.example
├── cogs/
│   ├── music.py          # /play, /skip, /stop, /queue, /pause, /resume,
│   │                     # /nowplaying, /np, /volume, /loop, /clear
│   └── lyrics.py         # /lyrics
└── utils/
    ├── queue.py          # MusicQueue + dict global por guild
    ├── player.py         # yt-dlp + ffmpeg config + Track dataclass
    └── embeds.py         # helpers de embeds
```

## Troubleshooting

- **`Cannot find PyNaCl, voice support unavailable`**: faltó instalar PyNaCl. Confirmá con `pip show pynacl`. Si está en el venv pero el bot no lo ve, asegurate de estar corriendo `python bot.py` con el venv activado.

- **El bot se conecta pero no se escucha nada**:
  - Verificá que `imageio-ffmpeg` se instaló: `python -c "import imageio_ffmpeg; print(imageio_ffmpeg.get_ffmpeg_exe())"` tiene que imprimir un path válido.
  - Confirmá que el bot tiene permiso `Speak` en el canal de voz.

- **`yt-dlp` tira `Sign in to confirm you're not a bot`**: YouTube está bloqueando. Soluciones:
  - Actualizar yt-dlp: `pip install -U yt-dlp` (sacan releases bastante seguido).
  - Pasarle cookies del browser. Agregá a `YDL_OPTS` en [`utils/player.py`](utils/player.py): `"cookiefile": "cookies.txt"` y exportá las cookies de YouTube desde tu browser (extensión "Get cookies.txt LOCALLY").

- **Los comandos no aparecen**: si registraste globalmente (sin `GUILD_ID`), esperá hasta 1 hora. Para devel siempre usá `GUILD_ID`.

- **`AudioPlayerError` o cortes raros a mitad de canción**: suele ser red. Las opciones `-reconnect` de ffmpeg ya están activas, pero si el server donde corre el bot tiene latencia alta a Google, los reintentos pueden no alcanzar. Probá correrlo desde una conexión más estable.
