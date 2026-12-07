"""Native Jarvis desktop UI. Run from the repository root: python desktop_app.py"""
from __future__ import annotations
import os, sys, json, threading
from dotenv import load_dotenv, set_key
from dotenv import load_dotenv
load_dotenv()
from pathlib import Path

from PySide6.QtCore import Qt, QThread, Signal, QTimer
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QLabel,
    QTextEdit, QLineEdit, QPushButton, QTabWidget, QGroupBox, QFormLayout,
    QComboBox, QCheckBox, QMessageBox, QProgressBar
)

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

try:
    from desktop_ai import OllamaJarvis
except Exception as exc:
    raise SystemExit(f"Could not load desktop_ai.py: {exc}")

class ChatWorker(QThread):
    finished_text = Signal(str)
    failed = Signal(str)
    def __init__(self, client, prompt):
        super().__init__()
        self.client, self.prompt = client, prompt
    def run(self):
        try:
            self.finished_text.emit(self.client.ask(self.prompt))
        except Exception as exc:
            self.failed.emit(str(exc))

class VoiceWorker(QThread):
    transcript = Signal(str)
    failed = Signal(str)
    def run(self):
        try:
            from local_voice import listen_once
            self.transcript.emit(listen_once())
        except Exception as exc:
            self.failed.emit(str(exc))

class JarvisWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("J.A.R.V.I.S. — Desktop")
        self.resize(1120, 760)
        self.client = OllamaJarvis()
        self.worker = None
        self.voice_worker = None
        self.telegram = None
        self.telegram_last_error = None
        self._build_ui()
        self.telegram_timer = QTimer(self)
        self.telegram_timer.timeout.connect(self.refresh_telegram_status)
        self.telegram_timer.start(1000)
        self._append("SYSTEM", "JARVIS local assistant initialized. General chat and coding workspace tools are available. Configure Telegram in .env to enable phone access.")

    def _build_ui(self):
        self.setStyleSheet("""
            QMainWindow, QWidget { background:#07111f; color:#d8f3ff; }
            QLabel#title { color:#69dcff; font-size:25px; font-weight:700; letter-spacing:3px; }
            QLabel#sub { color:#6f9bb0; font-size:11px; letter-spacing:2px; }
            QTextEdit { background:#0b1b2c; border:1px solid #17445d; border-radius:9px; padding:12px; color:#d8f3ff; }
            QLineEdit, QComboBox { background:#0b1b2c; border:1px solid #23617a; border-radius:7px; padding:10px; color:#e5f8ff; }
            QPushButton { background:#10384d; border:1px solid #2c9ec1; border-radius:7px; padding:10px 16px; color:#e5f8ff; font-weight:600; }
            QPushButton:hover { background:#16516b; }
            QPushButton:disabled { color:#607987; border-color:#29404d; }
            QGroupBox { border:1px solid #17445d; border-radius:9px; margin-top:12px; padding:12px; font-weight:600; }
            QGroupBox::title { subcontrol-origin:margin; left:12px; padding:0 5px; color:#69dcff; }
            QTabWidget::pane { border:1px solid #17445d; border-radius:8px; }
            QTabBar::tab { background:#0b1b2c; padding:10px 18px; color:#9bc6d8; }
            QTabBar::tab:selected { color:#69dcff; border-bottom:2px solid #35c5ef; }
        """)
        central = QWidget()
        root = QVBoxLayout(central)
        header = QHBoxLayout()
        title_box = QVBoxLayout()
        title = QLabel("J.A.R.V.I.S.")
        title.setObjectName("title")
        subtitle = QLabel("LOCAL INTELLIGENCE  •  DESKTOP CONTROL SYSTEM")
        subtitle.setObjectName("sub")
        title_box.addWidget(title); title_box.addWidget(subtitle)
        header.addLayout(title_box); header.addStretch()
        self.status = QLabel("● LOCAL MODE")
        self.status.setStyleSheet("color:#61e6a5;font-weight:700;")
        header.addWidget(self.status)
        root.addLayout(header)

        self.tabs = QTabWidget()
        chat_tab = QWidget(); chat_layout = QVBoxLayout(chat_tab)
        self.chat = QTextEdit(); self.chat.setReadOnly(True)
        self.chat.setFont(QFont("Consolas", 10))
        chat_layout.addWidget(self.chat)
        entry_row = QHBoxLayout()
        self.entry = QLineEdit(); self.entry.setPlaceholderText("Speak or type a command to Jarvis…")
        self.entry.returnPressed.connect(self.send_text)
        self.send_btn = QPushButton("SEND"); self.send_btn.clicked.connect(self.send_text)
        self.mic_btn = QPushButton("🎙  LISTEN"); self.mic_btn.clicked.connect(self.listen)
        entry_row.addWidget(self.entry, 1); entry_row.addWidget(self.send_btn); entry_row.addWidget(self.mic_btn)
        chat_layout.addLayout(entry_row)
        self.progress = QProgressBar(); self.progress.setRange(0,0); self.progress.hide()
        chat_layout.addWidget(self.progress)
        self.tabs.addTab(chat_tab, "COMMAND")

        settings_tab = QWidget(); settings_layout = QVBoxLayout(settings_tab)
        model_group = QGroupBox("LOCAL AI ENGINE — OLLAMA")
        form = QFormLayout(model_group)
        self.model = QLineEdit(self.client.model)
        self.host = QLineEdit(self.client.host)
        self.speak_check = QCheckBox("Speak Jarvis responses aloud (local system voice)")
        self.speak_check.setChecked(True)
        form.addRow("Model", self.model); form.addRow("Ollama address", self.host); form.addRow("", self.speak_check)
        save = QPushButton("SAVE SETTINGS"); save.clicked.connect(self.save_settings)
        settings_layout.addWidget(model_group)
        settings_layout.addWidget(save, alignment=Qt.AlignLeft)
        voice_group = QGroupBox("VOICE")
        voice_layout = QVBoxLayout(voice_group)
        voice_layout.addWidget(QLabel("Voice input uses local Whisper transcription. First use downloads the selected Whisper model."))
        settings_layout.addWidget(voice_group)
        printer_group = QGroupBox("3D PRINTER CONNECTION")
        printer_form = QFormLayout(printer_group)
        self.moonraker = QLineEdit(os.getenv("MOONRAKER_URL", ""))
        self.moonraker.setPlaceholderText("http://192.168.1.50:7125")
        printer_form.addRow("Moonraker URL", self.moonraker)
        settings_layout.addWidget(printer_group)
        workspace_group = QGroupBox("CODING WORKSPACE")
        workspace_form = QFormLayout(workspace_group)
        self.workspace_path = QLineEdit(os.getenv("JARVIS_WORKSPACE", str(Path.home() / "JarvisWorkspace")))
        workspace_form.addRow("Workspace folder", self.workspace_path)
        settings_layout.addWidget(workspace_group)
        telegram_group = QGroupBox("TELEGRAM — PHONE CONNECTIVITY")
        telegram_layout = QVBoxLayout(telegram_group)
        telegram_layout.addWidget(QLabel("Create a bot with @BotFather, then set TELEGRAM_BOT_TOKEN and TELEGRAM_ALLOWED_USER_IDS in your local .env file. Only your numeric Telegram user ID is authorized."))
        self.telegram_token = QLineEdit(os.getenv("TELEGRAM_BOT_TOKEN", ""))
        self.telegram_token.setEchoMode(QLineEdit.Password)
        self.telegram_token.setPlaceholderText("Paste bot token from @BotFather (stored only in local .env)")
        self.telegram_user_ids = QLineEdit(os.getenv("TELEGRAM_ALLOWED_USER_IDS", ""))
        self.telegram_user_ids.setPlaceholderText("Your numeric Telegram user ID (comma-separated for multiple)")
        telegram_layout.addWidget(QLabel("Bot token (hidden)"))
        telegram_layout.addWidget(self.telegram_token)
        telegram_layout.addWidget(QLabel("Allowed Telegram user IDs"))
        telegram_layout.addWidget(self.telegram_user_ids)
        self.telegram_status = QLabel("Telegram: not connected")
        telegram_layout.addWidget(self.telegram_status)
        telegram_buttons = QHBoxLayout()
        telegram_save = QPushButton("SAVE TELEGRAM CREDENTIALS")
        telegram_save.clicked.connect(self.save_telegram_credentials)
        telegram_start = QPushButton("SAVE & START TELEGRAM")
        telegram_start.clicked.connect(self.start_telegram)
        telegram_buttons.addWidget(telegram_save); telegram_buttons.addWidget(telegram_start)
        telegram_layout.addLayout(telegram_buttons)
        settings_layout.addWidget(telegram_group)
        settings_layout.addStretch()
        self.tabs.addTab(settings_tab, "SETTINGS")
        root.addWidget(self.tabs)
        self.setCentralWidget(central)

    def _append(self, role, text):
        self.chat.append(f'<span style="color:#55c9ef"><b>{role}</b></span><br>{text.replace("&","&amp;").replace("<","&lt;").replace(">","&gt;").replace(chr(10),"<br>")}<br>')

    def _busy(self, value):
        self.send_btn.setDisabled(value); self.mic_btn.setDisabled(value)
        self.progress.setVisible(value)

    def send_text(self):
        prompt = self.entry.text().strip()
        if not prompt or self.worker and self.worker.isRunning(): return
        self.entry.clear()
        self._append("YOU", prompt)
        self._busy(True)
        self.worker = ChatWorker(self.client, prompt)
        self.worker.finished_text.connect(self.on_answer)
        self.worker.failed.connect(self.on_error)
        self.worker.start()

    def on_answer(self, answer):
        self._append("JARVIS", answer)
        self._busy(False)
        if self.speak_check.isChecked():
            threading.Thread(target=self._speak, args=(answer,), daemon=True).start()

    def on_error(self, message):
        self._append("SYSTEM ERROR", message)
        self._busy(False)

    def _speak(self, text):
        try:
            from local_voice import speak
            speak(text)
        except Exception:
            pass

    def listen(self):
        if self.voice_worker and self.voice_worker.isRunning(): return
        self._append("SYSTEM", "Listening for up to 6 seconds…")
        self._busy(True)
        self.voice_worker = VoiceWorker()
        self.voice_worker.transcript.connect(self.on_transcript)
        self.voice_worker.failed.connect(self.on_error)
        self.voice_worker.start()

    def on_transcript(self, text):
        self._busy(False)
        if text.strip():
            self.entry.setText(text.strip())
            self.send_text()
        else:
            self._append("SYSTEM", "No speech detected. Try again.")

    def save_telegram_credentials(self, show_message=True):
        token = self.telegram_token.text().strip()
        user_ids = self.telegram_user_ids.text().strip()
        if not token:
            QMessageBox.warning(self, "Telegram setup", "Paste the bot token from @BotFather first.")
            return False
        ids = [item.strip() for item in user_ids.split(",") if item.strip()]
        if not ids or any(not item.isdigit() for item in ids):
            QMessageBox.warning(self, "Telegram setup", "Enter your numeric Telegram user ID. Multiple IDs may be comma-separated.")
            return False
        env_path = ROOT / ".env"
        env_path.touch(exist_ok=True)
        set_key(str(env_path), "TELEGRAM_BOT_TOKEN", token)
        set_key(str(env_path), "TELEGRAM_ALLOWED_USER_IDS", ",".join(ids))
        os.environ["TELEGRAM_BOT_TOKEN"] = token
        os.environ["TELEGRAM_ALLOWED_USER_IDS"] = ",".join(ids)
        if show_message:
            QMessageBox.information(self, "Telegram setup", "Credentials saved to the local .env file. The token is not sent to GitHub.")
        return True

    def refresh_telegram_status(self):
        if self.telegram is None:
            return
        state = self.telegram.status()
        if state.get("error"):
            error = state["error"]
            self.telegram_status.setText("Telegram: error — " + error[:140])
            if error != self.telegram_last_error:
                self.telegram_last_error = error
                self._append("TELEGRAM ERROR", error)
        elif state.get("running"):
            self.telegram_status.setText("Telegram: connected / polling")
            self.telegram_last_error = None
        elif self.telegram_status.text().startswith("Telegram: starting"):
            self.telegram_status.setText("Telegram: stopped — check the error above")

    def start_telegram(self):
        if not self.save_telegram_credentials(show_message=False):
            return
        try:
            from telegram_bridge import TelegramBridge
            if self.telegram is None:
                self.telegram = TelegramBridge(self.client)
            self.telegram_last_error = None
            self.telegram.start()
            self.telegram_status.setText("Telegram: starting — checking bot connection…")
            self._append("SYSTEM", "Telegram bridge starting. Access is restricted to your configured numeric user IDs.")
        except Exception as exc:
            self.telegram_status.setText("Telegram: not connected")
            QMessageBox.warning(self, "Telegram setup", str(exc))

    def save_settings(self):
        self.client.host = self.host.text().strip() or "http://127.0.0.1:11434"
        self.client.model = self.model.text().strip() or "llama3.2"
        os.environ["OLLAMA_HOST"] = self.client.host
        os.environ["OLLAMA_MODEL"] = self.client.model
        os.environ["MOONRAKER_URL"] = self.moonraker.text().strip()
        os.environ["JARVIS_WORKSPACE"] = self.workspace_path.text().strip()
        env_path = ROOT / ".env"
        env_path.touch(exist_ok=True)
        set_key(str(env_path), "OLLAMA_HOST", self.client.host)
        set_key(str(env_path), "OLLAMA_MODEL", self.client.model)
        set_key(str(env_path), "MOONRAKER_URL", self.moonraker.text().strip())
        set_key(str(env_path), "JARVIS_WORKSPACE", self.workspace_path.text().strip())
        Path(self.workspace_path.text().strip()).expanduser().mkdir(parents=True, exist_ok=True)
        self.client.clear_history()
        QMessageBox.information(self, "Jarvis", "Settings saved to your local .env file. Workspace folder is ready.")

def main():
    app = QApplication(sys.argv)
    window = JarvisWindow()
    window.show()
    sys.exit(app.exec())

if __name__ == "__main__":
    main()
