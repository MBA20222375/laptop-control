"""تحويل كلام المستخدم (عربي أو إنجليزي) إلى أمر من أوامر التطبيق.

مسارين:
1) تحليل بالكلمات المفتاحية - يعمل بدون إنترنت وبدون أي مفتاح، ومجانًا.
2) تحليل بالذكاء الاصطناعي عبر Google Gemini (اختياري، الطبقة المجانية).
   لو المفتاح غلط أو الشبكة وقعت، يرجع تلقائيًا للكلمات المفتاحية.
"""
import json
import re
from urllib.parse import quote

DEFAULT_MODEL = "gemini-3.5-flash-lite"
FALLBACK_MODELS = ["gemini-3.5-flash-lite", "gemini-2.5-flash-lite", "gemini-3-flash"]
GEMINI_URL = "https://generativelanguage.googleapis.com/v1beta/models/%s:generateContent"

ACTIONS = [
    "open_app",
    "close_app",
    "screenshot",
    "lock",
    "shutdown",
    "restart",
    "sleep",
    "run_script",
    "list_scripts",
    "list_files",
    "organize",
    "delete",
    "sysinfo",
    "webcam",
    "media",
    "volume_up",
    "volume_down",
    "volume_mute",
    "mouse_move",
    "mouse_click",
    "mouse_scroll",
    "type_text",
    "press_keys",
    "help",
]

_DIACRITICS = re.compile(r"[\u0610-\u061A\u064B-\u0652\u0670\u0640]")
_SPACES = re.compile(r"\s+")


def normalize(text):
    t = (text or "").strip().lower()
    t = _DIACRITICS.sub("", t)
    for src, dst in (("أ", "ا"), ("إ", "ا"), ("آ", "ا"), ("ى", "ي"), ("ة", "ه"), ("ؤ", "و"), ("ئ", "ي")):
        t = t.replace(src, dst)
    t = re.sub(r"[^\w\s\\/:.\-]", " ", t)
    t = _SPACES.sub(" ", t)
    return t.strip()


def _find_path(text):
    match = re.search(r"([a-z]:\\[^\s]+|~[^\s]*|\\\\[^\s]+)", text)
    return match.group(1) if match else ""


def _after(norm, triggers):
    for trigger in triggers:
        idx = norm.find(trigger)
        if idx >= 0:
            rest = norm[idx + len(trigger):].strip(" :،.")
            if rest:
                return rest
    return ""


# (الأمر، أنماط، كلمات تدل على الهدف)
_RULES = [
    ("shutdown", [r"\bاطفي\b", r"اقفل الجهاز", r"قفل الجهاز", r"غلق الجهاز", r"shutdown", r"shut down", r"turn off", r"power off"], ["الجهاز", "اللابتوب", "laptop", "pc", "computer"]),
    ("restart", [r"ريستارت", r"restart", r"reboot", r"اعاده تشغيل", r"عيد تشغيل"], []),
    ("sleep", [r"وضع السكون", r"\bsleep\b", r"standby", r"سبات", r"هيبرنيت", r"hibernate"], []),
    ("lock", [r"^قفل$", r"اقفل الشاشه", r"قفل الشاشه", r"اقفل الكمبيوتر", r"\block\b", r"قفل الجهاز فورا"], []),
    ("screenshot", [r"سكرين", r"صوره الشاشه", r"صور الشاشه", r"صوره للشاشه", r"صوره من الشاشه", r"screenshot", r"screen shot", r"^صوره$", r"^صور$", r"شاشه"], []),
    ("webcam", [r"كاميرا", r"كاميره", r"webcam", r"web cam", r"camera", r"صوره بيا"], []),
    ("sysinfo", [r"بطاري", r"مساحه", r"مساحة", r"\bbattery\b", r"\bdisk\b", r"\bram\b", r"رام", r"حاله الجهاز", r"sysinfo", r"uptime", r"مواصفات الجهاز", r"الجهاز عامل ايه"], []),
    ("volume_mute", [r"اكتم", r"\bكتم\b", r"mute"], []),
    ("volume_up", [r"علي الصوت", r"ارفع الصوت", r"زود الصوت", r"volume up", r"louder"], []),
    ("volume_down", [r"وطي الصوت", r"اخفض الصوت", r"قلل الصوت", r"volume down", r"quieter"], []),
    ("media", [r"وقف الموسيقي", r"شغل الموسيقي", r"وقف الفيديو", r"play pause", r"\bpause\b", r"\bmedia\b", r"ميديا", r"وقف التشغيل", r"كمل التشغيل"], []),
    ("mouse_move", [r"حرك الماوس", r"حرك ماوس", r"انقل الماوس", r"موشر الماوس", r"move (the )?mouse", r"mouse move"], []),
    ("mouse_click", [r"كليك", r"\bclick\b", r"دوس الماوس", r"دوسه الماوس", r"ضغطه بالماوس", r"كلك"], []),
    ("mouse_scroll", [r"سكرول", r"\bscroll\b", r"عجله الماوس", r"لفه الماوس"], []),
    ("press_keys", [r"^اضغط", r"\bاضغط\b", r"^دوس", r"\bدوس\b", r"^press\b", r"\bpress\b", r"هوت كي", r"hotkey", r"hot key", r"اختصار الكيبورد"], []),
    ("type_text", [r"^اكتب", r"\bاكتب\b", r"اكتبلي", r"^type\b", r"\btype\b", r"\bwrite\b"], []),
    ("list_scripts", [r"السكربتات", r"الاسكربتات", r"list scripts", r"scripts"], []),
    ("run_script", [r"شغل سكربت", r"نفذ سكربت", r"run script"], []),
    ("list_files", [r"اعرض الملفات", r"الملفات في", r"list files", r"^ls\b", r"قائمه الملفات", r"وريني الملفات"], []),
    ("organize", [r"رتب", r"نظم", r"organize", r"فرز"], []),
    ("delete", [r"امسح", r"احذف", r"امسحي", r"\bdelete\b", r"\bremove\b", r"شيل ملف"], []),
    ("close_app", [r"اقفل برنامج", r"اقفل التطبيق", r"اقفل \w+", r"close \w+", r"kill \w+"], ["اقفل", "close", "kill"]),
    ("open_app", [r"افتح \w+", r"شغل برنامج", r"شغل \w+", r"open \w+", r"launch \w+", r"start \w+"], ["افتح", "شغل", "open", "launch", "start"]),
    ("help", [r"مساعده", r"\bhelp\b", r"الاوامر", r"commands", r"بتعرف تعمل ايه"], []),
]

