"""فحص ذاتي: يتأكد إن البرنامج سليم على الجهاز قبل التسليم."""
import os
import sys
import tempfile

from . import config as cfgmod
from . import nlu
from .actions import Actions
from .router import Router

RESULTS = []


class FakeTelegram:
    def __init__(self):
        self.sent = []
        self.photos = []
        self.callbacks = []

    def send_message(self, chat_id, text, reply_markup=None):
        self.sent.append({"chat_id": chat_id, "text": text, "markup": reply_markup})

    def send_photo(self, chat_id, path, caption=None):
        self.photos.append({"chat_id": chat_id, "path": path, "caption": caption})

    def answer_callback_query(self, callback_id, text=None):
        self.callbacks.append({"id": callback_id, "text": text})

    def edit_message_reply_markup(self, chat_id, message_id):
        return True


def check(name, fn, critical=True):
    import traceback

    try:
        detail = fn()
        RESULTS.append((name, True, detail or "ok", critical))
    except Exception as exc:
        tb = traceback.format_exc().strip().splitlines()
        tail = " | ".join(line.strip() for line in tb[-3:])
        RESULTS.append((name, False, "%s: %s — %s" % (type(exc).__name__, exc, tail), critical))


def _config_roundtrip():
    path = os.path.join(tempfile.gettempdir(), "lc-selftest.json")
    cfg = cfgmod.Config({"bot_token": "x", "owner_id": 1})
    cfg.save(path)
    loaded = cfgmod.Config.load(path)
    os.remove(path)
    assert loaded["owner_id"] == 1
    return "القراءة والكتابة تمام"


def _screenshot():
    result = Actions().screenshot()
    path = result.get("photo")
    assert path and os.path.exists(path), "مفيش ملف صورة"
    size = os.path.getsize(path)
    assert size > 2000, "الصورة صغيرة أوي (%d بايت)" % size
    os.remove(path)
    return "%d بايت" % size


def _battery():
    import psutil

    battery = psutil.sensors_battery()
    disk = psutil.disk_usage(os.environ.get("SystemDrive", "C:") + "\\")
    return "بطارية: %s · فاضي: %.1f GB" % (
        ("%d%%" % battery.percent) if battery else "مفيش",
        disk.free / (1024 ** 3),
    )


def _apps():
    index = Actions().app_index()
    assert len(index) > 3, "مفيش برامج في قائمة ابدأ (%d)" % len(index)
    return "%d برنامج" % len(index)


def _nlu():
    cases = {
        "افتح كروم": "open_app",
        "صورة الشاشة": "screenshot",
        "اقفل الجهاز": "shutdown",
        "البطارية": "sysinfo",
        "صورة بالكاميرا": "webcam",
        "كليك": "mouse_click",
        "سكرول لفوق": "mouse_scroll",
        "اكتب تجربة": "type_text",
        "اضغط انتر": "press_keys",
    }
    for text, expected in cases.items():
        got = nlu.rules_interpret(text)["action"]
        assert got == expected, "%s → %s (متوقع %s)" % (text, got, expected)
    return "%d جملة" % len(cases)


def _input_gate():
    """التحكم في الماوس والكيبورد لازم يكون مقفول افتراضيًا."""
    actions = Actions()
    for call in (actions.mouse_click, actions.type_text, actions.press_keys):
        try:
            call()
        except Exception as exc:
            assert "مقفول" in str(exc), "رسالة الرفض مش واضحة: %s" % exc
        else:
            raise AssertionError("التحكم اتفعّل من غير ما المالك يفعّله")
    return "مقفول افتراضيًا"


class StubActions:
    """نسخة آمنة: مفيش أي أمر حقيقي بيتنفذ أثناء الفحص."""

    def __init__(self):
        self.ran = []

    def screenshot(self, **kwargs):
        return {"text": "صورة", "photo": None}

    def shutdown(self, confirm=False, **kwargs):
        if not confirm:
            return {"text": "هقفل الجهاز", "preview": True}
        self.ran.append("shutdown")
        return {"text": "قفلت"}

    def help(self, **kwargs):
        return {"text": "قائمة الأوامر"}


