"""تنفيذ الأوامر على ويندوز."""
import os
import shutil
import subprocess
import tempfile
import time

IS_WINDOWS = os.name == "nt"

HOME = os.path.expanduser("~")

KNOWN_FOLDERS = {
    "downloads": "Downloads",
    "desktop": "Desktop",
    "documents": "Documents",
    "pictures": "Pictures",
    "videos": "Videos",
    "music": "Music",
}

ALIASES = {
    "كروم": "chrome",
    "جوجل كروم": "chrome",
    "كرووم": "chrome",
    "chrome": "chrome",
    "فايرفوكس": "firefox",
    "فايرفوكس ": "firefox",
    "firefox": "firefox",
    "ادج": "msedge",
    "ايدج": "msedge",
    "ايدج ": "msedge",
    "edge": "msedge",
    "نوت": "notepad",
    "نوتباد": "notepad",
    "notepad": "notepad",
    "الاله الحاسبه": "calc",
    "حاسبه": "calc",
    "calculator": "calc",
    "calc": "calc",
    "وورد": "winword",
    "word": "winword",
    "اكسل": "excel",
    "excel": "excel",
    "بوربوينت": "powerpnt",
    "powerpoint": "powerpnt",
    "تيليجرام": "telegram",
    "تليجرام": "telegram",
    "telegram": "telegram",
    "واتساب": "whatsapp",
    "whatsapp": "whatsapp",
    "مستكشف الملفات": "explorer",
    "الملفات": "explorer",
    "explorer": "explorer",
    "موجه الاوامر": "cmd",
    "cmd": "cmd",
    "تيرمنال": "wt",
    "terminal": "wt",
    "في اس كود": "code",
    "vs code": "code",
    "code": "code",
    "اريز": "vlc",
    "vlc": "vlc",
    "سبوتيفاي": "spotify",
    "spotify": "spotify",
    "فوتوشوب": "photoshop",
    "photoshop": "photoshop",
}

CATEGORIES = {
    "صور": {".jpg", ".jpeg", ".png", ".gif", ".bmp", ".webp", ".heic", ".svg"},
    "مستندات": {".pdf", ".doc", ".docx", ".txt", ".xls", ".xlsx", ".ppt", ".pptx", ".csv", ".odt"},
    "فيديو": {".mp4", ".mkv", ".avi", ".mov", ".wmv", ".flv", ".webm"},
    "صوت": {".mp3", ".wav", ".aac", ".flac", ".ogg", ".m4a"},
    "برامج": {".exe", ".msi", ".apk", ".bat", ".cmd", ".ps1"},
    "ارشيف": {".zip", ".rar", ".7z", ".tar", ".gz", ".iso"},
}

PROTECTED = [
    "c:\\windows",
    "c:\\program files",
    "c:\\program files (x86)",
    "c:\\programdata",
    "c:\\users",
    "c:\\",
]


class ActionError(Exception):
    pass


def human_size(size):
    step = 1024.0
    value = float(size)
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if value < step:
            return "%.0f %s" % (value, unit) if unit == "B" else "%.1f %s" % (value, unit)
        value /= step
    return "%.1f PB" % value


def resolve_path(raw):
    if not raw:
        raise ActionError("محتاج مسار المجلد")
    text = str(raw).strip().strip('"').strip("'")
    key = text.lower()
    if key in KNOWN_FOLDERS:
        return os.path.join(HOME, KNOWN_FOLDERS[key])
    text = os.path.expandvars(os.path.expanduser(text))
    return os.path.normpath(text)


def is_protected(path):
    """يمنع المسح في مسارات النظام أو مجلد المستخدم نفسه."""
    import ntpath

    def norm(value):
        return ntpath.normpath(str(value)).lower().rstrip("\\/")

    blocked = {norm(item) for item in PROTECTED}
    blocked.add(norm(HOME))
    candidates = {norm(path), os.path.normpath(str(path)).lower().rstrip("\\/")}
    return bool(candidates & blocked)


