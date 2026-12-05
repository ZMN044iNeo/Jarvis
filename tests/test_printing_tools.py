"""
Smoke tests for the ported printing tools. Run: python -m unittest discover tests
A tiny fake Moonraker server is started on localhost; no printer needed.
"""
import json
import os
import sys
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import functions  # noqa: E402
from printing import tools  # noqa: E402

CALLS = []


class FakeMoonraker(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _send(self, result):
        body = json.dumps({"result": result}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        CALLS.append(("GET", self.path))
        if self.path.startswith("/printer/info"):
            self._send({"state": "ready", "hostname": "fake"})
        elif self.path.startswith("/printer/objects/query"):
            self._send({"status": {"extruder": {"temperature": 210.0, "target": 210.0},
                                   "heater_bed": {"temperature": 60.0, "target": 60.0},
                                   "print_stats": {"state": "printing", "filename": "cube.gcode"},
                                   "display_status": {"progress": 0.42}}})
        elif self.path.startswith("/server/files/list"):
            self._send([{"path": "cube.gcode"}, {"path": "benchy.gcode"}])
        else:
            self._send({})

    def do_POST(self):
        CALLS.append(("POST", self.path))
        self._send("ok")


class PrintingToolsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = HTTPServer(("127.0.0.1", 0), FakeMoonraker)
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()
        os.environ["MOONRAKER_URL"] = f"http://127.0.0.1:{cls.server.server_port}"

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()

    def test_status(self):
        out = tools.printer_status_tool("temperatures")
        self.assertEqual(out["status"], "success")
        self.assertEqual(out["result"]["temperatures"]["extruder"]["actual"], 210.0)

    def test_files(self):
        out = tools.printer_files_tool()
        self.assertEqual(out["result"], ["cube.gcode", "benchy.gcode"])

    def test_control_requires_confirm(self):
        CALLS.clear()
        out = tools.printer_control_tool("cancel")
        self.assertEqual(out["status"], "needs_confirmation")
        self.assertFalse([c for c in CALLS if c[0] == "POST"])
        out = tools.printer_control_tool("cancel", confirm=True)
        self.assertEqual(out["status"], "success")
        self.assertIn(("POST", "/printer/print/cancel"), CALLS)

    def test_natural_language_command(self):
        out = tools.printer_command_tool("preheat pla")
        self.assertEqual(out["status"], "needs_confirmation")
        out = tools.printer_command_tool("what's the temperature?")
        self.assertEqual(out["status"], "success")

    def test_not_configured(self):
        saved = os.environ.pop("MOONRAKER_URL")
        try:
            self.assertEqual(tools.printer_status_tool()["status"], "error")
        finally:
            os.environ["MOONRAKER_URL"] = saved

    def test_offline_skills(self):
        self.assertEqual(tools.slicer_settings_tool("PETG", issue="stringing")["status"], "success")
        diag = tools.klipper_troubleshoot_tool("MCU 'mcu' shutdown: ADC out of range")
        self.assertGreater(diag["result"]["total_matches"], 0)
        gcode = ";FLAVOR:Klipper\nM140 S60\nM104 S210\nG28\nG1 X10 Y10 E1 F1500\nG1 X20 Y10 E2\nM104 S0\nM140 S0\nM84\n"
        with tempfile.NamedTemporaryFile("w", suffix=".gcode", delete=False) as f:
            f.write(gcode)
        try:
            self.assertEqual(tools.gcode_analyze_tool(f.name)["status"], "success")
        finally:
            os.unlink(f.name)

    def test_dispatch_and_specs(self):
        names = {t["name"] for t in functions.get_tool_specs("linux")}
        for n in ("run_os_command", "print_stl", "printer_status", "gcode_analyze", "slicer_settings"):
            self.assertIn(n, names)
        out = json.loads(functions.dispatch("printer_status", {}))
        self.assertEqual(out["status"], "success")
        self.assertIn("error", json.loads(functions.dispatch("nope", {})))
        self.assertIn("error", json.loads(functions.dispatch("slicer_settings", {"bogus": 1})))


if __name__ == "__main__":
    unittest.main()
