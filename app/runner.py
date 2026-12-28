"""حلقة قراءة الرسائل من تليجرام في خيط مستقل."""
import threading
import time

from .telegram_api import TelegramError


class BotRunner(threading.Thread):
    def __init__(self, telegram, router, log=None):
        super().__init__(daemon=True)
        self.tg = telegram
        self.router = router
        self.log = log or (lambda msg: None)
        self._stop = threading.Event()
        self.offset = 0
        self.last_error = ""

    def stop(self):
        self._stop.set()

    def run(self):
        self.log("بدأ الاستماع لأوامر تليجرام")
        backoff = 3
        while not self._stop.is_set():
            try:
                updates = self.tg.get_updates(offset=self.offset, timeout=25)
                backoff = 3
                self.last_error = ""
                for update in updates:
                    self.offset = max(self.offset, int(update.get("update_id", 0)) + 1)
                    try:
                        self.router.handle_update(update)
                    except Exception as exc:
                        self.log("خطأ في تنفيذ تحديث: %s" % exc)
            except TelegramError as exc:
                self.last_error = str(exc)
                self.log("تليجرام: %s" % exc)
                if "unauthorized" in str(exc).lower() or "Not Found" in str(exc):
                    self.log("التوكن غلط أو البوت اتمسح. وقفت المحاولة.")
                    return
                self._stop.wait(backoff)
                backoff = min(backoff * 2, 60)
            except Exception as exc:
                self.last_error = str(exc)
                self.log("خطأ غير متوقع: %s" % exc)
                self._stop.wait(backoff)
                backoff = min(backoff * 2, 60)
        self.log("وقفت الاستماع")
