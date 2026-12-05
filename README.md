# Jarvis — standalone voice assistant + 3D-printing copilot

A self-hosted Jarvis that talks (OpenAI realtime voice) and runs your Klipper printer.
Built on the open-source [JarvisV3](https://github.com/Concept-Bytes/JarvisV3) Streamlit app
(MIT, by Concept Bytes) plus the 3D-printing skills from
[ZMN044iNeo/Jarvis](https://github.com/ZMN044iNeo/Jarvis). **No Base44 needed** — see [MIGRATION.md](MIGRATION.md).

## What it can do

- **Chat** (text) and **Realtime** (voice in / voice out) tabs, voice picker, editable settings.
- **Printer control via Moonraker/Klipper**: status, temps, progress/ETA, file list, job history, start/pause/resume/cancel,
  emergency stop, raw G-code, natural-language commands ("preheat PETG", "home all", "/power printer_plug on").
  State-changing actions require you to confirm first.
- **G-code analysis**: print time, filament use, temps, retraction, missing end-gcode, etc.
- **Klipper troubleshooting**: match an error message or a `klippy.log` to diagnoses and step-by-step fixes.
- **Slicer settings** (ELEGOO/Orca style) per material, quality, nozzle and problem (stringing, warping…).
- **Bambu Lab**: `print_stl` opens an STL in Bambu Studio and clicks Slice → Print → Send (Windows, screen automation).
- **OS commands**: `run_os_command` from JarvisV3 (runs shell commands on this computer — turn off with
  `ENABLE_OS_TOOLS=False` if you don't want that).

## Setup

Requires Python 3.9+ and an OpenAI API key with realtime access.

```bash
git clone https://github.com/ZMN044iNeo/Jarvis.git
cd Jarvis            # or wherever this project lives

python -m venv venv
# Windows
venv\Scripts\activate
# macOS / Linux
source venv/bin/activate

pip install -r requirements.txt
```

PyAudio needs PortAudio: on Windows the wheel usually just installs; macOS `brew install portaudio`;
Debian/Ubuntu `sudo apt install portaudio19-dev`.

Create your config:

```bash
cp .env.example .env      # Windows: copy .env.example .env
```

Fill in at least `OPENAI_API_KEY`, and `MOONRAKER_URL` for printer control
(e.g. `http://192.168.1.50:7125` or a Cloudflare tunnel URL). `FUNCTION_CALLING='True'` enables the tools.

## Run

```bash
streamlit run app.py
```

Open the URL Streamlit prints (usually http://localhost:8501). Moonraker URL/API key can also be set in the
**Settings** tab. After changing settings, stop/start the realtime chat (or restart the app) so the session picks them up.

Try: *"What's the printer doing?"*, *"Preheat for PETG"*, *"Analyze C:\prints\benchy.gcode"*,
*"Why is my PETG stringing?"*, *"Klipper says ADC out of range, help"*.

## Project layout

```
app.py              Streamlit UI (Chat / Realtime / Settings)            — from JarvisV3
s2s.py              OpenAI realtime websocket client + tool dispatch      — from JarvisV3, extended
functions.py        Tool registry: OS/Bambu tools + printing tools       — from JarvisV3, extended
printing/           Ported 3D-printing skills (stdlib only)
  tools.py            JSON wrappers + tool schemas for function calling
  moonraker_api.py    Moonraker REST client (+ CLI)
  gcode_analyze.py    G-code analyzer (+ CLI)
  klipper_troubleshoot.py  Klipper error knowledge base (+ CLI)
  elegoo_slicer_guide.py   Slicer setting recommendations (+ CLI)
  telegram_commands.py     Slash/natural-language command parser (+ CLI)
assets/, bambu_print/  UI images and Bambu Studio button screenshots     — from JarvisV3
docs/               Original skill docs, assistant rules, entity schemas
tests/              Offline smoke tests (fake Moonraker server)
```

## Skills from the command line

Each module still works on its own:

```bash
python -m printing.moonraker_api --status
python -m printing.gcode_analyze path/to/file.gcode --summary-only
python -m printing.klipper_troubleshoot --error "MCU 'mcu' shutdown: Timer too close"
python -m printing.elegoo_slicer_guide --material PETG --quality high --issue stringing
python -m printing.telegram_commands "preheat pla"
```

## Tests

```bash
python -m unittest discover tests
```

No printer, mic or OpenAI key needed.

## Adding a tool

1. Write a function returning a JSON-able dict in `printing/tools.py` (or a new module).
2. Add its schema to `PRINTING_TOOL_SPECS` and its handler to `PRINTING_TOOL_HANDLERS`.
3. That's it — `functions.get_tool_specs()` / `dispatch()` pick it up.

## Notes

- `print_stl` matches screenshots in `bambu_print/` at 99% confidence; re-capture them if your Bambu Studio theme
  or scale differs. It uses Windows `start` to open files.
- Credits: app shell from [Concept-Bytes/JarvisV3](https://github.com/Concept-Bytes/JarvisV3) (MIT per its README).

## License

The JarvisV3-derived parts are MIT-licensed per the upstream project. Add a `LICENSE` file for the combined project
before publishing.
