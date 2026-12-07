"""Local Ollama adapter with real local system and coding tool execution."""
from __future__ import annotations
import json
import os
import re
import urllib.request
import urllib.error
from pathlib import Path
from dotenv import load_dotenv

load_dotenv()

try:
    from assistant_tools import TOOL_SPECS as WORKSPACE_TOOL_SPECS, dispatch_workspace
except ImportError:
    WORKSPACE_TOOL_SPECS, dispatch_workspace = [], None
try:
    from local_systems import TOOL_SPECS as SYSTEM_TOOL_SPECS, dispatch_system
except ImportError:
    SYSTEM_TOOL_SPECS, dispatch_system = [], None
try:
    from functions import dispatch, get_tool_specs
except ImportError:
    dispatch = get_tool_specs = None

os.environ.setdefault("ENABLE_OS_TOOLS", "False")
os.environ.setdefault("ENABLE_PRINTING_TOOLS", "True")

SYSTEM_PROMPT = """You are J.A.R.V.I.S., a local desktop assistant. Help with conversation, software development, and 3D printing. Use the provided workspace tools for file operations and read-only system tools for diagnostics. Never invent computer specifications, uptime, logs, file listings, or test results. Never claim a file was saved or code was tested unless the corresponding tool result confirms it. Only write files when explicitly asked. Workspace access is restricted to the configured Jarvis workspace. Do not execute arbitrary shell commands. System tools are read-only. For printer actions that change physical state, explain the action and require explicit confirmation first. This local model has no live web access."""

def _health_request(prompt):
    p = prompt.casefold()
    return (
        ("health" in p and any(w in p for w in ("system", "computer", "pc", "full")))
        or ("diagnostic" in p and any(w in p for w in ("system", "computer", "pc")))
        or ("system specs" in p)
        or ("computer specs" in p)
    )

def _workspace_list_request(prompt):
    p = prompt.casefold()
    return any(phrase in p for phrase in (
        "list all files in my coding workspace",
        "list files in my coding workspace",
        "show files in my coding workspace",
        "what files are in my coding workspace",
    ))

def _format_health(data):
    if not isinstance(data, dict) or data.get("error"):
        return "I couldn't complete the live local system check: " + str(data.get("error", "invalid diagnostic data"))
    mem, disk = data.get("memory", {}), data.get("system_drive", {})
    lines = [
        "J.A.R.V.I.S. — LIVE LOCAL SYSTEM HEALTH",
        f"Computer: {data.get('computer', 'Unavailable')}",
        f"Operating system: {data.get('operating_system', 'Unavailable')}",
        f"Python: {data.get('python', 'Unavailable')}",
        f"CPU logical cores: {data.get('cpu_logical_cores', 'Unavailable')}",
        f"CPU usage: {data.get('cpu_usage_percent', 'Unavailable')}%",
        f"RAM: {mem.get('total_gb', 'Unavailable')} GB total; {mem.get('available_gb', 'Unavailable')} GB available; {mem.get('used_percent', 'Unavailable')}% used",
        f"System drive: {disk.get('total_gb', 'Unavailable')} GB total; {disk.get('free_gb', 'Unavailable')} GB free; {disk.get('used_percent', 'Unavailable')}% used",
        "Network adapters:",
    ]
    for item in data.get("network_interfaces", []):
        lines.append(f"- {item.get('name', 'Unknown')}: {'up' if item.get('is_up') else 'down'}")
    ollama = data.get("ollama", {})
    lines.append(f"Ollama: {'reachable' if ollama.get('reachable') else 'not reachable'} at {ollama.get('url', 'local endpoint')}")
    lines.append("All values above came from read-only checks on the PC running Jarvis.")
    return "\\n".join(lines)

