from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any

from network_utils import network_interfaces


CONFIG_NAME = "settings.json"
REGISTRY_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
REGISTRY_VALUE = "ClassroomCloud"


def config_path(data_dir: Path) -> Path:
    return data_dir / CONFIG_NAME


def load_settings(data_dir: Path) -> dict[str, Any]:
    path = config_path(data_dir)
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
        return value if isinstance(value, dict) else {}
    except (OSError, json.JSONDecodeError):
        return {}


def save_settings(data_dir: Path, settings: dict[str, Any]) -> None:
    data_dir.mkdir(parents=True, exist_ok=True)
    path = config_path(data_dir)
    temporary = path.with_suffix(".tmp")
    temporary.write_text(
        json.dumps(settings, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    temporary.replace(path)


def startup_command() -> str:
    if getattr(sys, "frozen", False):
        command = [sys.executable, "--background"]
    else:
        script = Path(__file__).resolve().with_name("launcher.py")
        command = [sys.executable, str(script), "--background"]
    return subprocess.list2cmdline(command)


def autostart_enabled() -> bool:
    if os.name != "nt":
        return False
    import winreg

    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, REGISTRY_KEY) as key:
            value, _ = winreg.QueryValueEx(key, REGISTRY_VALUE)
        return bool(value)
    except FileNotFoundError:
        return False


def set_autostart(enabled: bool) -> None:
    if os.name != "nt":
        raise OSError("Автозагрузка через реестр доступна только в Windows.")
    import winreg

    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, REGISTRY_KEY) as key:
        if enabled:
            winreg.SetValueEx(key, REGISTRY_VALUE, 0, winreg.REG_SZ, startup_command())
        else:
            try:
                winreg.DeleteValue(key, REGISTRY_VALUE)
            except FileNotFoundError:
                pass


