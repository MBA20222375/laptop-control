"""إعدادات التطبيق - تُحفظ في مجلد المستخدم وليست داخل البرنامج."""
import json
import os

APP_NAME = "LaptopControl"
APP_TITLE = "متحكم اللابتوب"


def base_dir():
    base = os.environ.get("APPDATA") or os.path.join(os.path.expanduser("~"), ".config")
    path = os.path.join(base, APP_NAME)
    os.makedirs(path, exist_ok=True)
    return path


def config_path():
    return os.path.join(base_dir(), "config.json")


def scripts_dir():
    path = os.path.join(base_dir(), "scripts")
    os.makedirs(path, exist_ok=True)
    return path


def logs_dir():
    path = os.path.join(base_dir(), "logs")
    os.makedirs(path, exist_ok=True)
    return path


DEFAULTS = {
    "bot_token": "",
    "owner_id": 0,
    "gemini_key": "",
    "gemini_model": "gemini-3.5-flash-lite",
    "confirm_destructive": True,
    "start_with_windows": False,
    "allow_input_control": False,
}


class Config(dict):
    """dict بسيط مع تحميل/حفظ من ملف JSON."""

    @classmethod
    def load(cls, path=None):
        data = dict(DEFAULTS)
        target = path or config_path()
        try:
            with open(target, encoding="utf-8") as handle:
                stored = json.load(handle)
            if isinstance(stored, dict):
                data.update(stored)
        except FileNotFoundError:
            pass
        except (ValueError, OSError):
            pass
        return cls(data)

    def save(self, path=None):
        target = path or config_path()
        tmp = target + ".tmp"
        with open(tmp, "w", encoding="utf-8") as handle:
            json.dump(dict(self), handle, ensure_ascii=False, indent=2)
        os.replace(tmp, target)
        return target