# ترتيب الفحص: الأوامر الأكثر تحديدًا أولًا
_ORDER = [
    "run_script",
    "list_scripts",
    "list_files",
    "organize",
    "delete",
    "shutdown",
    "restart",
    "sleep",
    "lock",
    "webcam",
    "screenshot",
    "sysinfo",
    "volume_mute",
    "volume_up",
    "volume_down",
    "media",
    "mouse_move",
    "mouse_click",
    "mouse_scroll",
    "press_keys",
    "type_text",
    "close_app",
    "open_app",
    "help",
]

FOLDER_WORDS = {
    "التنزيلات": "downloads",
    "تنزيلات": "downloads",
    "downloads": "downloads",
    "الديسكتوب": "desktop",
    "ديسكتوب": "desktop",
    "desktop": "desktop",
    "المستندات": "documents",
    "مستندات": "documents",
    "documents": "documents",
    "الصور": "pictures",
    "pictures": "pictures",
    "الفيديوهات": "videos",
    "videos": "videos",
    "الموسيقى": "music",
    "music": "music",
}


def _find_folder(norm):
    for word, key in FOLDER_WORDS.items():
        if word in norm:
            return key
    return ""


# ---------- الماوس والكيبورد ----------
INPUT_ACTIONS = ("mouse_move", "mouse_click", "mouse_scroll", "press_keys", "type_text")

TYPE_TRIGGERS = ["اكتبلي", "اكتب لي", "اكتب", "type", "write"]
PRESS_TRIGGERS = ["اضغط علي", "اضغط على", "اضغط", "دوس علي", "دوس على", "دوس", "press", "هوت كي", "hotkey"]

# أسماء الأزرار بالعربي والإنجليزي -> اسم موحد
KEY_WORDS = {
    "كنترول": "ctrl",
    "control": "ctrl",
    "ctrl": "ctrl",
    "شيفت": "shift",
    "shift": "shift",
    "الت": "alt",
    "الت جر": "altgr",
    "altgr": "altgr",
    "alt": "alt",
    "فوز": "win",
    "ويندوز": "win",
    "win": "win",
    "windows": "win",
    "انتر": "enter",
    "إنتر": "enter",
    "enter": "enter",
    "return": "enter",
    "تاب": "tab",
    "tab": "tab",
    "مسافه": "space",
    "مسافة": "space",
    "space": "space",
    "اسكيب": "esc",
    "escape": "esc",
    "esc": "esc",
    "باك سبيس": "backspace",
    "backspace": "backspace",
    "دليت": "delete",
    "delete": "delete",
    "هوم": "home",
    "home": "home",
    "اند": "end",
    "end": "end",
    "بيج اب": "pageup",
    "pageup": "pageup",
    "بيج داون": "pagedown",
    "pagedown": "pagedown",
    "فوق": "up",
    "اعلي": "up",
    "up": "up",
    "تحت": "down",
    "down": "down",
    "يمين": "right",
    "right": "right",
    "شمال": "left",
    "يسار": "left",
    "left": "left",
}

