"""
Function-calling wrappers around the ported 3D-printing skills.

Each public ``*_tool`` function takes plain JSON-able arguments and returns a
JSON-able dict, so it can be handed straight back to the OpenAI realtime API as
a ``function_call_output``. ``PRINTING_TOOL_SPECS`` holds the matching tool
schemas and ``PRINTING_TOOL_HANDLERS`` maps tool name -> callable.

Safety: anything that moves the printer, starts/stops a job or changes heaters
requires ``confirm=true``. The tool descriptions tell the model to ask the user
out loud first (this mirrors the "always confirm destructive actions" rule from
the original assistant rules, see docs/assistant-rules.md).
"""

from __future__ import annotations

import io
import os
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

from . import elegoo_slicer_guide, gcode_analyze, klipper_troubleshoot, telegram_commands
from .moonraker_api import MoonrakerAPI, MoonrakerError

# Strip noisy raw payloads before handing results to the model (keeps tokens down).
_RAW_KEYS = ("raw_info", "raw_objects")
_MAX_LIST_ITEMS = 50


# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------

def _client() -> MoonrakerAPI:
    timeout = float(os.getenv("MOONRAKER_TIMEOUT", "10"))
    return MoonrakerAPI(timeout=timeout)


def _moonraker_configured() -> bool:
    return bool(os.getenv("MOONRAKER_URL"))


def _not_configured() -> Dict[str, Any]:
    return {
        "status": "error",
        "message": "MOONRAKER_URL is not set. Add it to .env (e.g. http://192.168.1.50:7125) "
                   "or the Settings tab, then restart Jarvis.",
    }


def _need_confirm(action: str) -> Dict[str, Any]:
    return {
        "status": "needs_confirmation",
        "message": f"'{action}' changes the printer state. Ask the user to confirm, "
                   f"then call again with confirm=true.",
    }


def _wrap(fn: Callable[[], Any]) -> Dict[str, Any]:
    if not _moonraker_configured():
        return _not_configured()
    try:
        result = fn()
        if isinstance(result, dict):
            for k in _RAW_KEYS:
                result.pop(k, None)
        return {"status": "success", "result": result}
    except MoonrakerError as e:
        return {"status": "error", **e.to_dict()}
    except Exception as e:  # network errors etc.
        return {"status": "error", "message": f"{type(e).__name__}: {e}"}


def _trim(items: Any) -> Any:
    if isinstance(items, list) and len(items) > _MAX_LIST_ITEMS:
        return items[:_MAX_LIST_ITEMS] + [f"... {len(items) - _MAX_LIST_ITEMS} more"]
    return items


# ---------------------------------------------------------------------------
# Moonraker / Klipper printer control
# ---------------------------------------------------------------------------

def printer_status_tool(section: Optional[str] = None) -> Dict[str, Any]:
    """Consolidated status. section: temperatures | print_progress | position | None (all)."""
    def run():
        status = _client().get_status()
        if section and section in status:
            return {section: status[section], "state": status.get("state")}
        return status
    return _wrap(run)


def printer_files_tool() -> Dict[str, Any]:
    def run():
        res = _client().list_files()
        if isinstance(res, list):
            return _trim([f.get("path") or f.get("filename") for f in res if isinstance(f, dict)])
        return res
    return _wrap(run)


def printer_history_tool(limit: int = 5) -> Dict[str, Any]:
    return _wrap(lambda: _client().get_history(limit=max(1, min(int(limit), 50))))


def printer_control_tool(action: str, filename: Optional[str] = None,
                         confirm: bool = False) -> Dict[str, Any]:
    """action: start | pause | resume | cancel | estop."""
    action = (action or "").lower().strip()
    allowed = {"start", "pause", "resume", "cancel", "estop"}
    if action not in allowed:
        return {"status": "error", "message": f"Unknown action '{action}'. Use one of {sorted(allowed)}."}
    if action == "start" and not filename:
        return {"status": "error", "message": "filename is required to start a print."}
    if not confirm:
        return _need_confirm(action if action != "start" else f"start {filename}")

    def run():
        c = _client()
        return {
            "start": lambda: c.start_print(filename),
            "pause": c.pause_print,
            "resume": c.resume_print,
            "cancel": c.cancel_print,
            "estop": c.emergency_stop,
        }[action]()
    return _wrap(run)


def printer_gcode_tool(gcode: str, confirm: bool = False) -> Dict[str, Any]:
    if not gcode or not gcode.strip():
        return {"status": "error", "message": "gcode is empty."}
    if not confirm:
        return _need_confirm(f"send G-code: {gcode.strip()[:80]}")
    return _wrap(lambda: _client().send_gcode(gcode.replace("\\n", "\n")))


