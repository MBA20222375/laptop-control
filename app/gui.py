"""واجهة البرنامج على اللابتوب."""
import os
import subprocess
import tkinter as tk
from tkinter import messagebox

from . import config as cfgmod
from .actions import Actions
from .router import Router
from .runner import BotRunner
from .telegram_api import Telegram, TelegramError

BG = "#0f172a"
CARD = "#1b2437"
FG = "#eef2ff"
MUTED = "#93a1c0"
ACCENT = "#22c55e"
DANGER = "#ef4444"


class App:
    def __init__(self, root, config):
        self.root = root
        self.config = config
        self.runner = None
        self.actions = Actions(scripts_path=cfgmod.scripts_dir(), log=self.log, config=config)
        self._build()
        self._refresh_state()

    # ---------- الشكل ----------
    def _build(self):
        self.root.title("متحكم اللابتوب — أوامر من الموبايل")
        self.root.configure(bg=BG)
        self.root.geometry("760x700")
        self.root.minsize(700, 640)

        header = tk.Frame(self.root, bg=BG)
        header.pack(fill="x", padx=18, pady=(16, 6))
        tk.Label(header, text="متحكم اللابتوب", bg=BG, fg=FG, font=("Segoe UI", 18, "bold")).pack(side="right")
        self.status = tk.Label(header, text="● متوقف", bg=BG, fg=DANGER, font=("Segoe UI", 11))
        self.status.pack(side="left")

        tk.Label(
            self.root,
            text="بيوصلك أمر من تليجرام على الموبايل، والبرنامج ده ينفذه على اللابتوب.",
            bg=BG,
            fg=MUTED,
            font=("Segoe UI", 10),
        ).pack(anchor="e", padx=18)

        card = tk.Frame(self.root, bg=CARD)
        card.pack(fill="x", padx=18, pady=12)

        self.token_var = tk.StringVar(value=self.config.get("bot_token", ""))
        self.owner_var = tk.StringVar(value=str(self.config.get("owner_id") or ""))
        self.gemini_var = tk.StringVar(value=self.config.get("gemini_key", ""))

        self._field(card, "توكن البوت من BotFather", self.token_var, secret=True)
        self._field(card, "آيدي المالك على تليجرام (أرقام)", self.owner_var)
        self._field(card, "مفتاح Gemini المجاني (اختياري)", self.gemini_var, secret=True)

        self.allow_input_var = tk.BooleanVar(value=bool(self.config.get("allow_input_control", False)))
        input_row = tk.Frame(card, bg=CARD)
        input_row.pack(fill="x", padx=12, pady=(4, 2))
        tk.Checkbutton(
            input_row,
            text="السماح بالتحكم في الماوس والكيبورد من تليجرام",
            variable=self.allow_input_var,
            command=self.toggle_input_control,
            bg=CARD,
            fg=FG,
            selectcolor="#0b1220",
            activebackground=CARD,
            activeforeground=FG,
            font=("Segoe UI", 10),
            anchor="e",
        ).pack(side="right")
        tk.Label(
            card,
            text="مقفول افتراضيًا: لو مش مفعّل، أوامر الماوس والكيبورد بترجع برسالة إنه مقفول. فعّله وقت ما تكون محتاج تتحكم من بعيد، واقفله بعدها.",
            bg=CARD,
            fg=MUTED,
            font=("Segoe UI", 9),
            wraplength=700,
            justify="right",
        ).pack(anchor="e", padx=12, pady=(0, 8))

        buttons = tk.Frame(self.root, bg=BG)
        buttons.pack(fill="x", padx=18)
        tk.Button(
            buttons,
            text="حفظ وتشغيل",
            command=self.start,
            bg=ACCENT,
            fg="#06210f",
            activebackground="#16a34a",
            relief="flat",
            font=("Segoe UI", 11, "bold"),
            padx=18,
            pady=8,
        ).pack(side="right")
        tk.Button(
            buttons,
            text="إيقاف",
            command=self.stop,
            bg="#334155",
            fg=FG,
            activebackground="#475569",
            relief="flat",
            font=("Segoe UI", 11),
            padx=16,
            pady=8,
        ).pack(side="right", padx=8)
        tk.Button(
            buttons,
            text="فتح مجلد السكربتات",
            command=self.open_scripts,
            bg="#334155",
            fg=FG,
            activebackground="#475569",
            relief="flat",
            font=("Segoe UI", 10),
            padx=12,
            pady=8,
        ).pack(side="left")

        log_frame = tk.Frame(self.root, bg=BG)
        log_frame.pack(fill="both", expand=True, padx=18, pady=12)
        tk.Label(log_frame, text="السجل", bg=BG, fg=MUTED, font=("Segoe UI", 10)).pack(anchor="e")
        self.log_box = tk.Text(
            log_frame,
            height=12,
            bg="#0b1220",
            fg="#cbd5f5",
            insertbackground=FG,
            relief="flat",
            font=("Consolas", 9),
            wrap="word",
        )
        self.log_box.pack(fill="both", expand=True, pady=(4, 0))
        self.log_box.configure(state="disabled")

    def _field(self, parent, label, variable, secret=False):
        row = tk.Frame(parent, bg=CARD)
        row.pack(fill="x", padx=12, pady=7)
        tk.Label(row, text=label, bg=CARD, fg=FG, font=("Segoe UI", 10), width=34, anchor="e").pack(side="right")
        entry = tk.Entry(row, textvariable=variable, show="•" if secret else "", bg="#0b1220", fg=FG, relief="flat", insertbackground=FG)
        entry.pack(side="right", fill="x", expand=True, padx=(8, 0), ipady=5)
        return entry

    # ---------- الحالة ----------
    def log(self, message):
        def append():
            self.log_box.configure(state="normal")
            self.log_box.insert("end", message + "\n")
            self.log_box.see("end")
            self.log_box.configure(state="disabled")

        try:
            self.root.after(0, append)
        except Exception:
            pass

    def _refresh_state(self):
        running = self.runner is not None and self.runner.is_alive()
        self.status.configure(text="● شغال" if running else "● متوقف", fg=ACCENT if running else DANGER)

    # ---------- الأزرار ----------
    def toggle_input_control(self):
        enabled = bool(self.allow_input_var.get())
        self.config["allow_input_control"] = enabled
        self.config.save()
        self.log("التحكم في الماوس والكيبورد: %s" % ("مفعّل" if enabled else "مقفول"))

    def save(self):
        token = self.token_var.get().strip()
        owner_text = self.owner_var.get().strip()
        owner = int(owner_text) if owner_text.isdigit() else 0
        self.config["bot_token"] = token
        self.config["owner_id"] = owner
        self.config["gemini_key"] = self.gemini_var.get().strip()
        self.config["allow_input_control"] = bool(self.allow_input_var.get())
        self.config.save()
        return token, owner

    def start(self):
        token, owner = self.save()
        if not token:
            messagebox.showwarning("ناقص", "حط توكن البوت الأول (من BotFather).")
            return
        if self.runner is not None and self.runner.is_alive():
            self.stop()
        self.log("بحفظ الإعدادات وبجرب الاتصال بتليجرام…")
        telegram = Telegram(token)
        try:
            me = telegram.get_me()
        except TelegramError as exc:
            self.log("التوكن مش شغال: %s" % exc)
            messagebox.showerror("التوكن غلط", "تليجرام رفض التوكن:\n%s" % exc)
            return
        self.log("متصل بالبوت: @%s" % me.get("username", "?"))
        router = Router(self.config, telegram, self.actions, log=self.log)
        self.runner = BotRunner(telegram, router, log=self.log)
        self.runner.start()
        if not owner:
            self.log("محتاج آيدي المالك: ابعت أي رسالة للبوت وهو هيردلك بالآيدي، حطه واضغط حفظ تاني.")
        self._refresh_state()
        self.root.after(1500, self._refresh_state)

    def stop(self):
        if self.runner is not None:
            self.runner.stop()
            self.runner = None
        self.log("وقفت البوت")
        self._refresh_state()

    def open_scripts(self):
        folder = cfgmod.scripts_dir()
        try:
            os.startfile(folder)  # noqa: S606
        except Exception:
            subprocess.Popen(["explorer", folder])


def run_gui(config, shot_path=None):
    root = tk.Tk()
    app = App(root, config)
    if shot_path:
        def snap():
            try:
                from PIL import ImageGrab

                root.update()
                x = root.winfo_rootx()
                y = root.winfo_rooty()
                box = (x, y, x + root.winfo_width(), y + root.winfo_height())
                ImageGrab.grab(bbox=box).save(shot_path, "PNG")
                print("saved screenshot:", shot_path)
            except Exception as exc:
                print("screenshot failed:", exc)
            root.destroy()

        root.after(1800, snap)
    root.mainloop()
    return app
