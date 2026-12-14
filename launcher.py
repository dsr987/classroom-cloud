from __future__ import annotations

import argparse
import ctypes
import logging
import os
import subprocess
import sys
import threading
import time
from logging.handlers import RotatingFileHandler
from pathlib import Path

import uvicorn

from desktop_setup import config_path, run_setup_wizard
from server.main import DATA_DIR, app, teacher_password

_MUTEX_HANDLE = None
_KERNEL32 = None


def configure_logging() -> Path:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    log_path = DATA_DIR / "classroom-cloud.log"
    handler = RotatingFileHandler(log_path, maxBytes=2 * 1024 * 1024, backupCount=3, encoding="utf-8")
    logging.basicConfig(level=logging.INFO, handlers=[handler], format="%(asctime)s %(levelname)s %(name)s: %(message)s", force=True)
    return log_path


def acquire_single_instance() -> bool:
    global _MUTEX_HANDLE, _KERNEL32
    if os.name != "nt":
        return True
    _KERNEL32 = ctypes.WinDLL("kernel32", use_last_error=True)
    _KERNEL32.CreateMutexW.argtypes = [ctypes.c_void_p, ctypes.c_bool, ctypes.c_wchar_p]
    _KERNEL32.CreateMutexW.restype = ctypes.c_void_p
    ctypes.set_last_error(0)
    handle = _KERNEL32.CreateMutexW(None, False, "Local\\ClassroomCloudServer")
    if not handle:
        raise ctypes.WinError(ctypes.get_last_error())
    _MUTEX_HANDLE = handle
    if ctypes.get_last_error() == 183:
        release_single_instance()
        return False
    return True


def release_single_instance() -> None:
    global _MUTEX_HANDLE
    if _MUTEX_HANDLE and _KERNEL32:
        _KERNEL32.CloseHandle.argtypes = [ctypes.c_void_p]
        _KERNEL32.CloseHandle(_MUTEX_HANDLE)
        _MUTEX_HANDLE = None


def executable_command(*arguments: str) -> list[str]:
    if getattr(sys, "frozen", False):
        return [sys.executable, *arguments]
    return [sys.executable, str(Path(__file__).resolve()), *arguments]


def launch_detached(*arguments: str) -> None:
    flags = subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP if os.name == "nt" else 0
    subprocess.Popen(executable_command(*arguments), cwd=str(Path(sys.executable).resolve().parent),
                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                     close_fds=True, creationflags=flags)


def relaunch_after_exit() -> None:
    launch_detached("--background", "--restart-delay", "2")


def run_with_tray(server: uvicorn.Server) -> str:
    try:
        import pystray
        from PIL import Image
    except ImportError as exc:
        raise RuntimeError("System tray dependencies are missing.") from exc

    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        icon_path = Path(sys._MEIPASS) / "assets" / "classroom-cloud.ico"
    else:
        icon_path = Path(__file__).resolve().parent / "assets" / "classroom-cloud.ico"
    if not icon_path.is_file():
        raise FileNotFoundError(f"Tray icon was not found: {icon_path}")

    action = {"value": "exit"}

    def stop(icon, _item, requested_action: str) -> None:
        action["value"] = requested_action
        logging.info("Tray command selected: %s", requested_action)
        server.should_exit = True
        icon.stop()

    menu = pystray.Menu(
        pystray.MenuItem("Настройки", lambda icon, item: launch_detached("--settings")),
        pystray.Menu.SEPARATOR,
        pystray.MenuItem("Перезапустить", lambda icon, item: stop(icon, item, "restart")),
        pystray.MenuItem("Выйти из программы", lambda icon, item: stop(icon, item, "exit")),
    )
    tray_icon = pystray.Icon("ClassroomCloud", Image.open(icon_path).convert("RGBA"),
                             "Classroom Cloud — сервер запущен", menu)
    server_thread = threading.Thread(target=server.run, name="ClassroomCloudServer", daemon=True)
    server_thread.start()
    try:
        tray_icon.run()
    finally:
        server.should_exit = True
        server_thread.join(timeout=15)
        if server_thread.is_alive():
            logging.error("Server thread did not stop within 15 seconds.")
    return action["value"]


def main() -> int:
    parser = argparse.ArgumentParser(description="Classroom Cloud server")
    parser.add_argument("--background", action="store_true")
    parser.add_argument("--settings", action="store_true", help="Open the setup window")
    parser.add_argument("--no-setup", action="store_true", help="Skip first-run setup (CI only)")
    parser.add_argument("--no-tray", action="store_true", help="Disable the tray icon (CI only)")
    parser.add_argument("--restart-delay", type=float, default=0)
    args = parser.parse_args()

    if args.restart_delay > 0:
        time.sleep(min(args.restart_delay, 15))

    if args.settings:
        configure_logging()
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        return 0 if run_setup_wizard(DATA_DIR, teacher_password()) else 1

    if os.name == "nt" and not args.no_setup and not (DATA_DIR / "settings.json").exists():
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        if not run_setup_wizard(DATA_DIR, teacher_password()):
            return 0

    log_path = configure_logging()
    if not acquire_single_instance():
        logging.info("Another Classroom Cloud server instance is already running.")
        return 0

    logging.info("Starting Classroom Cloud (background=%s)", args.background)
    logging.info("Log file: %s", log_path)
    restart_requested = False
    try:
        server = uvicorn.Server(uvicorn.Config(app, host="0.0.0.0", port=8765, log_config=None, access_log=False))
        if os.name == "nt" and not args.no_tray:
            restart_requested = run_with_tray(server) == "restart"
        else:
            server.run()
    except Exception:
        logging.exception("Classroom Cloud stopped because of an unhandled error.")
        return 1
    finally:
        release_single_instance()

    if restart_requested:
        logging.info("Restart requested from the tray menu.")
        relaunch_after_exit()
    else:
        logging.info("Classroom Cloud exited.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
