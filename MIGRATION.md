# Migration: Base44 agent → standalone Jarvis

This project replaces the Base44-hosted 3D-printing agent in
[ZMN044iNeo/Jarvis](https://github.com/ZMN044iNeo/Jarvis) with a standalone
Python app built on the open-source (MIT) [Concept-Bytes/JarvisV3](https://github.com/Concept-Bytes/JarvisV3)
Streamlit + OpenAI realtime voice shell. **Base44 is no longer required**: no
`base44/` folder, no `.agents/` platform runtime, no `BASE44_SERVICE_TOKEN`.

## What moved where

| Before (Base44 repo) | After (standalone) | Notes |
|---|---|---|
| `.agents/skills/moonraker-api/moonraker_api.py` | `printing/moonraker_api.py` | Unchanged logic (stdlib `urllib`). Reads `MOONRAKER_URL` / `MOONRAKER_API_KEY` from `.env`. |
| `.agents/skills/klipper-troubleshoot/klipper_troubleshoot.py` | `printing/klipper_troubleshoot.py` | Unchanged logic. |
| `.agents/skills/gcode-analyze/gcode_analyze.py` | `printing/gcode_analyze.py` | Unchanged logic. |
| `.agents/skills/elegoo-slicer-guide/elegoo_slicer_guide.py` (+ `scripts/run.py`) | `printing/elegoo_slicer_guide.py` | `scripts/run.py` shim dropped; run `python -m printing.elegoo_slicer_guide`. |
| `.agents/skills/telegram-commands/telegram_commands.py` | `printing/telegram_commands.py` | Parser reused by the `printer_command` tool. |
| `.agents/skills/*/SKILL.md` | `docs/skills/*.md` | Paths updated. |
| `.agents/rules/3d-printing-assistant.md` | `docs/assistant-rules.md` + `DEFAULT_PROMPT` in `s2s.py` | |
| `entities/*.json`, `base44/entities/*.jsonc` | `docs/entities/*.json` | Reference only (see TODOs). |
| `base44/workflows/Print Monitor.jsonc` | `docs/legacy/print-monitor-workflow.jsonc` | Reference only (see TODOs). |
| `.agents/.env.example` | `.env.example` | `BASE44_SERVICE_TOKEN` removed; OpenAI + Moonraker vars added. |
| Skill invocation via `python3 .agents/skills/...` shell calls | OpenAI function calling (`functions.py` → `printing/tools.py`) | New tools: `printer_status`, `printer_files`, `printer_history`, `printer_control`, `printer_gcode`, `printer_command`, `gcode_analyze`, `klipper_troubleshoot`, `slicer_settings`. |

## Removed (Base44-only)

- `base44/` (agent config, entity definitions, workflows), `.agents/platform-docs/`,
  `.agents/mcps/config.json`, `.agents/.memory/*` (generic Base44 persona templates),
  `.agents/BOOTSTRAP.md`, `.base44-conversation-workspace`, `conversations/`
  (conversation scratch copies identical to the skills, plus a `moonraker_proxy.ts`
  Base44 backend function — replaced by calling Moonraker directly).

## Changes to the JarvisV3 code

- `functions.py`: tool registry (`get_tool_specs`, `dispatch`); `pyautogui` imported lazily so the app runs on
  headless machines; Bambu click images resolved relative to the project (not the CWD).
- `s2s.py`: tool schemas come from `functions.get_tool_specs()`; every function call is dispatched generically,
  outputs are sent back and **one** `response.create` follows; built-in `DEFAULT_PROMPT` when `INITIAL_PROMPT` is empty.
- `app.py`: Moonraker URL / API key in the Settings tab; paths resolved relative to the project.

## Not ported yet (TODO)

1. **Entity tracking** (PrintJob / Filament / PrinterProfile / ErrorLog) — was Base44's database. Suggested: SQLite
   store following `docs/entities/*.json`.
2. **Print Monitor** scheduled workflow — suggested: a small background thread or `python -m printing.monitor`
   polling `MoonrakerAPI.get_status()` every 10 min.
3. **Telegram channel** — Base44 handled delivery. The parser is ported; a bot (e.g. `python-telegram-bot`) that
   feeds messages into `printer_command` still needs to be written.
4. **Local Ollama backup** (`jarvis-local-backup/`) — left in the original repo; this app uses OpenAI realtime.

## Not included, on purpose

No code from any commercial / licensed "Jarvis" desktop product is included, and no sign-in or subscription
mechanism was removed from anything. Only the MIT-licensed JarvisV3 and the user's own repository were used.
