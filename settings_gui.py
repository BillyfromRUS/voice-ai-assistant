import json
import os
import subprocess
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
import winreg

CONFIG_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "config.json")
import json
import os
import subprocess
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
import winreg

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
CONFIG_PATH = os.path.join(BASE_DIR, "config.json")
MEMORY_PATH = os.path.join(BASE_DIR, "memory.json")

DEFAULT_CONFIG = {
    "voice": "xenia",
    "speed": 1.0,
    "greeting": "Привет! Я готова к работе.",
    "activation_mode": "hybrid",
    "wake_word": "нова",
    "push_to_talk_key": "alt gr",
    "model": "qwen3:8b",
    "custom_apps": {},
}

VOICES = [
    ("xenia — Женский (мягкий, естественный)", "xenia"),
    ("baya — Женский (звонкий, энергичный)", "baya"),
    ("kseniya — Женский (спокойный, нейтральный)", "kseniya"),
    ("aidar — Мужской (глубокий баритон)", "aidar"),
    ("eugene — Мужской (мягкий, спокойный)", "eugene"),
]

KEY_OPTIONS = [
    ("Правый Alt", "alt gr"),
    ("Правый Ctrl", "right ctrl"),
    ("Клавиша F8", "f8"),
    ("Клавиша F9", "f9"),
    ("Клавиша F10", "f10"),
    ("Клавиша Insert", "insert"),
    ("Клавиша Pause", "pause"),
]

MODES = [
    ("По имени ИЛИ по удержанию клавиши (гибридный)", "hybrid"),
    ("Только по имени ассистента (без кнопок)", "wake_word"),
    ("Свободный диалог (слушать всё без кнопок)", "continuous"),
    ("Только по удержанию клавиши", "push_to_talk"),
]

def is_windows_dark_theme() -> bool:
    try:
        key = winreg.OpenKey(
            winreg.HKEY_CURRENT_USER,
            r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize",
        )
        value, _ = winreg.QueryValueEx(key, "AppsUseLightTheme")
        winreg.CloseKey(key)
        return value == 0
    except Exception:
        return False

def load_config():
    if os.path.exists(CONFIG_PATH):
        try:
            with open(CONFIG_PATH, "r", encoding="utf-8") as f:
                data = json.load(f)
                merged = DEFAULT_CONFIG.copy()
                merged.update(data)
                return merged
        except Exception:
            pass
    return DEFAULT_CONFIG.copy()

def save_config_to_disk(cfg):
    with open(CONFIG_PATH, "w", encoding="utf-8") as f:
        json.dump(cfg, f, ensure_ascii=False, indent=4)

def load_memory_list() -> list[str]:
    if os.path.exists(MEMORY_PATH):
        try:
            with open(MEMORY_PATH, "r", encoding="utf-8") as f:
                data = json.load(f)
                if isinstance(data, list):
                    return [str(x).strip() for x in data if str(x).strip()]
        except Exception:
            pass
    return []

def save_memory_list(notes: list[str]) -> None:
    with open(MEMORY_PATH, "w", encoding="utf-8") as f:
        json.dump(notes, f, ensure_ascii=False, indent=2)