def run_setup_wizard(data_dir: Path, password: str) -> bool:
    import tkinter as tk
    from tkinter import messagebox, ttk

    data_dir.mkdir(parents=True, exist_ok=True)
    settings = load_settings(data_dir)
    interfaces = network_interfaces()
    automatic = "Автоматически (все активные сетевые интерфейсы)"
    interface_names = [automatic] + [str(item["name"]) for item in interfaces]
    saved_interface = settings.get("network_interface")
    selected_interface = saved_interface if saved_interface in interface_names else automatic

    root = tk.Tk()
    root.title("Classroom Cloud — первоначальная настройка")
    root.geometry("650x570")
    root.minsize(650, 570)
    root.resizable(True, True)
    root.configure(bg="#eff8ff")

    try:
        if getattr(sys, "frozen", False):
            icon_path = Path(getattr(sys, "_MEIPASS", "")) / "assets" / "classroom-cloud.ico"
        else:
            icon_path = Path(__file__).resolve().parent / "assets" / "classroom-cloud.ico"
        if icon_path.is_file():
            root.iconbitmap(str(icon_path))
    except Exception:
        pass

    style = ttk.Style(root)
    try:
        style.theme_use("clam")
    except tk.TclError:
        pass
    style.configure("Title.TLabel", font=("Segoe UI", 19, "bold"), foreground="#124c79", background="#eff8ff")
    style.configure("Sub.TLabel", font=("Segoe UI", 10), foreground="#607d95", background="#f3f5f8")
    style.configure("Card.TFrame", background="#ffffff")
    style.configure("Card.TLabel", background="#ffffff", foreground="#17324b", font=("Segoe UI", 10))
    style.configure("CardTitle.TLabel", background="#ffffff", foreground="#172333", font=("Segoe UI", 11, "bold"))
    style.configure("TButton", font=("Segoe UI", 9), foreground="#155a91", background="#dff3ff", bordercolor="#b9dff5", padding=(10, 6))
    style.map("TButton", background=[("active", "#c5eaff"), ("pressed", "#a9ddfa")])
    style.configure("Primary.TButton", font=("Segoe UI", 10, "bold"), foreground="#ffffff", background="#0878e8", bordercolor="#0878e8", padding=(12, 7))
    style.map("Primary.TButton", background=[("active", "#0759b5"), ("pressed", "#064b99")])
    style.configure("TCheckbutton", background="#ffffff", foreground="#17324b")
    style.map("TCheckbutton", background=[("active", "#eaf7ff")])
    style.configure("TCombobox", fieldbackground="#fbfeff", foreground="#17324b", bordercolor="#b9d9ee")
    style.configure("TEntry", fieldbackground="#fbfeff", foreground="#17324b", bordercolor="#b9d9ee")

    outer = ttk.Frame(root, padding=24)
    outer.pack(fill="both", expand=True)
    ttk.Label(outer, text="Classroom Cloud", style="Title.TLabel").pack(anchor="w")
    ttk.Label(
        outer,
        text="Настройка учительского компьютера. Параметры можно изменить позже через меню значка.",
        style="Sub.TLabel",
        wraplength=590,
    ).pack(anchor="w", pady=(5, 16))

    network_card = ttk.Frame(outer, style="Card.TFrame", padding=16)
    network_card.pack(fill="x", pady=(0, 12))
    ttk.Label(network_card, text="1. Сеть и адреса", style="CardTitle.TLabel").pack(anchor="w")
    ttk.Label(network_card, text="Выберите сетевой адаптер, через который ученики будут подключаться:", style="Card.TLabel", wraplength=570).pack(anchor="w", pady=(8, 5))

    interface_var = tk.StringVar(value=selected_interface)
    combo = ttk.Combobox(network_card, textvariable=interface_var, values=interface_names, state="readonly")
    combo.pack(fill="x")
    address_var = tk.StringVar()
    address_label = ttk.Label(network_card, textvariable=address_var, style="Card.TLabel", wraplength=570)
    address_label.pack(anchor="w", pady=(9, 0))

    def refresh_addresses(*_args: object) -> None:
        chosen = interface_var.get()
        if chosen == automatic:
            candidates = [item for item in interfaces if item["is_up"]]
        else:
            candidates = [item for item in interfaces if item["name"] == chosen]
        lines = []
        for item in candidates:
            kind = "Wi-Fi" if item["is_wifi"] else "Сеть"
            status = "подключён" if item["is_up"] else "неактивен"
            lines.append(f'{kind}: {item["name"]} ({status}) — {", ".join(item["addresses"])}')
        address_var.set("\n".join(lines) if lines else "IPv4-адрес не найден. Подключите компьютер к школьной сети и нажмите «Обновить».")
    combo.bind("<<ComboboxSelected>>", refresh_addresses)
    refresh_addresses()

    def refresh_network_list() -> None:
        nonlocal interfaces
        interfaces = network_interfaces()
        available_names = [automatic] + [str(item["name"]) for item in interfaces]
        combo["values"] = available_names
        if interface_var.get() not in available_names:
            interface_var.set(automatic)
        refresh_addresses()

    password_card = ttk.Frame(outer, style="Card.TFrame", padding=16)
    password_card.pack(fill="x", pady=(0, 12))
    ttk.Label(password_card, text="2. Доступ учителя", style="CardTitle.TLabel").pack(anchor="w")
    ttk.Label(password_card, text="Пароль панели учителя. Сохраните его — он понадобится для входа в браузере.", style="Card.TLabel", wraplength=570).pack(anchor="w", pady=(8, 7))
    password_row = ttk.Frame(password_card, style="Card.TFrame")
    password_row.pack(fill="x")
    password_var = tk.StringVar(value=password)
    password_entry = ttk.Entry(password_row, textvariable=password_var, state="readonly", font=("Consolas", 11))
    password_entry.pack(side="left", fill="x", expand=True)

    def copy_password() -> None:
        root.clipboard_clear()
        root.clipboard_append(password_var.get())
        root.update()
        messagebox.showinfo("Classroom Cloud", "Пароль скопирован в буфер обмена.", parent=root)
    ttk.Button(password_row, text="Копировать", command=copy_password).pack(side="left", padx=(8, 0))
    ttk.Label(password_card, text=f"Файл пароля: {data_dir / 'teacher-password.txt'}", style="Card.TLabel", wraplength=570).pack(anchor="w", pady=(7, 0))

    startup_card = ttk.Frame(outer, style="Card.TFrame", padding=16)
    startup_card.pack(fill="x", pady=(0, 12))
    ttk.Label(startup_card, text="3. Автоматический запуск", style="CardTitle.TLabel").pack(anchor="w")
    startup_var = tk.BooleanVar(value=autostart_enabled())
    ttk.Checkbutton(
        startup_card,
        text="Создать запись в реестре для автоматического запуска приложения",
        variable=startup_var,
    ).pack(anchor="w", pady=(8, 2))
    ttk.Label(
        startup_card,
        text="Запись будет создана только для текущего пользователя Windows (HKCU). Права администратора не требуются.",
        style="Card.TLabel",
        wraplength=570,
    ).pack(anchor="w")

    status_var = tk.StringVar(value="")
    ttk.Label(outer, textvariable=status_var, style="Sub.TLabel", wraplength=590).pack(anchor="w", pady=(0, 8))
    result = {"saved": False}

    def save_and_close() -> None:
        chosen = interface_var.get()
        selected_name = None if chosen == automatic else chosen
        try:
            set_autostart(startup_var.get())
            updated_settings = load_settings(data_dir)
            updated_settings.update({
                "network_interface": selected_name,
                "setup_completed": True,
            })
            save_settings(data_dir, updated_settings)
        except Exception as exc:
            messagebox.showerror("Не удалось сохранить настройки", str(exc), parent=root)
            return
        result["saved"] = True
        root.destroy()

    buttons = ttk.Frame(outer)
    buttons.pack(fill="x", side="bottom")
    ttk.Button(buttons, text="Обновить список сетей", command=refresh_network_list).pack(side="left")
    ttk.Button(buttons, text="Сохранить и запустить", style="Primary.TButton", command=save_and_close).pack(side="right")
    ttk.Button(buttons, text="Отмена", command=root.destroy).pack(side="right", padx=(0, 8))

    root.protocol("WM_DELETE_WINDOW", root.destroy)
    root.mainloop()
    return result["saved"]
