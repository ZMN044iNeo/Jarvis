"""Optional Telegram remote bridge. Bot access is restricted to TELEGRAM_ALLOWED_USER_IDS."""
from __future__ import annotations
import os, threading, logging

log = logging.getLogger("jarvis.telegram")

class TelegramBridge:
    def __init__(self, assistant):
        self.assistant = assistant
        self.thread = None
        self.application = None
        self.error = None

    def start(self):
        if self.thread and self.thread.is_alive(): return
        token = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
        if not token: raise RuntimeError("Set TELEGRAM_BOT_TOKEN in .env first.")
        allowed = {x.strip() for x in os.getenv("TELEGRAM_ALLOWED_USER_IDS", "").split(",") if x.strip()}
        if not allowed: raise RuntimeError("Set TELEGRAM_ALLOWED_USER_IDS to your numeric Telegram user ID. Empty allowlists are not permitted.")
        if any(not item.isdigit() for item in allowed): raise RuntimeError("Telegram allowlist must contain numeric user IDs only.")
        self.thread = threading.Thread(target=self._run, args=(token, allowed), daemon=True)
        self.thread.start()

    def _run(self, token, allowed):
        try:
            from telegram import Update
            from telegram.ext import Application, CommandHandler, MessageHandler, ContextTypes, filters
            app = Application.builder().token(token).build()
            log.info("Telegram polling bridge initialized for %d authorized user(s)", len(allowed))
            async def start_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
                uid = str(update.effective_user.id)
                if uid not in allowed: return
                await update.message.reply_text("Jarvis remote link is online. Send me a message.")
            async def message_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
                uid = str(update.effective_user.id)
                if uid not in allowed:
                    log.warning("Rejected Telegram user %s", uid)
                    return
                message = (update.message.text or "").strip()
                if not message: return
                await update.message.chat.send_action("typing")
                try:
                    answer = await __import__("asyncio").to_thread(self.assistant.ask, message)
                    for start in range(0, len(answer), 3900):
                        await update.message.reply_text(answer[start:start+3900])
                except Exception as exc:
                    await update.message.reply_text("Jarvis error: " + str(exc)[:1000])
            app.add_handler(CommandHandler("start", start_cmd))
            app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, message_handler))
            self.application = app
            app.run_polling(drop_pending_updates=True)
        except Exception as exc:
            self.error = str(exc)
            log.exception("Telegram bridge stopped")

    def status(self):
        return {"running": bool(self.thread and self.thread.is_alive()), "error": self.error}
