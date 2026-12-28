"""يستقبل رسائل تليجرام، يتأكد من المالك، ويشغل الأمر."""
import time

from . import nlu

DESTRUCTIVE = {"shutdown", "restart", "sleep", "delete", "organize"}
CONFIRM_TTL = 300  # ثواني

WELCOME = """أهلًا 👋 أنا متحكم اللابتوب.

ابعتلي الأمر بالعربي أو الإنجليزي:
«صورة الشاشة» · «افتح كروم» · «اقفل الجهاز» · «البطارية» · «صورة بالكاميرا»

اكتب «الأوامر» تشوف القائمة كلها."""


class Router:
    def __init__(self, config, telegram, actions, log=None, clock=time.time, interpreter=None):
        self.config = config
        self.tg = telegram
        self.actions = actions
        self.log = log or (lambda msg: None)
        self.clock = clock
        self.interpreter = interpreter or self._interpret
        self.pending = {}

    # ---------- التحويل ----------
    def _interpret(self, text):
        return nlu.interpret(
            text,
            api_key=self.config.get("gemini_key", ""),
            model=self.config.get("gemini_model") or nlu.DEFAULT_MODEL,
        )

    # ---------- استقبال ----------
    def handle_update(self, update):
        if not isinstance(update, dict):
            return
        if "message" in update:
            self._on_message(update["message"])
        elif "callback_query" in update:
            self._on_callback(update["callback_query"])

    def _on_message(self, message):
        chat = message.get("chat") or {}
        sender = message.get("from") or {}
        chat_id = chat.get("id")
        user_id = sender.get("id")
        text = (message.get("text") or "").strip()
        if chat_id is None or user_id is None:
            return
        if chat.get("type") != "private":
            self._say(chat_id, "أنا بشتغل في المحادثة الخاصة بس، مش في الجروبات.")
            return
        owner = int(self.config.get("owner_id") or 0)
        if not owner:
            self._say(
                chat_id,
                "الآيدي بتاعك على تليجرام: %s\n\nافتح البرنامج على اللابتوب وحطه في خانة «آيدي المالك» واضغط حفظ." % user_id,
            )
            return
        if int(user_id) != owner:
            # أي حد غير المالك بيتجاهل تمامًا: مفيش رد ولا تنفيذ
            self.log("تجاهلت رسالة من مستخدم غير مصرح: %s" % user_id)
            return
        if not text:
            self._say(chat_id, "ابعتلي أمر مكتوب.")
            return
        lowered = text.lower()
        if lowered in ("/start", "start", "ابدا", "ابدأ"):
            self._say(chat_id, WELCOME)
            return
        if lowered in ("/id", "id", "الايدي", "الآيدي"):
            self._say(chat_id, "الآيدي بتاعك: %s" % user_id)
            return
        self._dispatch(chat_id, text)

    def _dispatch(self, chat_id, text):
        intent = self.interpreter(text)
        action = intent.get("action", "unknown")
        args = dict(intent.get("args") or {})
        self.log("أمر: %s → %s %s" % (text, action, args))
        if action == "unknown":
            self._say(chat_id, "مش فاهم الأمر ده.\n\n" + self.actions.help()["text"])
            return
        needs_confirm = action in DESTRUCTIVE and self.config.get("confirm_destructive", True)
        try:
            result = self._run(action, args, confirm=not needs_confirm)
        except Exception as exc:  # كل خطأ يرجع للمستخدم بالعربي
            self._say(chat_id, "ماحصلش: %s" % exc)
            return
        if needs_confirm and result.get("preview"):
            token = str(int(self.clock() * 1000))
            self.pending[token] = {"action": action, "args": args, "at": self.clock()}
            self._say(
                chat_id,
                result["text"] + "\n\nمتأكد؟",
                reply_markup={
                    "inline_keyboard": [
                        [
                            {"text": "✅ تأكيد", "callback_data": "ok:" + token},
                            {"text": "❌ إلغاء", "callback_data": "no:" + token},
                        ]
                    ]
                },
            )
            return
        self._deliver(chat_id, result)

    def _run(self, action, args, confirm):
        handler = getattr(self.actions, action, None)
        if handler is None:
            raise ValueError("الأمر %s مش موجود" % action)
        return handler(confirm=confirm, **args)

    def _deliver(self, chat_id, result):
        text = result.get("text") or "تم"
        photo = result.get("photo")
        if photo:
            try:
                self.tg.send_photo(chat_id, photo, caption=text[:900])
                return
            except Exception as exc:
                self.log("فشل إرسال الصورة: %s" % exc)
        self._say(chat_id, text)

    def _say(self, chat_id, text, reply_markup=None):
        try:
            self.tg.send_message(chat_id, text, reply_markup=reply_markup)
        except Exception as exc:
            self.log("فشل إرسال رسالة: %s" % exc)

    # ---------- أزرار التأكيد ----------
    def _on_callback(self, callback):
        sender = callback.get("from") or {}
        data = callback.get("data") or ""
        callback_id = callback.get("id")
        owner = int(self.config.get("owner_id") or 0)
        message = callback.get("message") or {}
        chat_id = (message.get("chat") or {}).get("id")
        if not owner or int(sender.get("id") or 0) != owner:
            try:
                self.tg.answer_callback_query(callback_id, "مش مصرح")
            except Exception:
                pass
            return
        if ":" not in data:
            return
        verdict, token = data.split(":", 1)
        entry = self.pending.pop(token, None)
        if not entry:
            try:
                self.tg.answer_callback_query(callback_id, "انتهت صلاحية الطلب")
            except Exception:
                pass
            return
        if self.clock() - entry["at"] > CONFIRM_TTL:
            try:
                self.tg.answer_callback_query(callback_id, "انتهت صلاحية الطلب")
            except Exception:
                pass
            return
        try:
            self.tg.answer_callback_query(callback_id, "تم")
        except Exception:
            pass
        if chat_id is not None and message.get("message_id"):
            try:
                self.tg.edit_message_reply_markup(chat_id, message["message_id"])
            except Exception:
                pass
        if verdict != "ok":
            if chat_id is not None:
                self._say(chat_id, "تمام، لغيت الأمر.")
            return
        try:
            result = self._run(entry["action"], entry["args"], confirm=True)
        except Exception as exc:
            if chat_id is not None:
                self._say(chat_id, "ماحصلش: %s" % exc)
            return
        if chat_id is not None:
            self._deliver(chat_id, result)