def printer_command_tool(text: str, confirm: bool = False) -> Dict[str, Any]:
    """
    Natural-language / slash command entry point (formerly the Telegram parser).
    Parses ``text`` with telegram_commands.parse_message and executes it.
    """
    parsed = telegram_commands.parse_message(text or "")
    action = parsed.get("action")
    if parsed.get("error"):
        return {"status": "error", "parsed": parsed, "message": parsed["error"]}

    if action == "help":
        return {"status": "success", "result": telegram_commands.format_help()}
    if action == "status":
        out = printer_status_tool(parsed.get("filter"))
    elif action == "info":
        out = _wrap(lambda: _client().get_combined_info())
    elif action == "files":
        out = printer_files_tool()
    elif action == "jobs":
        out = printer_history_tool()
    elif action == "webcams":
        out = _wrap(lambda: _client().list_webcams())
    elif action in {"start", "pause", "resume", "cancel", "estop"}:
        out = printer_control_tool(action, parsed.get("filename"), confirm)
    elif action == "send_gcode":
        out = printer_gcode_tool(parsed.get("gcode", ""), confirm)
    elif action == "power":
        # The parser does not split "/power <device> on|off"; do it here.
        words = (parsed.get("original_message") or "").split()
        dev = state = None
        if len(words) >= 3 and words[-1].lower() in ("on", "off", "toggle"):
            dev, state = words[-2], words[-1].lower()
        if dev and state:
            if not confirm:
                out = _need_confirm(f"power {dev} {state}")
            else:
                out = _wrap(lambda: _client().set_power_device(dev, state))
        else:
            out = _wrap(lambda: _client().get_power_devices())
    elif action == "troubleshoot":
        out = klipper_troubleshoot_tool(parsed.get("issue") or text)
    elif action == "slicer_guide":
        out = slicer_settings_tool(parsed.get("material") or "PLA")
    elif action == "analyze_gcode":
        out = gcode_analyze_tool(parsed.get("filepath") or "")
    else:
        return {"status": "error", "parsed": parsed,
                "message": "Could not map that to a printer command."}
    out["parsed"] = parsed
    return out


# ---------------------------------------------------------------------------
# Offline analysis skills
# ---------------------------------------------------------------------------

def gcode_analyze_tool(filepath: str, filament_diameter: float = 1.75,
                       nozzle_diameter: float = 0.4, summary_only: bool = True) -> Dict[str, Any]:
    if not filepath:
        return {"status": "error", "message": "filepath is required."}
    path = Path(os.path.expandvars(os.path.expanduser(filepath)))
    if not path.exists():
        return {"status": "error", "message": f"File not found: {path}"}
    analyzer = gcode_analyze.GCodeAnalyzer(filament_diameter=float(filament_diameter),
                                           nozzle_diameter=float(nozzle_diameter))
    with open(path, "r", encoding="utf-8", errors="replace") as f:
        analyzer.analyze_stream(f)
    report = analyzer.generate_report(file_name=path.name)
    if summary_only:
        report = {k: report.get(k) for k in ("summary", "warnings", "recommendations")}
    return {"status": "success", "result": report}


def gcode_analyze_text(gcode_text: str, **kwargs: Any) -> Dict[str, Any]:
    """Analyze G-code passed as a string (handy for tests / uploads)."""
    analyzer = gcode_analyze.GCodeAnalyzer(**kwargs)
    analyzer.analyze_stream(io.StringIO(gcode_text))
    return {"status": "success", "result": analyzer.generate_report(file_name="input.gcode")}


def klipper_troubleshoot_tool(error: Optional[str] = None,
                              logfile: Optional[str] = None) -> Dict[str, Any]:
    log_analysis = None
    text = error or ""
    if logfile:
        path = Path(os.path.expandvars(os.path.expanduser(logfile)))
        if not path.exists():
            return {"status": "error", "message": f"Log file not found: {path}"}
        content = path.read_text(encoding="utf-8", errors="ignore")
        log_analysis = klipper_troubleshoot.parse_klippy_log(content)
        text = text + "\n" + content if text else content
    if not text.strip():
        return {"status": "error", "message": "Provide an error description or a klippy.log path."}
    matches = klipper_troubleshoot.diagnose_input(text, log_analysis)
    return {
        "status": "success",
        "result": {
            "total_matches": len(matches),
            "matches": matches[:5],
            "log_context": log_analysis,
        },
    }


def slicer_settings_tool(material: str, quality: str = "standard", printer_type: str = "FDM",
                         printer_model: Optional[str] = None, nozzle_size: float = 0.4,
                         issue: Optional[str] = None) -> Dict[str, Any]:
    rec = elegoo_slicer_guide.generate_recommendations(
        material_raw=material,
        quality_raw=quality,
        printer_type_raw=printer_type,
        printer_model_raw=printer_model,
        nozzle_size=float(nozzle_size),
        issue_raw=issue,
    )
    return {"status": "success", "result": rec}