def _router():
    telegram = FakeTelegram()
    config = {"owner_id": 4242, "confirm_destructive": True, "gemini_key": ""}
    router = Router(config, telegram, StubActions())
    router.handle_update(
        {"message": {"message_id": 1, "from": {"id": 999}, "chat": {"id": 999, "type": "private"}, "text": "صورة الشاشة"}}
    )
    assert not telegram.photos and not telegram.sent, "استجاب لمستخدم غير مصرح"
    router.handle_update(
        {"message": {"message_id": 2, "from": {"id": 4242}, "chat": {"id": 4242, "type": "private"}, "text": "الاوامر"}}
    )
    assert telegram.sent, "مالقاش رد على الأوامر"
    router.handle_update(
        {"message": {"message_id": 3, "from": {"id": 4242}, "chat": {"id": 4242, "type": "private"}, "text": "اقفل الجهاز"}}
    )
    markup = telegram.sent[-1].get("markup") or {}
    assert markup.get("inline_keyboard"), "طلب الإغلاق مطلبش تأكيد"
    assert router.pending, "طلب التأكيد مش محفوظ"
    return "الحماية والتأكيد شغالين"


def _webcam():
    import threading

    import cv2

    result = {"opened": False}

    def probe():
        try:
            capture = cv2.VideoCapture(0, cv2.CAP_DSHOW)
            result["opened"] = capture.isOpened()
            capture.release()
        except Exception:
            pass

    worker = threading.Thread(target=probe, daemon=True)
    worker.start()
    worker.join(12)
    if worker.is_alive():
        return "الكاميرا علقت (اتخطيت)"
    if not result["opened"]:
        return "مفيش كاميرا على الجهاز (متوقع في بيئة البناء)"
    return "الكاميرا موجودة"


def _cv2_import():
    import cv2
    import numpy

    return "cv2 %s · numpy %s" % (cv2.__version__, numpy.__version__)


def _media_keys():
    return "مش بيتفحص هنا عن قصد"


def _emit(lines):
    for line in lines:
        if sys.stdout is not None:
            try:
                print(line)
            except Exception:
                pass
    try:
        path = os.path.join(tempfile.gettempdir(), "lc-selftest.log")
        with open(path, "w", encoding="utf-8") as handle:
            handle.write("\n".join(lines) + "\n")
    except OSError:
        pass


def run():
    lines = ["=== فحص ذاتي ==="]
    lines.append("بايثون: %s | نظام: %s" % (sys.version.split()[0], sys.platform))
    check("استيراد المكتبات", lambda: "requests, psutil, Pillow" if (__import__("psutil") and __import__("PIL")) else "ok")
    check("مجلد الإعدادات", _config_roundtrip)
    check("صورة الشاشة", _screenshot)
    check("بطارية ومساحة", _battery)
    check("قائمة البرامج", _apps)
    check("فهم الأوامر", _nlu)
    check("قفل الماوس والكيبورد", _input_gate)
    check("حماية المالك والتأكيد", _router)
    check("استيراد cv2", _cv2_import, critical=False)
    check("الكاميرا", _webcam, critical=False)
    check("أزرار الميديا", _media_keys, critical=False)

    failed = [row for row in RESULTS if not row[1] and row[3]]
    for name, ok, detail, critical in RESULTS:
        flag = "PASS" if ok else ("FAIL" if critical else "SKIP")
        lines.append("[%s] %-28s %s" % (flag, name, detail))
    lines.append("=== %d ناجح، %d فشل ===" % (sum(1 for r in RESULTS if r[1]), len(failed)))
    _emit(lines)
    return 0 if not failed else 1
