"""عميل بسيط لواجهة Telegram Bot API عبر requests."""
import os

import requests

API_ROOT = "https://api.telegram.org"


class TelegramError(Exception):
    def __init__(self, message, status=None, payload=None):
        super().__init__(message)
        self.status = status
        self.payload = payload or {}


class Telegram:
    def __init__(self, token, session=None, api_root=API_ROOT, timeout=60):
        self.token = (token or "").strip()
        self.session = session or requests.Session()
        self.api_root = api_root.rstrip("/")
        self.timeout = timeout

    def _url(self, method):
        return "%s/bot%s/%s" % (self.api_root, self.token, method)

    def call(self, method, params=None, files=None, timeout=None):
        if not self.token:
            raise TelegramError("لا يوجد توكن للبوت")
        try:
            response = self.session.post(
                self._url(method),
                data=params or {},
                files=files,
                timeout=timeout or self.timeout,
            )
        except requests.RequestException as exc:
            raise TelegramError("تعذر الاتصال بتليجرام: %s" % exc)
        try:
            payload = response.json()
        except ValueError:
            raise TelegramError("رد غير مفهوم من تليجرام (%s)" % response.status_code, response.status_code)
        if not payload.get("ok"):
            description = payload.get("description") or "خطأ غير معروف"
            raise TelegramError(description, response.status_code, payload)
        return payload.get("result")

    # --- الأوامر المستخدمة ---
    def get_me(self):
        return self.call("getMe", timeout=20)

    def get_updates(self, offset=0, timeout=25):
        return self.call(
            "getUpdates",
            {"offset": offset, "timeout": timeout, "allowed_updates": '["message","callback_query"]'},
            timeout=timeout + 15,
        ) or []

    def send_message(self, chat_id, text, reply_markup=None):
        params = {"chat_id": chat_id, "text": text[:4000], "disable_web_page_preview": True}
        if reply_markup is not None:
            import json

            params["reply_markup"] = json.dumps(reply_markup)
        return self.call("sendMessage", params)

    def send_photo(self, chat_id, path, caption=None):
        with open(path, "rb") as handle:
            files = {"photo": (os.path.basename(path), handle, "image/jpeg")}
            params = {"chat_id": chat_id}
            if caption:
                params["caption"] = caption[:1000]
            return self.call("sendPhoto", params, files=files, timeout=120)

    def send_document(self, chat_id, path, caption=None):
        with open(path, "rb") as handle:
            files = {"document": (os.path.basename(path), handle)}
            params = {"chat_id": chat_id}
            if caption:
                params["caption"] = caption[:1000]
            return self.call("sendDocument", params, files=files, timeout=120)

    def answer_callback_query(self, callback_id, text=None):
        params = {"callback_query_id": callback_id}
        if text:
            params["text"] = text[:200]
        return self.call("answerCallbackQuery", params, timeout=20)

    def edit_message_reply_markup(self, chat_id, message_id):
        import json

        return self.call(
            "editMessageReplyMarkup",
            {"chat_id": chat_id, "message_id": message_id, "reply_markup": json.dumps({"inline_keyboard": []})},
            timeout=20,
        )