_AR_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789")


def _numbers(norm):
    return [int(value) for value in re.findall(r"-?\d+", norm.translate(_AR_DIGITS))]


def _after_raw(text, triggers):
    """بيرجع النص اللي بعد كلمة مفتاحية من الرسالة الأصلية (من غير تغيير حروفها)."""
    lowered = (text or "").lower()
    for trigger in triggers:
        index = lowered.find(trigger.lower())
        if index >= 0:
            rest = (text or "")[index + len(trigger):]
            rest = rest.strip().strip(":،.-\u0640\n\t \"'«»")
            if rest:
                return rest
    return ""


def _combo(raw):
    """يحول «ctrl و s» أو «كنترول + s» إلى ctrl+s."""
    tokens = [t for t in re.split(r"[\s,+\-/]+|(?<=\s)و(?=\s)", (raw or "").lower()) if t]
    return "+".join(KEY_WORDS.get(token, token) for token in tokens if token not in KEY_FILLER)


KEY_FILLER = {"و", "زرار", "الزرار", "مفتاح", "المفتاح", "button", "key", "علي", "على", "كيبورد", "الكيبورد"}


def _move_args(norm):
    horizontal = ""
    if any(word in norm for word in ("شمال", "يسار", "left")):
        horizontal = "left"
    elif any(word in norm for word in ("يمين", "right")):
        horizontal = "right"
    vertical = ""
    if any(word in norm for word in ("فوق", "اعلي", "up")):
        vertical = "up"
    elif any(word in norm for word in ("تحت", "down")):
        vertical = "down"
    values = _numbers(norm)
    dx = dy = 0
    if horizontal:
        step = abs(values.pop(0)) if values else 60
        dx = -step if horizontal == "left" else step
    if vertical:
        step = abs(values.pop(0)) if values else 60
        dy = -step if vertical == "up" else step
    if not horizontal and not vertical:
        dx = values.pop(0) if values else 0
        dy = values.pop(0) if values else 0
    return {"dx": dx, "dy": dy}


def _input_args(action, norm, text):
    """وسائط أوامر الماوس والكيبورد، أو None لو الأمر ناقص."""
    if action == "mouse_move":
        return _move_args(norm)
    if action == "mouse_click":
        button = "left"
        if any(word in norm for word in ("يمين", "right")):
            button = "right"
        elif any(word in norm for word in ("وسط", "middle", "عجله")):
            button = "middle"
        count = 2 if any(word in norm for word in ("دبل", "double", "مرتين")) else 1
        return {"button": button, "count": count}
    if action == "mouse_scroll":
        values = _numbers(norm)
        steps = values[0] if values else 3
        if any(word in norm for word in ("تحت", "down")):
            steps = -abs(steps)
        else:
            steps = abs(steps)
        return {"amount": steps}
    if action == "press_keys":
        combo = _combo(_after_raw(text, PRESS_TRIGGERS))
        return {"keys": combo} if combo else None
    if action == "type_text":
        value = _after_raw(text, TYPE_TRIGGERS)
        return {"text": value} if value else None
    return None



def rules_interpret(text):
    norm = normalize(text)
    if not norm:
        return {"action": "help", "args": {}, "source": "rules"}
    table = {name: (patterns, targets) for name, patterns, targets in _RULES}
    for action in _ORDER:
        patterns, targets = table[action]
        for pattern in patterns:
            if re.search(pattern, norm):
                if action in INPUT_ACTIONS:
                    extra = _input_args(action, norm, text)
                    if extra is None:
                        continue
                    return {"action": action, "args": extra, "source": "rules"}
                args = {}
                path = _find_path(norm)
                if path:
                    args["path"] = path
                elif action in ("list_files", "organize", "delete"):
                    folder = _find_folder(norm)
                    if folder:
                        args["path"] = folder
                if action in ("open_app", "close_app"):
                    name = _after(norm, targets) or _after(norm, [pattern.strip("\\b^$ ").replace("\\w+", "")])
                    name = re.sub(r"^(برنامج|التطبيق|app)\s+", "", name).strip()
                    if name:
                        args["name"] = name
                    else:
                        continue
                if action == "run_script":
                    name = _after(norm, ["شغل سكربت", "نفذ سكربت", "run script"])
                    if name:
                        args["name"] = name
                return {"action": action, "args": args, "source": "rules"}
    return {"action": "unknown", "args": {}, "source": "rules"}


