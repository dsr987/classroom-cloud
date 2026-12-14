from __future__ import annotations

import argparse
import ctypes
import logging
import os
import sys
from logging.handlers import RotatingFileHandler
from pathlib import Path

import uvicorn

from server.main import DATA_DIR, app

_MUTEX_HANDLE = None


def configure_logging() -> Path:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    log_path = DATA_DIR / "classroom-cloud.log"
    handler = RotatingFileHandler(
        log_path, maxBytes=2 * 1024 * 1024, backupCount=3, encoding="utf-8"
    )
    logging.basicConfig(
        level=logging.INFO,
        handlers=[handler],
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        force=True,
    )
    return log_path


def acquire_single_instance() -> bool:
    global _MUTEX_HANDLE
    if os.name != "nt":
        return True
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.CreateMutexW.argtypes = [ctypes.c_void_p, ctypes.c_bool, ctypes.c_wchar_p]
    kernel32.CreateMutexW.restype = ctypes.c_void_p
    ctypes.set_last_error(0)
    handle = kernel32.CreateMutexW(None, False, "Local\\ClassroomCloudServer")
    if not handle:
        raise ctypes.WinError(ctypes.get_last_error())
    _MUTEX_HANDLE = handle
    if ctypes.get_last_error() == 183:  # ERROR_ALREADY_EXISTS
        return False
    return True


def main() -> int:
    parser = argparse.ArgumentParser(description="Classroom Cloud server")
    parser.add_argument(
        "--background",
        action="store_true",
        help="Run silently in the background (used by Windows autostart)",
    )
    args = parser.parse_args()
    log_path = configure_logging()

    if not acquire_single_instance():
        logging.info("Another Classroom Cloud server instance is already running.")
        return 0

    logging.info("Starting Classroom Cloud (background=%s)", args.background)
    logging.info("Log file: %s", log_path)
    try:
        uvicorn.run(
            app,
            host="0.0.0.0",
            port=8765,
            log_config=None,
            access_log=False,
        )
    except Exception:
        logging.exception("Classroom Cloud stopped because of an unhandled error.")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
