# Jarvis Desktop (local AI, no API key)

This is an additive desktop migration layer for the existing `ZMN044iNeo/Jarvis` repository.
It does not replace `functions.py` or the `printing/` tools. It does not use Streamlit or the
OpenAI API. The existing `app.py` remains untouched until you choose to remove it.

## Surface-first setup

1. Install **Ollama for Windows** from https://ollama.com/download/windows
2. Open PowerShell and run:
   ```powershell
   ollama pull llama3.2
   ```
   For a stronger model, use a model that fits your Surface's RAM and available disk space.
3. Copy these files into the root of your Jarvis repository:
   - `desktop_app.py`
   - `desktop_ai.py`
   - `local_voice.py`
   - `requirements-desktop.txt`
   - `launch_jarvis.bat`
4. Run `launch_jarvis.bat`.

The first Python setup installs the desktop and local speech packages. The first Whisper use
downloads the Whisper `base` model. Both the LLM and speech recognition run locally after
their models are downloaded. No OpenAI key is requested or read.

## Voice and text

- Text chat is available immediately after Ollama is running.
- `LISTEN` records up to six seconds, transcribes locally with faster-whisper, then submits the text.
- Spoken replies use the computer's installed system voice via pyttsx3.
- A headset/microphone may be needed; Windows privacy settings must allow desktop microphone access.

## Printer tools

The desktop adapter reuses `functions.get_tool_specs()` and `functions.dispatch()`.
Set `MOONRAKER_URL` in the environment or the app's Settings tab to your printer's Moonraker
address, for example `http://192.168.1.50:7125`.

Safety default: arbitrary OS shell-command tools are disabled by default in the desktop adapter.
To enable them, explicitly set `ENABLE_OS_TOOLS=True` in the environment before launch. Printer
control tools remain available; begin with read-only status queries and retain confirmation for
state-changing actions.

## Cyberdeck secondary host

For the cyberdeck, install Ollama if its operating system and hardware support it, then configure
`OLLAMA_HOST` on the Surface to the cyberdeck's LAN address, e.g.
`http://192.168.1.80:11434`. Only expose Ollama on a trusted private network; do not port-forward
11434 to the public internet. The current desktop app defaults to the Surface's localhost endpoint.

## Notes / current scope

This migration pack provides a working native UI and a local Ollama adapter scaffold around the
existing tool registry. It does not yet port OpenAI Realtime's full-duplex streaming audio/VAD.
Voice input is push-to-talk (six-second capture), and speech output is local TTS. The existing
Streamlit app and OpenAI-specific `s2s.py` are left intact for rollback.