# ---------------------------------------------------------------------------
# Tool schemas for OpenAI realtime "session.update"
# ---------------------------------------------------------------------------

_CONFIRM = {
    "type": "boolean",
    "description": "Must be true. Only set after the user has explicitly confirmed this action.",
}

PRINTING_TOOL_SPECS: List[Dict[str, Any]] = [
    {
        "type": "function",
        "name": "printer_status",
        "description": "Get the Klipper/Moonraker 3D printer status: state, temperatures, position and print progress/ETA.",
        "parameters": {
            "type": "object",
            "properties": {
                "section": {
                    "type": "string",
                    "enum": ["temperatures", "print_progress", "position"],
                    "description": "Optional: return only this part of the status.",
                }
            },
        },
    },
    {
        "type": "function",
        "name": "printer_files",
        "description": "List G-code files stored on the printer (Moonraker gcodes root).",
        "parameters": {"type": "object", "properties": {}},
    },
    {
        "type": "function",
        "name": "printer_history",
        "description": "Get recent print job history from Moonraker.",
        "parameters": {
            "type": "object",
            "properties": {"limit": {"type": "integer", "description": "Number of jobs (default 5)."}},
        },
    },
    {
        "type": "function",
        "name": "printer_control",
        "description": "Start, pause, resume, cancel a print or emergency-stop the printer. "
                       "ALWAYS ask the user to confirm out loud before calling with confirm=true.",
        "parameters": {
            "type": "object",
            "properties": {
                "action": {"type": "string", "enum": ["start", "pause", "resume", "cancel", "estop"]},
                "filename": {"type": "string", "description": "G-code file on the printer (required for start)."},
                "confirm": _CONFIRM,
            },
            "required": ["action"],
        },
    },
    {
        "type": "function",
        "name": "printer_gcode",
        "description": "Send raw G-code / Klipper commands (e.g. 'G28', 'M104 S210'). "
                       "Ask the user to confirm before calling with confirm=true.",
        "parameters": {
            "type": "object",
            "properties": {"gcode": {"type": "string"}, "confirm": _CONFIRM},
            "required": ["gcode"],
        },
    },
    {
        "type": "function",
        "name": "printer_command",
        "description": "Run a natural-language or slash printer command such as '/status', 'preheat pla', "
                       "'home all', '/power printer_plug on'. Commands that change printer state need confirm=true "
                       "after the user confirms.",
        "parameters": {
            "type": "object",
            "properties": {"text": {"type": "string"}, "confirm": _CONFIRM},
            "required": ["text"],
        },
    },
    {
        "type": "function",
        "name": "gcode_analyze",
        "description": "Analyze a local G-code file: print time, filament use, temperatures, retraction, and common problems.",
        "parameters": {
            "type": "object",
            "properties": {
                "filepath": {"type": "string", "description": "Path to the .gcode file on this computer."},
                "filament_diameter": {"type": "number"},
                "nozzle_diameter": {"type": "number"},
                "summary_only": {"type": "boolean", "description": "Default true."},
            },
            "required": ["filepath"],
        },
    },
    {
        "type": "function",
        "name": "klipper_troubleshoot",
        "description": "Diagnose a Klipper error message or print-quality problem, optionally from a klippy.log file.",
        "parameters": {
            "type": "object",
            "properties": {
                "error": {"type": "string", "description": "Error text or problem description."},
                "logfile": {"type": "string", "description": "Optional path to klippy.log."},
            },
        },
    },
    {
        "type": "function",
        "name": "slicer_settings",
        "description": "Recommend ELEGOO/Orca-style slicer settings for a material, quality level, nozzle and optional print issue.",
        "parameters": {
            "type": "object",
            "properties": {
                "material": {"type": "string", "description": "PLA, PETG, ABS, ASA, TPU, PC, Nylon..."},
                "quality": {"type": "string", "enum": ["draft", "standard", "high", "ultra"]},
                "printer_type": {"type": "string", "description": "FDM or resin"},
                "printer_model": {"type": "string"},
                "nozzle_size": {"type": "number"},
                "issue": {"type": "string", "description": "Optional problem, e.g. stringing, warping."},
            },
            "required": ["material"],
        },
    },
]

PRINTING_TOOL_HANDLERS: Dict[str, Callable[..., Dict[str, Any]]] = {
    "printer_status": printer_status_tool,
    "printer_files": printer_files_tool,
    "printer_history": printer_history_tool,
    "printer_control": printer_control_tool,
    "printer_gcode": printer_gcode_tool,
    "printer_command": printer_command_tool,
    "gcode_analyze": gcode_analyze_tool,
    "klipper_troubleshoot": klipper_troubleshoot_tool,
    "slicer_settings": slicer_settings_tool,
}
