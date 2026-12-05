"""
3D-printing skills for the standalone Jarvis app.

Ported from ZMN044iNeo/Jarvis (``.agents/skills/*``) with no Base44 runtime
dependency. Every module is pure standard-library Python and can still be run
as a CLI, e.g. ``python -m printing.moonraker_api --status``.

``printing.tools`` holds the thin, JSON-friendly wrappers that Jarvis exposes to
the OpenAI realtime model through function calling (see ``functions.py``).
"""

__all__ = [
    "moonraker_api",
    "klipper_troubleshoot",
    "gcode_analyze",
    "elegoo_slicer_guide",
    "telegram_commands",
    "tools",
]
