# Jarvis Desktop — local-first assistant

This native Windows desktop app uses Ollama on the Surface. It does not require Base44 or a paid AI API key. The existing Streamlit app, printer modules, and original voice engine are retained for compatibility.

## Quick start (Windows Surface)

1. Install Ollama: https://ollama.com/download/windows
2. In PowerShell: `ollama pull llama3.2`
3. In the repository root, copy `.env.example` to `.env` if you want to customize settings.
4. Double-click `launch_jarvis.bat`.
5. To create a desktop shortcut, right-click `install_desktop_shortcut.ps1`, choose **Run with PowerShell**, or run `powershell -ExecutionPolicy Bypass -File .\\install_desktop_shortcut.ps1` from the repository root. The shortcut points to this checkout and launches `launch_jarvis.bat`.

The launcher creates a virtual environment, installs `requirements-desktop.txt`, and starts `desktop_app.py`. First use of local Whisper downloads its speech model.

## General assistant and coding workspace

Jarvis can converse generally using the local Ollama model. Coding workspace tools are limited to the folder configured by `JARVIS_WORKSPACE` (default: `~/JarvisWorkspace`). Create that folder and put projects there. Jarvis can list, read, search, and—when you explicitly ask—write UTF-8 text files. Paths are sandboxed to that workspace. Project checks are allowlisted (unittest, pytest, git status, git diff --stat); arbitrary shell execution is not exposed.

For best coding results, use a code-capable local model that fits your Surface's RAM. `llama3.2` is the starter conversational model, not necessarily the best coding model. Update `OLLAMA_MODEL` in your local `.env` to a model you have pulled.

## Voice

The current UI provides push-to-talk capture (up to six seconds) using local faster-whisper transcription and local system TTS. This is not continuous, full-duplex voice yet.

## Telegram phone connection

1. In Telegram, message **@BotFather**, create a bot, and copy its token.
2. Find your own numeric Telegram user ID using a trusted ID lookup bot.
3. In Jarvis **Settings**, paste the bot token into the hidden **Bot token** field and enter your numeric Telegram user ID in **Allowed Telegram user IDs**. Select **SAVE & START TELEGRAM**. Alternatively, put these values in your local `.env` file:
   ```dotenv
   TELEGRAM_BOT_TOKEN=your_bot_token
   TELEGRAM_ALLOWED_USER_IDS=123456789
   ```
   Multiple authorized IDs can be comma-separated.
4. Restart Jarvis, open Settings, and select **START TELEGRAM BRIDGE**.
5. Open your bot in Telegram and send `/start`.

The bridge rejects all users not listed in `TELEGRAM_ALLOWED_USER_IDS`. Do not share your bot token or commit `.env`. The bot uses polling, so no public inbound port is needed. Messages are processed by the local Ollama assistant on the Surface. Keep the Surface awake and connected for remote access.

## 3D printing

The existing `functions.py` and `printing/` tool registry remain available. Configure `MOONRAKER_URL` locally. Physical printer actions should require explicit confirmation. Arbitrary OS command tools remain disabled by default.

## Cyberdeck secondary host

The desktop app defaults to Ollama on localhost. To use another trusted LAN Ollama host, set `OLLAMA_HOST=http://<cyberdeck-lan-ip>:11434`. Do not expose port 11434 to the public internet.

## Current limitations

- General reasoning and coding depend on the capability of the local model you select.
- Coding tools operate only inside the configured workspace and do not autonomously run arbitrary commands.
- Telegram is text-based remote access; it is not a native phone app or a full remote desktop.
- Voice is push-to-talk, not continuous conversation.
- Offline mode cannot perform live internet research unless a separately configured local/network tool is added.
- Test on the Surface before merging this branch into `main`.
