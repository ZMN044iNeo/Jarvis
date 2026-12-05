# docs/

Domain knowledge kept from the original Base44 version of Jarvis (ZMN044iNeo/Jarvis).
Nothing here is loaded at runtime; it is reference material.

| Path | What it is |
|------|------------|
| `skills/*.md` | The original SKILL.md docs for each ported module in `printing/` (CLI paths updated to `printing/…`). |
| `assistant-rules.md` | The original 3D-printing assistant behaviour rules. Condensed into `DEFAULT_PROMPT` in `s2s.py`. |
| `entities/*.json` | JSON schemas for PrintJob, Filament, PrinterProfile, ErrorLog (formerly Base44 data entities). Basis for a future local store. |
| `legacy/print-monitor-workflow.jsonc` | The Base44 "Print Monitor" scheduled workflow (poll Moonraker every 10 min, alert on events). Kept as a spec for a future standalone monitor. |