class Actions:
    """كل أمر بيرجع dict فيه text وربما photo."""

    def __init__(self, scripts_path=None, log=None, config=None):
        self.scripts_path = scripts_path
        self.log = log or (lambda msg: None)
        self.config = config
        self._app_index = None

    # ---------- أدوات داخلية ----------
    def _require_windows(self):
        if not IS_WINDOWS:
            raise ActionError("الأمر ده بيشتغل على ويندوز بس")

    def _require_input_control(self):
        """الماوس والكيبورد مقفولين افتراضيًا لحد ما المالك يفعّلهم من الواجهة."""
        if not self.config or not self.config.get("allow_input_control", False):
            raise ActionError(INPUT_DISABLED_TEXT)
        self._require_windows()

    def _start_menu_dirs(self):
        dirs = [
            os.path.join(os.environ.get("ProgramData", r"C:\ProgramData"), r"Microsoft\Windows\Start Menu\Programs"),
            os.path.join(os.environ.get("APPDATA", ""), r"Microsoft\Windows\Start Menu\Programs"),
        ]
        return [d for d in dirs if os.path.isdir(d)]

    def app_index(self):
        if self._app_index is not None:
            return self._app_index
        index = {}
        for root_dir in self._start_menu_dirs():
            for root, _dirs, files in os.walk(root_dir):
                for name in files:
                    if not name.lower().endswith(".lnk"):
                        continue
                    label = os.path.splitext(name)[0].strip().lower()
                    index.setdefault(label, os.path.join(root, name))
        self._app_index = index
        return index

    def find_app(self, raw_name):
        name = (raw_name or "").strip().strip('"').lower()
        if not name:
            raise ActionError("محتاج اسم البرنامج")
        if name in ALIASES:
            name = ALIASES[name]
        if os.path.isabs(name) and os.path.exists(name):
            return name
        index = self.app_index()
        if name in index:
            return index[name]
        for label, path in index.items():
            if label.startswith(name) or name in label:
                return path
        exe = name if name.endswith(".exe") else name + ".exe"
        return exe

    # ---------- الأوامر ----------
    def open_app(self, name=None, **_):
        self._require_windows()
        target = self.find_app(name)
        if os.path.exists(target):
            os.startfile(target)  # noqa: S606
            return {"text": "فتحت: %s" % os.path.splitext(os.path.basename(target))[0]}
        try:
            subprocess.Popen(["cmd", "/c", "start", "", target], shell=False)
            return {"text": "حاولت أفتح: %s" % name}
        except OSError as exc:
            raise ActionError("مش لاقي برنامج اسمه %s (%s)" % (name, exc))

    def close_app(self, name=None, **_):
        self._require_windows()
        import psutil

        token = (ALIASES.get((name or "").strip().lower(), (name or "").strip().lower())).replace(".exe", "")
        if not token:
            raise ActionError("محتاج اسم البرنامج")
        killed = []
        for proc in psutil.process_iter(["pid", "name"]):
            try:
                pname = (proc.info.get("name") or "").lower()
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                continue
            if token in pname and proc.pid != os.getpid():
                try:
                    proc.terminate()
                    killed.append(pname)
                except (psutil.NoSuchProcess, psutil.AccessDenied):
                    continue
        if not killed:
            raise ActionError("مفيش برنامج شغال اسمه %s" % name)
        time.sleep(1)
        return {"text": "قفلت %d عملية: %s" % (len(killed), ", ".join(sorted(set(killed))[:6]))}

    def screenshot(self, **_):
        self._require_windows()
        from PIL import ImageGrab

        image = ImageGrab.grab(all_screens=True)
        path = os.path.join(tempfile.gettempdir(), "lc-shot-%d.jpg" % int(time.time()))
        image.convert("RGB").save(path, "JPEG", quality=72)
        return {"text": "صورة الشاشة (%dx%d)" % image.size, "photo": path}

    def webcam(self, **_):
        self._require_windows()
        try:
            import cv2
        except ImportError:
            raise ActionError("مكتبة الكاميرا مش متسطبة في النسخة دي")
        capture = cv2.VideoCapture(0, cv2.CAP_DSHOW)
        if not capture.isOpened():
            capture.release()
            raise ActionError("مش لاقي كاميرا متوصلة")
        frame = None
        for _ in range(6):
            ok, data = capture.read()
            if ok:
                frame = data
        capture.release()
        if frame is None:
            raise ActionError("الكاميرا مفتوحة بس مش راضية تصور")
        path = os.path.join(tempfile.gettempdir(), "lc-cam-%d.jpg" % int(time.time()))
        cv2.imwrite(path, frame)
        return {"text": "صورة من الكاميرا", "photo": path}

    def lock(self, **_):
        self._require_windows()
        import ctypes

        ctypes.windll.user32.LockWorkStation()
        return {"text": "قفلت الشاشة"}

    def shutdown(self, confirm=False, **_):
        if not confirm:
            return {"text": "هقفل الجهاز نهائي", "preview": True}
        self._require_windows()
        subprocess.run(["shutdown", "/s", "/t", "0"], check=False)
        return {"text": "جاري إغلاق الجهاز"}

    def restart(self, confirm=False, **_):
        if not confirm:
            return {"text": "هعمل إعادة تشغيل للجهاز", "preview": True}
        self._require_windows()
        subprocess.run(["shutdown", "/r", "/t", "0"], check=False)
        return {"text": "جاري إعادة التشغيل"}

    def sleep(self, confirm=False, **_):
        if not confirm:
            return {"text": "هحط الجهاز في وضع السكون", "preview": True}
        self._require_windows()
        subprocess.run(["rundll32.exe", "powrprof.dll,SetSuspendState", "0,1,0"], check=False)
        return {"text": "الجهاز دخل وضع السكون"}

    def _key(self, code, times=1):
        import ctypes

        for _ in range(times):
            ctypes.windll.user32.keybd_event(code, 0, 0, 0)
            ctypes.windll.user32.keybd_event(code, 0, 2, 0)
            time.sleep(0.03)

    def media(self, **_):
        self._require_windows()
        self._key(0xB3)  # VK_MEDIA_PLAY_PAUSE
        return {"text": "شغلت/وقفت الميديا"}

    def volume_up(self, **_):
        self._require_windows()
        self._key(0xAF, 5)
        return {"text": "عليت الصوت"}

    def volume_down(self, **_):
        self._require_windows()
        self._key(0xAE, 5)
        return {"text": "وطيت الصوت"}

    def volume_mute(self, **_):
        self._require_windows()
        self._key(0xAD)
        return {"text": "كتمت الصوت"}

    # ---------- الماوس والكيبورد ----------
    def mouse_move(self, dx=None, dy=None, x=None, y=None, **_):
        self._require_input_control()
        from . import input_control

        if x is not None and y is not None:
            input_control.move_to(int(x), int(y))
            return {"text": "وديت الماوس على (%d, %d)" % (int(x), int(y))}
        step_x = int(dx or 0)
        step_y = int(dy or 0)
        if not step_x and not step_y:
            raise ActionError("حدد الحركة: «حرك الماوس 200 يمين» أو «حرك الماوس 100 تحت»")
        input_control.move(step_x, step_y)
        return {"text": "حركت الماوس (أفقي %d، رأسي %d)" % (step_x, step_y)}

    def mouse_click(self, button="left", count=1, **_):
        self._require_input_control()
        from . import input_control

        name = {"left": "شمال", "right": "يمين", "middle": "وسط"}.get(str(button).lower(), "شمال")
        clicks = max(1, min(3, int(count or 1)))
        input_control.click(str(button).lower(), clicks)
        if clicks == 2:
            return {"text": "عملت دبل كليك %s" % name}
        if clicks > 2:
            return {"text": "عملت %d كليكات %s" % (clicks, name)}
        return {"text": "عملت كليك %s" % name}

    def mouse_scroll(self, amount=3, **_):
        self._require_input_control()
        from . import input_control

        steps = int(amount or 0)
        if not steps:
            raise ActionError("حدد اتجاه السكرول: «سكرول لفوق» أو «سكرول لتحت»")
        input_control.scroll(steps)
        return {"text": "عملت سكرول %s %d" % ("لفوق" if steps > 0 else "لتحت", abs(steps))}

    def type_text(self, text=None, **_):
        self._require_input_control()
        from . import input_control

        value = str(text or "")
        if not value.strip():
            raise ActionError("محتاج النص اللي أكتبه، مثال: «اكتب مرحبا»")
        value = value[: input_control.MAX_TEXT]
        input_control.type_text(value)
        return {"text": "كتبت %d حرف" % len(value)}

    def press_keys(self, keys=None, **_):
        self._require_input_control()
        from . import input_control

        combo = str(keys or "").strip()
        if not combo:
            raise ActionError("محتاج الزرار، مثال: «اضغط انتر» أو «اضغط ctrl+s»")
        input_control.press(combo)
        return {"text": "دوست %s" % combo}

    def sysinfo(self, **_):
        import psutil

        lines = []
        try:
            battery = psutil.sensors_battery()
            if battery:
                state = "بيتشحن" if battery.power_plugged else "بيشتغل على البطارية"
                lines.append("البطارية: %d%% (%s)" % (battery.percent, state))
            else:
                lines.append("البطارية: مفيش بيانات")
        except Exception:
            lines.append("البطارية: مفيش بيانات")
        drive = os.environ.get("SystemDrive", "C:") + "\\"
        try:
            usage = psutil.disk_usage(drive)
            lines.append(
                "مساحة %s: فاضي %s من %s" % (drive, human_size(usage.free), human_size(usage.total))
            )
        except Exception:
            pass
        try:
            memory = psutil.virtual_memory()
            lines.append("الرام: مستخدم %s من %s" % (human_size(memory.used), human_size(memory.total)))
            lines.append("المعالج: %d%%" % int(psutil.cpu_percent(interval=0.4)))
            uptime = int(time.time() - psutil.boot_time())
            lines.append("الجهاز شغال من: %d ساعة و%d دقيقة" % (uptime // 3600, (uptime % 3600) // 60))
        except Exception:
            pass
        return {"text": "\n".join(lines) or "مفيش بيانات"}

    def list_files(self, path=None, **_):
        target = resolve_path(path)
        if not os.path.isdir(target):
            raise ActionError("المجلد مش موجود: %s" % target)
        entries = []
        with os.scandir(target) as iterator:
            for item in iterator:
                try:
                    stat = item.stat()
                except OSError:
                    continue
                kind = "📁" if item.is_dir() else "📄"
                entries.append((item.name, kind, 0 if item.is_dir() else stat.st_size, stat.st_mtime))
        entries.sort(key=lambda row: (row[1] != "📁", row[0].lower()))
        lines = ["📂 %s" % target, "العدد: %d" % len(entries)]
        for name, kind, size, mtime in entries[:40]:
            stamp = time.strftime("%Y-%m-%d", time.localtime(mtime))
            size_text = "" if kind == "📁" else " — %s" % human_size(size)
            lines.append("%s %s%s (%s)" % (kind, name, size_text, stamp))
        if len(entries) > 40:
            lines.append("... وفي %d عنصر تاني" % (len(entries) - 40))
        return {"text": "\n".join(lines)}

    def organize(self, path=None, confirm=False, **_):
        target = resolve_path(path)
        if not os.path.isdir(target):
            raise ActionError("المجلد مش موجود: %s" % target)
        files = [f for f in os.listdir(target) if os.path.isfile(os.path.join(target, f))]
        if not files:
            return {"text": "المجلد فاضي، مفيش حاجة أرتبها"}
        plan = {}
        for name in files:
            ext = os.path.splitext(name)[1].lower()
            bucket = "أخرى"
            for label, extensions in CATEGORIES.items():
                if ext in extensions:
                    bucket = label
                    break
            plan.setdefault(bucket, []).append(name)
        summary = "\n".join("• %s: %d ملف" % (label, len(items)) for label, items in sorted(plan.items()))
        if not confirm:
            return {"text": "هترتب %d ملف في %s كده:\n%s" % (len(files), target, summary), "preview": True}
        moved = 0
        for label, items in plan.items():
            folder = os.path.join(target, label)
            os.makedirs(folder, exist_ok=True)
            for name in items:
                source = os.path.join(target, name)
                destination = os.path.join(folder, name)
                if os.path.exists(destination):
                    base, ext = os.path.splitext(name)
                    destination = os.path.join(folder, "%s-%d%s" % (base, int(time.time()), ext))
                try:
                    shutil.move(source, destination)
                    moved += 1
                except OSError:
                    continue
        return {"text": "رتبت %d ملف في %s\n%s" % (moved, target, summary)}

    def delete(self, path=None, confirm=False, **_):
        target = resolve_path(path)
        if not os.path.exists(target):
            raise ActionError("مش موجود: %s" % target)
        if is_protected(target):
            raise ActionError("المسار ده محمي، مش هلمسه: %s" % target)
        if os.path.isdir(target):
            count = sum(len(files) for _root, _dirs, files in os.walk(target))
            description = "مجلد %s فيه %d ملف" % (target, count)
        else:
            description = "ملف %s (%s)" % (target, human_size(os.path.getsize(target)))
        if not confirm:
            return {"text": "هتمسح %s نهائي" % description, "preview": True}
        if os.path.isdir(target):
            shutil.rmtree(target)
        else:
            os.remove(target)
        return {"text": "مسحت %s" % description}

    def list_scripts(self, **_):
        folder = self.scripts_path or os.path.join(HOME, "AppData", "Roaming", "LaptopControl", "scripts")
        if not os.path.isdir(folder):
            return {"text": "مفيش مجلد سكربتات لسه: %s" % folder}
        names = sorted(os.listdir(folder))
        if not names:
            return {"text": "مجلد السكربتات فاضي:\n%s" % folder}
        return {"text": "السكربتات في %s:\n%s" % (folder, "\n".join("• %s" % n for n in names[:40]))}

    def run_script(self, name=None, **_):
        self._require_windows()
        folder = self.scripts_path
        if not folder or not os.path.isdir(folder):
            raise ActionError("مفيش مجلد سكربتات")
        wanted = (name or "").strip().lower()
        if not wanted:
            raise ActionError("محتاج اسم السكربت")
        candidates = [n for n in os.listdir(folder) if os.path.isfile(os.path.join(folder, n))]
        chosen = None
        for item in candidates:
            if item.lower() == wanted or os.path.splitext(item)[0].lower() == wanted:
                chosen = item
                break
        if chosen is None:
            for item in candidates:
                if wanted in item.lower():
                    chosen = item
                    break
        if chosen is None:
            raise ActionError("مش لاقي سكربت اسمه %s" % name)
        script = os.path.join(folder, chosen)
        result = subprocess.run(
            ["cmd", "/c", script],
            capture_output=True,
            text=True,
            timeout=300,
            cwd=folder,
        )
        output = ((result.stdout or "") + (result.stderr or "")).strip()
        if len(output) > 3000:
            output = output[-3000:]
        return {"text": "شغلت %s (كود %d)\n%s" % (chosen, result.returncode, output or "مفيش مخرجات")}

    def help(self, **_):
        return {"text": HELP_TEXT}


HELP_TEXT = """الأوامر اللي أقدر أنفذها:

📸 «صورة الشاشة» أو «سكرين شوت»
🖥️ «افتح كروم» / «اقفل كروم»
🔒 «اقفل الشاشة»
⏻ «اقفل الجهاز» / «ريستارت» / «وضع السكون»
🔋 «البطارية» أو «حالة الجهاز»
📷 «صورة بالكاميرا»
🎵 «وقف الموسيقى» / «علي الصوت» / «وطي الصوت» / «اكتم»
📁 «وريني الملفات في الديسكتوب» / «رتب التنزيلات»
🧹 «امسح <مسار>»
📜 «السكربتات» / «شغل سكربت backup»

🖱️ الماوس والكيبورد (لازم تفعّلهم من البرنامج على اللابتوب الأول):
• «حرك الماوس 300 يمين» / «حرك الماوس 100 تحت»
• «كليك» / «دبل كليك» / «كليك يمين»
• «سكرول لفوق» / «سكرول لتحت 5»
• «اكتب مرحبا» أو «اكتب أي كلام»
• «اضغط انتر» / «اضغط ctrl+s» / «اضغط alt+tab»

وكمان تقدر تكتب بالطريقة اللي تريحك، وأنا أفهمها."""

INPUT_DISABLED_TEXT = (
    "التحكم في الماوس والكيبورد مقفول.\n"
    "افتح البرنامج على اللابتوب، علّم على «السماح بالتحكم في الماوس والكيبورد من تليجرام»، "
    "واضغط «حفظ وتشغيل» (أو علّم من الإعدادات وهو شغال)."
)