class OllamaJarvis:
    def __init__(self, host=None, model=None):
        self.host = (host or os.getenv("OLLAMA_HOST") or "http://127.0.0.1:11434").rstrip("/")
        self.model = model or os.getenv("OLLAMA_MODEL") or "llama3.2"
        self.history = [{"role": "system", "content": SYSTEM_PROMPT}]
        self.max_tool_rounds = 5

    def clear_history(self):
        self.history = [{"role": "system", "content": SYSTEM_PROMPT}]

    def _ollama_tools(self):
        result = list(WORKSPACE_TOOL_SPECS) + list(SYSTEM_TOOL_SPECS)
        if get_tool_specs:
            for spec in get_tool_specs(os.getenv("DEVICE", "windows")):
                if spec.get("type") == "function":
                    fn = spec.get("function", spec)
                    result.append({"type": "function", "function": {
                        "name": fn["name"],
                        "description": fn.get("description", ""),
                        "parameters": fn.get("parameters", {"type": "object", "properties": {}})
                    }})
        return result

    def _post(self, payload):
        req = urllib.request.Request(self.host + "/api/chat",
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"}, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=180) as response:
                return json.loads(response.read().decode("utf-8"))
        except urllib.error.URLError as exc:
            raise RuntimeError(f"Cannot reach Ollama at {self.host}. Start Ollama and ensure the model is installed. Details: {exc}") from exc

    def _dispatch_tool(self, name, args):
        if name.startswith("workspace_") and dispatch_workspace:
            return dispatch_workspace(name, args)
        if name.startswith("system_") and dispatch_system:
            return dispatch_system(name, args)
        if dispatch:
            return json.loads(dispatch(name, args, {"pc_username": os.getenv("PC_USERNAME", "")}))
        return {"error": f"Tool {name} is unavailable."}

    def _parse_text_tool_call(self, content):
        """Some local models print a JSON tool-call instead of using Ollama's tool_calls field."""
        if not content:
            return None
        candidate = content.strip()
        if candidate.startswith("```"):
            candidate = re.sub(r"^\`\`\`(?:json)?\\s*|\\s*\`\`\`$", "", candidate, flags=re.I)
        try:
            obj = json.loads(candidate)
        except (json.JSONDecodeError, TypeError):
            return None
        if not isinstance(obj, dict):
            return None
        name = obj.get("name") or obj.get("tool")
        args = obj.get("parameters") or obj.get("arguments") or obj.get("args") or {}
        if isinstance(name, str) and isinstance(args, dict):
            allowed = {spec["function"]["name"] for spec in self._ollama_tools() if spec.get("type") == "function"}
            if name in allowed:
                return name, args
        return None

    def ask(self, prompt):
        if _health_request(prompt):
            if not dispatch_system:
                return "The local system diagnostic module is missing. Confirm local_systems.py is beside desktop_ai.py and install psutil."
            try:
                return _format_health(dispatch_system("system_overview", {"ollama_host": self.host}))
            except Exception as exc:
                return f"The live system check failed: {type(exc).__name__}: {exc}"

        if _workspace_list_request(prompt):
            if not dispatch_workspace:
                return "The local coding workspace tools are unavailable. Check assistant_tools.py."
            try:
                data = dispatch_workspace("workspace_list", {"path": "."})
                if data.get("error"):
                    return "Workspace check failed: " + data["error"]
                entries = data.get("entries", [])
                if not entries:
                    return f"Your coding workspace is ready and currently empty: {data.get('workspace')}"
                return "Files and folders in your coding workspace (" + data.get("workspace", "") + "):\\n" + "\\n".join(
                    ("[Folder] " if item["type"] == "directory" else "[File] ") + item["name"] for item in entries)
            except Exception as exc:
                return f"Could not list the coding workspace: {type(exc).__name__}: {exc}"

        self.history.append({"role": "user", "content": prompt})
        tools = self._ollama_tools()
        for _ in range(self.max_tool_rounds):
            payload = {"model": self.model, "messages": self.history, "stream": False}
            if tools:
                payload["tools"] = tools
            result = self._post(payload)
            message = result.get("message", {})
            calls = message.get("tool_calls", [])
            if calls:
                self.history.append(message)
                for call in calls:
                    fn = call.get("function", {})
                    name, args = fn.get("name"), fn.get("arguments", {})
                    if isinstance(args, str):
                        try: args = json.loads(args)
                        except json.JSONDecodeError: args = {}
                    try: output = self._dispatch_tool(name or "", args)
                    except Exception as exc: output = {"error": f"{type(exc).__name__}: {exc}"}
                    self.history.append({"role": "tool", "name": name or "unknown", "content": json.dumps(output, default=str)})
                continue

            answer = (message.get("content") or "").strip()
            fallback_call = self._parse_text_tool_call(answer)
            if fallback_call:
                name, args = fallback_call
                try:
                    output = self._dispatch_tool(name, args)
                except Exception as exc:
                    output = {"error": f"{type(exc).__name__}: {exc}"}
                # Feed actual execution result back to the model; never expose raw tool-call JSON.
                self.history.append({"role": "assistant", "content": f"Requested tool: {name}"})
                self.history.append({"role": "user", "content": "Tool execution result (actual): " + json.dumps(output, default=str) + ". Reply naturally and do not claim anything beyond this result."})
                continue

            answer = answer or "I didn't receive a response from the local model."
            self.history.append({"role": "assistant", "content": answer})
            return answer
        return "I stopped after several tool calls to avoid an endless tool loop. Please narrow the request."
