"""Safe local workspace tools for Jarvis. File access is confined to JARVIS_WORKSPACE."""
from __future__ import annotations

import os
import subprocess
from pathlib import Path

def workspace_root() -> Path:
    root = Path(os.getenv("JARVIS_WORKSPACE") or (Path.home() / "JarvisWorkspace")).expanduser().resolve()
    root.mkdir(parents=True, exist_ok=True)
    return root

IGNORE = {".git", ".venv", "venv", "__pycache__", "node_modules", ".idea"}

def _safe_path(relative: str) -> Path:
    root = workspace_root()
    candidate = (root / relative).resolve()
    if candidate != root and root not in candidate.parents:
        raise ValueError("Path is outside the configured Jarvis workspace.")
    return candidate

def list_files(path: str = ".") -> dict:
    folder = _safe_path(path)
    if not folder.exists() or not folder.is_dir():
        return {"error": "Directory does not exist."}
    entries = []
    for item in sorted(folder.iterdir(), key=lambda p: (not p.is_dir(), p.name.lower())):
        if item.name in IGNORE:
            continue
        entries.append({"name": item.name, "type": "directory" if item.is_dir() else "file"})
    return {"workspace": str(workspace_root()), "path": path, "entries": entries[:250]}

def read_file(path: str, max_chars: int = 24000) -> dict:
    target = _safe_path(path)
    if not target.exists() or not target.is_file():
        return {"error": "File does not exist."}
    if target.stat().st_size > 1_000_000:
        return {"error": "File exceeds 1 MB; choose a smaller file."}
    try:
        content = target.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        return {"error": "File is not UTF-8 text."}
    return {"path": path, "content": content[:max_chars], "truncated": len(content) > max_chars}

def write_file(path: str, content: str) -> dict:
    """Write only inside the configured workspace; parent folders are created."""
    target = _safe_path(path)
    if len(content) > 250_000:
        return {"error": "Refusing to write more than 250 KB in one operation."}
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(content, encoding="utf-8")
    return {"saved": True, "path": str(target.relative_to(workspace_root())), "bytes": target.stat().st_size}

def search_files(query: str, path: str = ".") -> dict:
    folder = _safe_path(path)
    if not folder.exists() or not folder.is_dir():
        return {"error": "Directory does not exist."}
    matches = []
    for file in folder.rglob("*"):
        if not file.is_file() or any(part in IGNORE for part in file.parts):
            continue
        try:
            if file.stat().st_size > 500_000:
                continue
            lines = file.read_text(encoding="utf-8").splitlines()
            for number, line in enumerate(lines, 1):
                if query.casefold() in line.casefold():
                    matches.append({"path": str(file.relative_to(workspace_root())), "line": number, "text": line[:300]})
                    if len(matches) >= 100:
                        return {"matches": matches, "truncated": True}
        except (OSError, UnicodeDecodeError):
            continue
    return {"matches": matches, "truncated": False}

def run_check(command: str) -> dict:
    """Run a fixed allowlist of project checks in the configured workspace, without a shell."""
    allowed = {
        "python -m unittest discover": ["python", "-m", "unittest", "discover"],
        "python -m pytest": ["python", "-m", "pytest"],
        "python -m compileall -q .": ["python", "-m", "compileall", "-q", "."],
        "git status": ["git", "status", "--short"],
        "git diff --stat": ["git", "diff", "--stat"],
    }
    if command not in allowed:
        return {"error": "Command not allowed. Supported: " + ", ".join(allowed)}
    root = workspace_root()
    root.mkdir(parents=True, exist_ok=True)
    try:
        result = subprocess.run(allowed[command], cwd=str(root), capture_output=True,
                                text=True, timeout=180, shell=False)
    except subprocess.TimeoutExpired:
        return {"error": "Check timed out after 180 seconds."}
    return {"returncode": result.returncode, "stdout": result.stdout[-12000:], "stderr": result.stderr[-12000:]}

TOOL_SPECS = [
 {"type":"function","function":{"name":"workspace_list","description":"List files and folders in the user's configured coding workspace.","parameters":{"type":"object","properties":{"path":{"type":"string","description":"Relative folder path, default ."}}}}},
 {"type":"function","function":{"name":"workspace_read","description":"Read a UTF-8 text file in the configured coding workspace.","parameters":{"type":"object","properties":{"path":{"type":"string"}},"required":["path"]}}},
 {"type":"function","function":{"name":"workspace_search","description":"Search text inside workspace files.","parameters":{"type":"object","properties":{"query":{"type":"string"},"path":{"type":"string"}},"required":["query"]}}},
 {"type":"function","function":{"name":"workspace_write","description":"Create or replace a UTF-8 text file inside the workspace. Only do this when the user explicitly asks you to create, edit, or save a file; summarize the exact path after writing.","parameters":{"type":"object","properties":{"path":{"type":"string"},"content":{"type":"string"}},"required":["path","content"]}}},
 {"type":"function","function":{"name":"workspace_check","description":"Run an allowlisted project check in the configured workspace: unittest, pytest, compileall, git status, or git diff --stat.","parameters":{"type":"object","properties":{"command":{"type":"string","enum":["python -m unittest discover","python -m pytest","python -m compileall -q .","git status","git diff --stat"]}},"required":["command"]}}}
]

def dispatch_workspace(name: str, args: dict) -> dict:
    if name == "workspace_list": return list_files(args.get("path", "."))
    if name == "workspace_read": return read_file(args["path"])
    if name == "workspace_search": return search_files(args["query"], args.get("path", "."))
    if name == "workspace_write": return write_file(args["path"], args["content"])
    if name == "workspace_check": return run_check(args["command"])
    return {"error": "Unknown workspace tool"}
