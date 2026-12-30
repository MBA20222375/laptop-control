"""تحكم كامل في الماوس والكيبورد على ويندوز — من غير أي مكتبة خارجية.

بيستخدم واجهات ويندوز نفسها (SendInput / SetCursorPos) عن طريق ctypes،
فمفيش pyautogui ولا أي حاجة تتحمّل زيادة، والبرنامج بيتبني زي ما هو.

الملف ده بيتحمّل عادي على أي نظام، لكن أي دالة فيه بترفض الشغل لو النظام مش ويندوز.
"""
import ctypes
import os
import re
import time

IS_WINDOWS = os.name == "nt"

WHEEL_DELTA = 120

# أعلام إدخال الماوس
MOUSEEVENTF_MOVE = 0x0001
MOUSEEVENTF_LEFTDOWN = 0x0002
MOUSEEVENTF_LEFTUP = 0x0004
MOUSEEVENTF_RIGHTDOWN = 0x0008
MOUSEEVENTF_RIGHTUP = 0x0010
MOUSEEVENTF_MIDDLEDOWN = 0x0020
MOUSEEVENTF_MIDDLEUP = 0x0040
MOUSEEVENTF_WHEEL = 0x0800

INPUT_MOUSE = 0
INPUT_KEYBOARD = 1

KEYEVENTF_EXTENDEDKEY = 0x0001
KEYEVENTF_KEYUP = 0x0002
KEYEVENTF_UNICODE = 0x0004

MAX_STEP = 2000      # أقصى حركة بالبكسل في الأمر الواحد
MAX_SCROLL = 30      # أقصى عدد لفات سكرول في الأمر الواحد
MAX_TEXT = 4000      # أقصى عدد حروف في الأمر الواحد

BUTTONS = {
    "left": (MOUSEEVENTF_LEFTDOWN, MOUSEEVENTF_LEFTUP),
    "right": (MOUSEEVENTF_RIGHTDOWN, MOUSEEVENTF_RIGHTUP),
    "middle": (MOUSEEVENTF_MIDDLEDOWN, MOUSEEVENTF_MIDDLEUP),
}

# أزرار الكيبورد بالأسماء
NAMED_KEYS = {
    "ctrl": 0x11,
    "control": 0x11,
    "shift": 0x10,
    "alt": 0x12,
    "win": 0x5B,
    "windows": 0x5B,
    "enter": 0x0D,
    "return": 0x0D,
    "tab": 0x09,
    "esc": 0x1B,
    "escape": 0x1B,
    "space": 0x20,
    "backspace": 0x08,
    "delete": 0x2E,
    "del": 0x2E,
    "insert": 0x2D,
    "ins": 0x2D,
    "home": 0x24,
    "end": 0x23,
    "pageup": 0x21,
    "pgup": 0x21,
    "pagedown": 0x22,
    "pgdn": 0x22,
    "up": 0x26,
    "down": 0x28,
    "left": 0x25,
    "right": 0x27,
    "printscreen": 0x2C,
    "print": 0x2C,
    "capslock": 0x14,
    "numlock": 0x90,
    "menu": 0x5D,
    "apps": 0x5D,
    "play": 0xB3,
    "pause": 0xB3,
    "playpause": 0xB3,
    "nexttrack": 0xB0,
    "prevtrack": 0xB1,
    "stop": 0xB2,
    "mute": 0xAD,
    "volumeup": 0xAF,
    "volumedown": 0xAE,
    "sleep": 0x5F,
}

# الأزرار اللي ويندوز بيعتبرها "ممتدة" (الأسهم، الإدراج، الحذف...)
EXTENDED_KEYS = {
    0x21, 0x22, 0x23, 0x24, 0x25, 0x26, 0x27, 0x28,
    0x2C, 0x2D, 0x2E, 0x5B, 0x5D, 0x90,
    0xAD, 0xAE, 0xAF, 0xB0, 0xB1, 0xB2, 0xB3,
}


if IS_WINDOWS:
    from ctypes import wintypes

    ULONG_PTR = wintypes.WPARAM

    class MOUSEINPUT(ctypes.Structure):
        _fields_ = [
            ("dx", wintypes.LONG),
            ("dy", wintypes.LONG),
            ("mouseData", wintypes.DWORD),
            ("dwFlags", wintypes.DWORD),
            ("time", wintypes.DWORD),
            ("dwExtraInfo", ULONG_PTR),
        ]

    class KEYBDINPUT(ctypes.Structure):
        _fields_ = [
            ("wVk", wintypes.WORD),
            ("wScan", wintypes.WORD),
            ("dwFlags", wintypes.DWORD),
            ("time", wintypes.DWORD),
            ("dwExtraInfo", ULONG_PTR),
        ]

    class HARDWAREINPUT(ctypes.Structure):
        _fields_ = [
            ("uMsg", wintypes.DWORD),
            ("wParamL", wintypes.WORD),
            ("wParamH", wintypes.WORD),
        ]

    class _INPUTUNION(ctypes.Union):
        _fields_ = [("mi", MOUSEINPUT), ("ki", KEYBDINPUT), ("hi", HARDWAREINPUT)]

    class INPUT(ctypes.Structure):
        _fields_ = [("type", wintypes.DWORD), ("u", _INPUTUNION)]