class SettingsApp(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Настройки голосового ИИ-ассистента")
        self.geometry("690x740")
        self.resizable(False, False)

        self.dark = is_windows_dark_theme()
        self.apply_system_theme()

        self.cfg = load_config()
        self.create_widgets()
        self.toggle_mode_fields()

    def apply_system_theme(self):
        style = ttk.Style(self)
        style.theme_use("clam")

        if self.dark:
            self.bg = "#202020"
            self.fg = "#f3f3f3"
            self.entry_bg = "#2d2d2d"
            self.border = "#454545"
            self.accent = "#0067c0"
            self.btn_bg = "#333333"
        else:
            self.bg = "#f3f3f3"
            self.fg = "#1a1a1a"
            self.entry_bg = "#ffffff"
            self.border = "#cccccc"
            self.accent = "#0067c0"
            self.btn_bg = "#e5e5e5"

        self.configure(bg=self.bg, padx=18, pady=14)

        style.configure("TFrame", background=self.bg)
        style.configure("TLabel", background=self.bg, foreground=self.fg, font=("Segoe UI", 10))
        style.configure("Header.TLabel", background=self.bg, foreground=self.fg, font=("Segoe UI", 10, "bold"))

        style.configure(
            "TCombobox",
            fieldbackground=self.entry_bg,
            background=self.btn_bg,
            foreground=self.fg,
            arrowcolor=self.fg,
            bordercolor=self.border,
            selectbackground=self.entry_bg,
            selectforeground=self.fg,
        )
        style.map(
            "TCombobox",
            fieldbackground=[("readonly", self.entry_bg), ("disabled", self.entry_bg)],
            foreground=[("readonly", self.fg), ("disabled", self.fg)],
            selectbackground=[("readonly", self.entry_bg)],
            selectforeground=[("readonly", self.fg)],
        )
        self.option_add("*TCombobox*Listbox.background", self.entry_bg)
        self.option_add("*TCombobox*Listbox.foreground", self.fg)
        self.option_add("*TCombobox*Listbox.selectBackground", self.accent)
        self.option_add("*TCombobox*Listbox.selectForeground", "#ffffff")

        style.configure("TScale", background=self.bg, troughcolor=self.entry_bg)
        style.configure(
            "Treeview",
            background=self.entry_bg,
            foreground=self.fg,
            fieldbackground=self.entry_bg,
            bordercolor=self.border,
            rowheight=24,
        )
        style.configure(
            "Treeview.Heading",
            background=self.btn_bg,
            foreground=self.fg,
            font=("Segoe UI", 9, "bold"),
        )
        style.map("Treeview", background=[("selected", self.accent)], foreground=[("selected", "#ffffff")])

    def make_entry(self, parent, width=30):
        return tk.Entry(
            parent,
            width=width,
            bg=self.entry_bg,
            fg=self.fg,
            insertbackground=self.fg,
            relief="solid",
            bd=1,
            highlightthickness=0,
            font=("Segoe UI", 10),
        )

    def make_button(self, parent, text, command, primary=False, padx=10):
        bg = "#0f7b0f" if primary else self.btn_bg
        fg = "#ffffff" if primary else self.fg
        return tk.Button(
            parent,
            text=text,
            command=command,
            bg=bg,
            fg=fg,
            activebackground=self.accent,
            activeforeground="#ffffff",
            relief="flat",
            padx=padx,
            pady=5,
            font=("Segoe UI", 9, "bold" if primary else "normal"),
            cursor="hand2",
        )

    def create_widgets(self):
        ttk.Label(self, text="Голос ассистента (Silero TTS v5):", style="Header.TLabel").pack(anchor="w")
        self.voice_var = tk.StringVar()
        voice_labels = [label for label, _ in VOICES]
        current_voice_label = next((lbl for lbl, code in VOICES if code == self.cfg["voice"]), voice_labels[0])
        self.voice_combo = ttk.Combobox(self, textvariable=self.voice_var, values=voice_labels, state="readonly", width=55)
        self.voice_combo.set(current_voice_label)
        self.voice_combo.pack(anchor="w", pady=(4, 12))

        speed_frame = ttk.Frame(self)
        speed_frame.pack(fill="x", pady=(0, 4))
        ttk.Label(speed_frame, text="Скорость речи:", style="Header.TLabel").pack(side="left")
        self.speed_val_label = tk.Label(
            speed_frame,
            text=f"{self.cfg['speed']:.2f}x",
            font=("Segoe UI", 10, "bold"),
            bg=self.bg,
            fg="#4cc2ff" if self.dark else "#0067c0",
        )
        self.speed_val_label.pack(side="left", padx=8)

        self.speed_var = tk.DoubleVar(value=self.cfg["speed"])
        ttk.Scale(
            self,
            from_=0.7,
            to=1.5,
            variable=self.speed_var,
            orient="horizontal",
            command=lambda v: self.speed_val_label.config(text=f"{float(v):.2f}x"),
        ).pack(fill="x", pady=(0, 12))

        ttk.Label(self, text="Способ обращения к ассистенту:", style="Header.TLabel").pack(anchor="w")
        self.mode_var = tk.StringVar()
        mode_labels = [lbl for lbl, _ in MODES]
        current_mode_label = next((lbl for lbl, code in MODES if code == self.cfg["activation_mode"]), mode_labels[0])
        self.mode_combo = ttk.Combobox(self, textvariable=self.mode_var, values=mode_labels, state="readonly", width=55)
        self.mode_combo.set(current_mode_label)
        self.mode_combo.pack(anchor="w", pady=(4, 10))
        self.mode_combo.bind("<<ComboboxSelected>>", lambda e: self.toggle_mode_fields())

        self.mode_opts_frame = ttk.Frame(self)
        self.mode_opts_frame.pack(fill="x", pady=(0, 12))

        self.wake_frame = ttk.Frame(self.mode_opts_frame)
        ttk.Label(self.wake_frame, text="Имя или прозвище для вызова:").pack(anchor="w")
        self.wake_entry = self.make_entry(self.wake_frame, width=30)
        self.wake_entry.insert(0, self.cfg.get("wake_word", "нова"))
        self.wake_entry.pack(anchor="w", pady=(4, 0))

        self.key_frame = ttk.Frame(self.mode_opts_frame)
        ttk.Label(self.key_frame, text="Клавиша для удержания во время речи:").pack(anchor="w")
        self.key_var = tk.StringVar()
        key_labels = [lbl for lbl, _ in KEY_OPTIONS]
        saved_key = self.cfg.get("push_to_talk_key", "alt gr")
        current_key_label = next((lbl for lbl, code in KEY_OPTIONS if code == saved_key), key_labels[0])
        self.key_combo = ttk.Combobox(self.key_frame, textvariable=self.key_var, values=key_labels, state="readonly", width=28)
        self.key_combo.set(current_key_label)
        self.key_combo.pack(anchor="w", pady=(4, 0))

        ttk.Label(self, text="Приветствие при запуске:", style="Header.TLabel").pack(anchor="w")
        self.greeting_entry = self.make_entry(self, width=75)
        self.greeting_entry.insert(0, self.cfg["greeting"])
        self.greeting_entry.pack(fill="x", pady=(4, 14))

        ttk.Label(self, text="Мои программы (слово-команда -> путь к .exe файлу):", style="Header.TLabel").pack(anchor="w")
        list_frame = ttk.Frame(self)
        list_frame.pack(fill="both", expand=True, pady=(4, 8))

        self.tree = ttk.Treeview(list_frame, columns=("alias", "path"), show="headings", height=6)
        self.tree.heading("alias", text="Голосовое название")
        self.tree.heading("path", text="Путь к программе (.exe)")
        self.tree.column("alias", width=165)
        self.tree.column("path", width=460)
        self.tree.pack(side="left", fill="both", expand=True)

        scrollbar = ttk.Scrollbar(list_frame, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscroll=scrollbar.set)
        scrollbar.pack(side="right", fill="y")

        for alias, path in self.cfg.get("custom_apps", {}).items():
            if path:
                self.tree.insert("", "end", values=(alias, path))

        add_frame = ttk.Frame(self)
        add_frame.pack(fill="x", pady=(4, 12))

        ttk.Label(add_frame, text="Название:").pack(side="left")
        self.alias_entry = self.make_entry(add_frame, width=13)
        self.alias_entry.pack(side="left", padx=4)

        ttk.Label(add_frame, text="Файл:").pack(side="left")
        self.path_entry = self.make_entry(add_frame, width=19)
        self.path_entry.pack(side="left", padx=4)

        self.make_button(add_frame, "Обзор...", self.browse_exe, padx=8).pack(side="left", padx=2)
        self.make_button(add_frame, "Добавить", self.add_app, padx=8).pack(side="left", padx=2)
        self.make_button(add_frame, "Удалить", self.delete_app, padx=8).pack(side="left", padx=2)

        btn_frame = ttk.Frame(self)
        btn_frame.pack(fill="x", pady=(8, 0))
        self.make_button(btn_frame, "Сохранить", self.save_only, padx=11).pack(side="left")
        self.make_button(btn_frame, "Память / Пожелания", self.open_memory_editor, padx=11).pack(side="left", padx=(6, 0))
        self.make_button(btn_frame, "Лог Ollama", self.open_ollama_log, padx=11).pack(side="left", padx=(6, 0))
        self.make_button(btn_frame, "Сохранить и запустить", self.save_and_run, primary=True, padx=12).pack(side="right")

    def toggle_mode_fields(self):
        selected_label = self.mode_var.get()
        mode_code = next((code for lbl, code in MODES if lbl == selected_label), "hybrid")

        self.wake_frame.pack_forget()
        self.key_frame.pack_forget()

        if mode_code == "hybrid":
            self.wake_frame.pack(side="left", padx=(0, 24))
            self.key_frame.pack(side="left")
        elif mode_code == "wake_word":
            self.wake_frame.pack(anchor="w")
        elif mode_code == "push_to_talk":
            self.key_frame.pack(anchor="w")

    def browse_exe(self):
        file_path = filedialog.askopenfilename(
            title="Выберите исполняемый файл программы",
            filetypes=[("Программы (*.exe)", "*.exe"), ("Все файлы (*.*)", "*.*")],
        )
        if file_path:
            self.path_entry.delete(0, tk.END)
            self.path_entry.insert(0, file_path)

    def add_app(self):
        alias = self.alias_entry.get().strip().lower()
        path = self.path_entry.get().strip()
        if not alias or not path:
            messagebox.showwarning("Внимание", "Укажите голосовое название и выберите файл программы.")
            return
        self.tree.insert("", "end", values=(alias, path))
        self.alias_entry.delete(0, tk.END)
        self.path_entry.delete(0, tk.END)

    def delete_app(self):
        for item in self.tree.selection():
            self.tree.delete(item)

    def open_memory_editor(self):
        win = tk.Toplevel(self)
        win.title("Постоянная память и пожелания (обновляется на лету)")
        win.geometry("600x430")
        win.configure(bg=self.bg, padx=16, pady=14)
        win.transient(self)
        win.grab_set()

        tk.Label(
            win,
            text="Каждая строка — отдельное правило или пожелание для Новы.\nИзменения применяются сразу без перезапуска ассистента:",
            bg=self.bg,
            fg=self.fg,
            justify="left",
            font=("Segoe UI", 10),
        ).pack(anchor="w", pady=(0, 8))

        text_box = tk.Text(
            win,
            bg=self.entry_bg,
            fg=self.fg,
            insertbackground=self.fg,
            relief="solid",
            bd=1,
            font=("Segoe UI", 10),
            wrap="word",
            height=14,
        )
        text_box.pack(fill="both", expand=True, pady=(0, 10))

        existing_notes = load_memory_list()
        if existing_notes:
            text_box.insert("1.0", "\n".join(existing_notes))

        def save_and_close():
            raw_lines = text_box.get("1.0", tk.END).splitlines()
            cleaned = [line.strip() for line in raw_lines if line.strip()]
            save_memory_list(cleaned)
            messagebox.showinfo(
                "Сохранено",
                "Пожелания сохранены! Нова автоматически учтёт их в следующем ответе (перезапуск не требуется).",
                parent=win,
            )
            win.destroy()

        bottom = tk.Frame(win, bg=self.bg)
        bottom.pack(fill="x")
        self.make_button(bottom, "Отмена", win.destroy, padx=12).pack(side="left")
        self.make_button(bottom, "Сохранить в память", save_and_close, primary=True, padx=14).pack(side="right")

    def open_ollama_log(self):
        local_log = os.path.join(BASE_DIR, "ollama.log")
        system_log = os.path.join(os.environ.get("LOCALAPPDATA", ""), "Ollama", "server.log")

        log_path = local_log if os.path.exists(local_log) else system_log

        if not os.path.exists(log_path):
            messagebox.showinfo(
                "Лог не найден",
                "Файл лога Ollama пока не создан. Сначала запустите ассистента.",
            )
            return

        ps_command = f"Get-Content -Path '{log_path}' -Wait -Tail 35"
        subprocess.Popen(
            [
                "cmd",
                "/c",
                "start",
                "Лог Ollama (в реальном времени)",
                "powershell",
                "-NoExit",
                "-Command",
                ps_command,
            ],
            shell=False,
        )

    def collect_config(self):
        voice_code = next((code for lbl, code in VOICES if lbl == self.voice_var.get()), "xenia")
        mode_code = next((code for lbl, code in MODES if lbl == self.mode_var.get()), "hybrid")
        key_code = next((code for lbl, code in KEY_OPTIONS if lbl == self.key_var.get()), "alt gr")

        custom_apps = {}
        for row_id in self.tree.get_children():
            alias, path = self.tree.item(row_id)["values"]
            custom_apps[str(alias).lower()] = str(path)

        return {
            "voice": voice_code,
            "speed": round(float(self.speed_var.get()), 2),
            "greeting": self.greeting_entry.get().strip() or DEFAULT_CONFIG["greeting"],
            "activation_mode": mode_code,
            "wake_word": self.wake_entry.get().strip().lower() or "нова",
            "push_to_talk_key": key_code,
            "model": self.cfg.get("model", "qwen3:8b"),
            "custom_apps": custom_apps,
        }

    def save_only(self):
        save_config_to_disk(self.collect_config())
        messagebox.showinfo("Готово", "Настройки сохранены! Перезапустите ассистента, чтобы они применились.")

    def save_and_run(self):
        save_config_to_disk(self.collect_config())
        bat_path = os.path.join(BASE_DIR, "start_agent.bat")
        if os.path.exists(bat_path):
            subprocess.Popen(f'start "" "{bat_path}"', shell=True)
        self.destroy()

if __name__ == "__main__":
    app = SettingsApp()
    app.mainloop()
