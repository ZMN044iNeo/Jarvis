"""
Jarvis function-calling tools.

Original JarvisV3 tools (run_os_command, print, print_stl) plus the 3D-printing
tools ported from ZMN044iNeo/Jarvis (see printing/tools.py).

``get_tool_specs(device)`` returns the tool schemas for the OpenAI realtime
``session.update`` and ``dispatch(name, args, context)`` executes one call.
"""
import json
import os
import subprocess
import time
from typing import Any, Dict, List, Optional

from printing.tools import PRINTING_TOOL_HANDLERS, PRINTING_TOOL_SPECS

BASE_DIR = os.path.dirname(os.path.abspath(__file__))

def run_os_command(command: str) -> str:
    """
    Execute an OS system command and return its output.
    """
    try:
        result = subprocess.run(command, shell=True, capture_output=True, text=True)
        return result.stdout.strip() if result.stdout.strip() else result.stderr.strip()
    except Exception as e:
        return str(e)

def print_message(message: str) -> str:
    """
    Print a message in the terminal and return an acknowledgement.
    """
    print(f"Jarvis Print: {message}")
    return f"Printed: {message}"

def print_stl(stl_file: str, pc_username: str = None) -> str:
    """
    Open an STL file with the default associated application using subprocess.run,
    then click through a series of images to initiate printing.
    
    The STL file path can use environment variables (e.g., %USERPROFILE%) or ~ for home.
    Additionally, if the file path contains "YourUsername", it is replaced with the
    provided pc_username (or the PC_USERNAME environment variable).
    
    Returns a success or error message.
    """
    try:
        # Imported lazily so the rest of Jarvis works on headless machines /
        # systems where pyautogui cannot open a display.
        import pyautogui
        from pyautogui import ImageNotFoundException

        # If a username is provided, use it; otherwise, get it from the environment.
        if pc_username is None:
            pc_username = os.getenv("PC_USERNAME", "YourUsername")
        
        # Replace "YourUsername" placeholder with the actual PC username.
        stl_file = stl_file.replace("YourUsername", pc_username)
        
        # Expand environment variables and user home directory in the provided path.
        stl_file_expanded = os.path.expandvars(stl_file)
        stl_file_expanded = os.path.expanduser(stl_file_expanded)
        print(f"Expanded STL file path: {stl_file_expanded}")
        
        # Check if the file exists
        if not os.path.exists(stl_file_expanded):
            return f"Error: File not found at {stl_file_expanded}"
        
        # Open the STL file using subprocess.run.
        command = f'start "" "{stl_file_expanded}"'
        print(f"Executing command: {command}")
        result = subprocess.run(command, shell=True, capture_output=True, text=True)
        if result.stderr:
            print("Error opening STL file:", result.stderr)
            return f"Error opening STL file: {result.stderr}"
        
        # Wait for the application to open (adjust delay as needed)
        time.sleep(10)
        
        # Define image paths for the printing workflow
        images = [
            os.path.join(BASE_DIR, 'bambu_print', 'slice.jpg'),
            os.path.join(BASE_DIR, 'bambu_print', 'print.jpg'),
            os.path.join(BASE_DIR, 'bambu_print', 'send.jpg'),
        ]
        confidence_threshold = 0.99
        
        for image in images:
            print(f'Waiting for {image}...')
            while True:
                try:
                    location = pyautogui.locateOnScreen(image, confidence=confidence_threshold)
                    if location:
                        x, y = pyautogui.center(location)
                        print(f'Found {image}, clicking at ({x}, {y})')
                        pyautogui.click(x, y)
                        time.sleep(3)  # Pause briefly after each click
                        break
                except ImageNotFoundException:
                    time.sleep(0.5)
        return "STL file printed successfully."
    except Exception as e:
        return f"Error printing STL: {str(e)}"


# ---------------------------------------------------------------------------
# Tool registry used by s2s.py
# ---------------------------------------------------------------------------

def _base_tool_specs(device: str) -> List[Dict[str, Any]]:
    return [
        {
            "type": "function",
            "name": "run_os_command",
            "description": f"Execute an OS system command on the {device}. For example: #open -a 'Google Chrome'",
            "parameters": {
                "type": "object",
                "properties": {
                    "command": {"type": "string", "description": "The OS system command to execute."}
                },
                "required": ["command"],
            },
        },
        {
            "type": "function",
            "name": "print",
            "description": "Print a message in the terminal.",
            "parameters": {
                "type": "object",
                "properties": {
                    "message": {"type": "string", "description": "The message to print in the terminal."}
                },
                "required": ["message"],
            },
        },
        {
            "type": "function",
            "name": "print_stl",
            "description": "Open an STL file in Bambu Studio and click Slice -> Print -> Send to print it on a Bambu Lab printer.",
            "parameters": {
                "type": "object",
                "properties": {
                    "stl_file": {"type": "string", "description": "The path to the STL file to print."}
                },
                "required": ["stl_file"],
            },
        },
    ]


def _env_flag(name: str, default: str = "True") -> bool:
    return os.getenv(name, default).lower() in ("true", "1", "yes")


def get_tool_specs(device: str = "unknown") -> List[Dict[str, Any]]:
    """All tool schemas to send in session.update. Toggle groups via .env."""
    specs: List[Dict[str, Any]] = []
    if _env_flag("ENABLE_OS_TOOLS"):
        specs += _base_tool_specs(device)
    if _env_flag("ENABLE_PRINTING_TOOLS"):
        specs += PRINTING_TOOL_SPECS
    return specs


def dispatch(name: str, args: Optional[Dict[str, Any]], context: Optional[Dict[str, Any]] = None) -> str:
    """
    Execute a tool call and return a JSON string for function_call_output.
    Never raises: errors are returned to the model as {"error": ...}.
    """
    args = args or {}
    context = context or {}
    try:
        if name == "run_os_command":
            if not args.get("command"):
                return json.dumps({"error": "command is required"})
            return json.dumps({"result": run_os_command(args["command"])})
        if name == "print":
            return json.dumps({"result": print_message(args.get("message", ""))})
        if name == "print_stl":
            if not args.get("stl_file"):
                return json.dumps({"error": "stl_file is required"})
            return json.dumps({"result": print_stl(args["stl_file"], context.get("pc_username"))})
        handler = PRINTING_TOOL_HANDLERS.get(name)
        if handler is None:
            return json.dumps({"error": f"Unknown function: {name}"})
        return json.dumps(handler(**args), default=str)
    except TypeError as e:
        return json.dumps({"error": f"Bad arguments for {name}: {e}"})
    except Exception as e:
        return json.dumps({"error": f"{type(e).__name__}: {e}"})