_SYSTEM = """أنت محول أوامر. مهمتك تحويل جملة المستخدم إلى JSON فقط، بدون أي شرح.
الأوامر المتاحة (action):
open_app, close_app, screenshot, lock, shutdown, restart, sleep, run_script,
list_scripts, list_files, organize, delete, sysinfo, webcam, media,
volume_up, volume_down, volume_mute, mouse_move, mouse_click, mouse_scroll,
type_text, press_keys, help

شكل الرد المطلوب:
{"action": "<اسم الأمر>", "name": "<اسم البرنامج أو السكربت إن وجد>", "path": "<مسار المجلد أو الملف إن وجد>", "dx": <رقم>, "dy": <رقم>, "button": "left|right|middle", "count": <1 أو 2>, "amount": <رقم>, "text": "<النص المطلوب كتابته>", "keys": "<الزرار أو التركيبة>"}

قواعد الماوس والكيبورد:
- mouse_move: dx موجب يمين وسالب شمال، dy موجب تحت وسالب فوق. «300 يمين» -> dx=300، «100 فوق» -> dy=-100.
- mouse_click: button و count (2 للدبل كليك).
- mouse_scroll: amount موجب لفوق وسالب لتحت، ولو مفيش رقم استخدم 3.
- type_text: text = النص اللي المستخدم عايز يكتبه بالحرف، من غير كلمة «اكتب» نفسها.
- press_keys: keys = الزرار أو التركيبة بحروف إنجليزي وبينهم +، زي enter أو ctrl+s أو alt+tab.

أمثلة:
"افتح كروم" -> {"action": "open_app", "name": "chrome"}
"خد سكرين شوت" -> {"action": "screenshot"}
"اقفل الكمبيوتر" -> {"action": "shutdown"}
"رتب مجلد التنزيلات" -> {"action": "organize", "path": "C:\\\\Users\\\\%USERNAME%\\\\Downloads"}
"وريني الملفات في الديسكتوب" -> {"action": "list_files", "path": "C:\\\\Users\\\\%USERNAME%\\\\Desktop"}
"حرك الماوس 300 يمين" -> {"action": "mouse_move", "dx": 300, "dy": 0}
"كليك يمين" -> {"action": "mouse_click", "button": "right", "count": 1}
"سكرول لتحت 5" -> {"action": "mouse_scroll", "amount": -5}
"اكتب مرحبا يا محمد" -> {"action": "type_text", "text": "مرحبا يا محمد"}
"اضغط ctrl s" -> {"action": "press_keys", "keys": "ctrl+s"}
لو الجملة غير واضحة استخدم {"action": "help"}."""


def _post_json(url, body, session, timeout=25):
    import requests

    response = session.post(url, json=body, timeout=timeout)
    return response


def gemini_interpret(text, api_key, model=DEFAULT_MODEL, session=None):
    """يرجع dict أو None لو فشل الاتصال/المفتاح."""
    if not api_key:
        return None
    session = session or __import__("requests").Session()
    models = [model] if model else []
    models += [m for m in FALLBACK_MODELS if m not in models]
    body = {
        "systemInstruction": {"parts": [{"text": _SYSTEM}]},
        "contents": [{"role": "user", "parts": [{"text": text}]}],
        "generationConfig": {"temperature": 0, "responseMimeType": "application/json"},
    }
    for name in models:
        url = GEMINI_URL % name + "?key=" + quote(api_key)
        try:
            response = _post_json(url, body, session)
        except Exception:
            return None
        if response.status_code == 404:
            continue
        if response.status_code != 200:
            return None
        try:
            payload = response.json()
            raw = payload["candidates"][0]["content"]["parts"][0]["text"]
            data = json.loads(raw)
        except (ValueError, KeyError, IndexError, TypeError):
            return None
        action = str(data.get("action", "")).strip()
        if action not in ACTIONS:
            return None
        args = {}
        if data.get("name"):
            args["name"] = str(data["name"]).strip()
        if data.get("path"):
            args["path"] = str(data["path"]).strip()
        if data.get("text"):
            args["text"] = str(data["text"])
        if data.get("keys"):
            args["keys"] = _combo(str(data["keys"]))
        if str(data.get("button") or "").strip().lower() in ("left", "right", "middle"):
            args["button"] = str(data["button"]).strip().lower()
        for key in ("dx", "dy", "x", "y", "amount", "count"):
            value = data.get(key)
            if isinstance(value, (int, float)) and not isinstance(value, bool):
                args[key] = int(value)
        return {"action": action, "args": args, "source": "ai", "model": name}
    return None


def interpret(text, api_key="", model=DEFAULT_MODEL, session=None):
    if api_key:
        result = gemini_interpret(text, api_key, model, session)
        if result:
            return result
    return rules_interpret(text)