else:  # على غير ويندوز الملف بيتحمّل بس مفيش تنفيذ
    MOUSEINPUT = KEYBDINPUT = HARDWAREINPUT = _INPUTUNION = INPUT = None


class InputError(Exception):
    """خطأ في إرسال الأمر لويندوز."""


def _user32():
    if not IS_WINDOWS:
        raise InputError("التحكم في الماوس والكيبورد بيشتغل على ويندوز بس")
    return ctypes.windll.user32


def _mouse_input(dx=0, dy=0, flags=0, data=0):
    _user32()
    item = INPUT()
    item.type = INPUT_MOUSE
    item.u.mi = MOUSEINPUT(int(dx), int(dy), int(data) & 0xFFFFFFFF, int(flags), 0, 0)
    return item


def _key_input(vk=0, scan=0, flags=0):
    _user32()
    item = INPUT()
    item.type = INPUT_KEYBOARD
    item.u.ki = KEYBDINPUT(int(vk), int(scan), int(flags), 0, 0)
    return item


def _send(items):
    if not items:
        return
    user32 = _user32()
    array = (INPUT * len(items))(*items)
    sent = user32.SendInput(len(items), array, ctypes.sizeof(INPUT))
    if sent != len(items):
        raise InputError("ويندوز رفض الأمر (SendInput رجع %s من %s)" % (sent, len(items)))


# ---------- الماوس ----------
def move(dx=0, dy=0):
    """حركة نسبية بالبكسل: dx موجب يمين وسالب شمال، dy موجب تحت وسالب فوق."""
    dx = max(-MAX_STEP, min(MAX_STEP, int(dx)))
    dy = max(-MAX_STEP, min(MAX_STEP, int(dy)))
    if not dx and not dy:
        return
    _send([_mouse_input(dx, dy, MOUSEEVENTF_MOVE)])


def move_to(x, y):
    """حركة مطلقة لإحداثيات الشاشة."""
    if not _user32().SetCursorPos(int(x), int(y)):
        raise InputError("ويندوز رفض تحريك الماوس على (%s, %s)" % (x, y))


def position():
    """مكان الماوس الحالي (x, y)."""
    class POINT(ctypes.Structure):
        _fields_ = [("x", ctypes.c_long), ("y", ctypes.c_long)]

    point = POINT()
    if not _user32().GetCursorPos(ctypes.byref(point)):
        raise InputError("مش قادر أقرأ مكان الماوس")
    return point.x, point.y


def click(button="left", count=1):
    down, up = BUTTONS.get(str(button).lower(), BUTTONS["left"])
    count = max(1, min(3, int(count)))
    for index in range(count):
        _send([_mouse_input(0, 0, down)])
        time.sleep(0.01)
        _send([_mouse_input(0, 0, up)])
        if index + 1 < count:
            time.sleep(0.06)


def scroll(amount=3):
    """لفة سكرول: موجب لفوق وسالب لتحت (كل وحدة = لفة واحدة)."""
    amount = max(-MAX_SCROLL, min(MAX_SCROLL, int(amount)))
    if not amount:
        return
    _send([_mouse_input(0, 0, MOUSEEVENTF_WHEEL, amount * WHEEL_DELTA)])


# ---------- الكيبورد ----------
def _vk(token):
    token = str(token).strip().lower()
    if token in NAMED_KEYS:
        return NAMED_KEYS[token]
    if len(token) == 1 and token.isalnum():
        return ord(token.upper())
    match = re.fullmatch(r"f(\d{1,2})", token)
    if match and 1 <= int(match.group(1)) <= 24:
        return 0x70 + int(match.group(1)) - 1
    raise InputError("مش عارف الزرار: %s" % token)


def press(combo):
    """ضغطة أو تركيبة أزرار، زي enter أو ctrl+s أو alt+tab."""
    tokens = [t for t in re.split(r"\+", str(combo).strip().lower()) if t]
    if not tokens:
        raise InputError("محتاج اسم الزرار")
    codes = [_vk(token) for token in tokens]
    try:
        for code in codes:
            _send([_key_input(code, 0, KEYEVENTF_EXTENDEDKEY if code in EXTENDED_KEYS else 0)])
            time.sleep(0.01)
    finally:
        for code in reversed(codes):
            flags = KEYEVENTF_KEYUP | (KEYEVENTF_EXTENDEDKEY if code in EXTENDED_KEYS else 0)
            _send([_key_input(code, 0, flags)])
            time.sleep(0.01)


def type_text(text):
    """كتابة نص أي لغة (عربي/إنجليزي/رموز) حرف حرف بدون ما يعتمد على لغة الكيبورد."""
    data = str(text).replace("\r\n", "\n").replace("\r", "\n").encode("utf-16-le")
    typed = 0
    for index in range(0, len(data), 2):
        code = int.from_bytes(data[index:index + 2], "little")
        if code == 0x0A:
            press("enter")
        elif code == 0x09:
            press("tab")
        else:
            _send(
                [
                    _key_input(0, code, KEYEVENTF_UNICODE),
                    _key_input(0, code, KEYEVENTF_UNICODE | KEYEVENTF_KEYUP),
                ]
            )
            time.sleep(0.004)
        typed += 1
    return typed
