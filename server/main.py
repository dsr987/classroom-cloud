from __future__ import annotations

import asyncio
import hashlib
import hmac
import json
import logging
import os
import secrets
import socket
import shutil
import sqlite3
import sys
from contextlib import asynccontextmanager, contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Annotated
from urllib.parse import urlparse
from uuid import uuid4

from fastapi import Depends, FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from desktop_setup import load_settings
from network_utils import selected_addresses

APP_DIR = Path(__file__).resolve().parent
STATIC_DIR = APP_DIR / "static"
MAX_UPLOAD_BYTES = 50 * 1024 * 1024
MAX_TEXT_LENGTH = 20_000
MAX_COMPUTERS = 60
DEFAULT_COMPUTERS = 6
CLIENT_QUEUES: set[asyncio.Queue[str]] = set()


def data_directory() -> Path:
    configured = os.environ.get("CLASSROOM_CLOUD_DATA_DIR")
    if configured:
        return Path(configured).expanduser().resolve()
    if os.name == "nt":
        root = Path(os.environ.get("LOCALAPPDATA", Path.home()))
        return root / "ClassroomCloud"
    return Path.home() / ".local" / "share" / "classroom-cloud"


DATA_DIR = data_directory()
UPLOAD_DIR = DATA_DIR / "uploads"
DB_PATH = DATA_DIR / "classroom.sqlite3"
PASSWORD_PATH = DATA_DIR / "teacher-password.txt"
SECRET_PATH = DATA_DIR / "session-secret.txt"


def read_or_create_secret(path: Path, size: int = 32) -> str:
    if path.exists():
        return path.read_text(encoding="utf-8").strip()
    value = secrets.token_urlsafe(size)
    path.write_text(value, encoding="utf-8")
    try:
        os.chmod(path, 0o600)
    except OSError:
        pass
    return value


def teacher_password() -> str:
    configured = os.environ.get("CLASSROOM_CLOUD_PASSWORD")
    if configured:
        return configured
    return read_or_create_secret(PASSWORD_PATH, 18)


SESSION_SECRET = ""


@contextmanager
def db():
    connection = sqlite3.connect(DB_PATH, timeout=15)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    try:
        yield connection
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()


def initialize_database() -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    with db() as connection:
        connection.executescript(
            """
            CREATE TABLE IF NOT EXISTS materials (
                id TEXT PRIMARY KEY,
                title TEXT NOT NULL,
                kind TEXT NOT NULL CHECK(kind IN ('text', 'link', 'file')),
                body TEXT,
                stored_name TEXT,
                original_name TEXT,
                created_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS recipients (
                material_id TEXT NOT NULL REFERENCES materials(id) ON DELETE CASCADE,
                pc_id INTEGER NOT NULL CHECK(pc_id BETWEEN 1 AND 60),
                PRIMARY KEY(material_id, pc_id)
            );
            """
        )
        schema = connection.execute(
            "SELECT sql FROM sqlite_master WHERE type='table' AND name='recipients'"
        ).fetchone()
        if schema and "BETWEEN 1 AND 6" in (schema["sql"] or ""):
            connection.executescript(
                """
                CREATE TABLE recipients_new (
                    material_id TEXT NOT NULL REFERENCES materials(id) ON DELETE CASCADE,
                    pc_id INTEGER NOT NULL CHECK(pc_id BETWEEN 1 AND 60),
                    PRIMARY KEY(material_id, pc_id)
                );
                INSERT INTO recipients_new(material_id, pc_id)
                    SELECT material_id, pc_id FROM recipients;
                DROP TABLE recipients;
                ALTER TABLE recipients_new RENAME TO recipients;
                """
            )
        connection.execute("CREATE INDEX IF NOT EXISTS idx_recipients_pc ON recipients(pc_id)")


def computer_count() -> int:
    value = load_settings(DATA_DIR).get("computer_count", DEFAULT_COMPUTERS)
    try:
        return max(1, min(MAX_COMPUTERS, int(value)))
    except (TypeError, ValueError):
        return DEFAULT_COMPUTERS


def session_value() -> str:
    digest = hmac.new(SESSION_SECRET.encode(), b"classroom-cloud-teacher", hashlib.sha256)
    return digest.hexdigest()


def require_teacher(request: Request) -> None:
    supplied = request.cookies.get("teacher_session", "")
    if not hmac.compare_digest(supplied, session_value()):
        raise HTTPException(status_code=401, detail="Требуется вход учителя")


class LoginPayload(BaseModel):
    password: str


class ClassroomSettingsPayload(BaseModel):
    computer_count: int = Field(ge=1, le=MAX_COMPUTERS)


def notify_clients() -> None:
    for queue in tuple(CLIENT_QUEUES):
        try:
            queue.put_nowait("refresh")
        except asyncio.QueueFull:
            pass


def material_dict(row: sqlite3.Row, recipients: list[int]) -> dict:
    return {
        "id": row["id"],
        "title": row["title"],
        "kind": row["kind"],
        "body": row["body"],
        "original_name": row["original_name"],
        "created_at": row["created_at"],
        "recipients": recipients,
        "download_url": f"/api/files/{row['id']}" if row["kind"] == "file" else None,
    }


@asynccontextmanager
async def lifespan(_: FastAPI):
    global SESSION_SECRET
    initialize_database()
    SESSION_SECRET = read_or_create_secret(SECRET_PATH)
    password = teacher_password()
    logging.getLogger("classroom_cloud").info("Teacher password file: %s", PASSWORD_PATH)
    if sys.stdout is not None:
        if not os.environ.get("CLASSROOM_CLOUD_PASSWORD"):
            print(f"\nПароль панели учителя: {password}")
            print(f"Файл с паролем: {PASSWORD_PATH}")
        print(f"Каталог данных: {DATA_DIR}")
    yield


app = FastAPI(title="Classroom Cloud", version="0.1.0", lifespan=lifespan)
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


@app.get("/", response_class=HTMLResponse)
async def root():
    return HTMLResponse(
        '<main style="font:16px sans-serif;padding:2rem">'
        '<h1>Classroom Cloud</h1><p>Панель учителя: <a href="/teacher">/teacher</a></p>'
        f'<p>Страницы учеников: /pc/1 … /pc/{computer_count()}</p></main>'
    )


@app.get("/teacher", response_class=HTMLResponse)
async def teacher_page():
    return FileResponse(STATIC_DIR / "teacher.html")


@app.get("/pc/{pc_id}", response_class=HTMLResponse)
async def student_page(pc_id: int):
    if not 1 <= pc_id <= computer_count():
        raise HTTPException(status_code=404, detail="Неизвестный номер компьютера")
    return FileResponse(STATIC_DIR / "student.html")


@app.get("/health")
async def health():
    return {"status": "ok", "version": app.version, "computers": computer_count()}


@app.post("/api/login")
async def login(payload: LoginPayload):
    if not hmac.compare_digest(payload.password, teacher_password()):
        raise HTTPException(status_code=401, detail="Неверный пароль")
    response = JSONResponse({"ok": True})
    response.set_cookie(
        "teacher_session",
        session_value(),
        httponly=True,
        samesite="strict",
        secure=False,
        max_age=60 * 60 * 12,
        path="/",
    )
    return response


@app.post("/api/logout")
async def logout(_: None = Depends(require_teacher)):
    response = JSONResponse({"ok": True})
    response.delete_cookie("teacher_session", path="/")
    return response


@app.get("/api/session")
async def session_status(_: None = Depends(require_teacher)):
    return {"authenticated": True}


@app.get("/api/classroom")
async def classroom_info():
    return {"computer_count": computer_count()}


@app.get("/api/materials")
async def student_materials(pc_id: int):
    if not 1 <= pc_id <= computer_count():
        raise HTTPException(status_code=400, detail=f"pc_id должен быть от 1 до {computer_count()}")
    with db() as connection:
        rows = connection.execute(
            """
            SELECT m.* FROM materials m
            JOIN recipients r ON r.material_id = m.id
            WHERE r.pc_id = ?
            ORDER BY m.created_at DESC, m.rowid DESC
            """,
            (pc_id,),
        ).fetchall()
        result = []
        for row in rows:
            recipients = [
                item["pc_id"]
                for item in connection.execute(
                    "SELECT pc_id FROM recipients WHERE material_id = ? ORDER BY pc_id",
                    (row["id"],),
                ).fetchall()
            ]
            result.append(material_dict(row, recipients))
    return result


@app.get("/api/admin/network")
async def admin_network(_: None = Depends(require_teacher)):
    settings = load_settings(DATA_DIR)
    preferred = settings.get("network_interface")
    addresses = selected_addresses(preferred) if preferred else selected_addresses()
    return {"addresses": addresses, "port": 8765, "selected_interface": preferred}


@app.get("/api/admin/settings")
async def admin_settings(_: None = Depends(require_teacher)):
    return {"computer_count": computer_count(), "max_computers": MAX_COMPUTERS}


@app.put("/api/admin/settings")
async def update_admin_settings(payload: ClassroomSettingsPayload, _: None = Depends(require_teacher)):
    from desktop_setup import save_settings
    settings = load_settings(DATA_DIR)
    settings["computer_count"] = payload.computer_count
    save_settings(DATA_DIR, settings)
    notify_clients()
    return {"computer_count": payload.computer_count, "max_computers": MAX_COMPUTERS}


@app.get("/api/admin/materials")
async def admin_materials(_: None = Depends(require_teacher)):
    with db() as connection:
        rows = connection.execute(
            "SELECT * FROM materials ORDER BY created_at DESC"
        ).fetchall()
        result = []
        for row in rows:
            recipients = [
                item["pc_id"]
                for item in connection.execute(
                    "SELECT pc_id FROM recipients WHERE material_id = ? ORDER BY pc_id",
                    (row["id"],),
                ).fetchall()
            ]
            result.append(material_dict(row, recipients))
    return result


@app.post("/api/admin/materials")
async def create_material(
    title: Annotated[str, Form()],
    kind: Annotated[str, Form()],
    targets: Annotated[list[str], Form()],
    body: Annotated[str, Form()] = "",
    upload: UploadFile | None = File(default=None),
    _: None = Depends(require_teacher),
):
    title = title.strip()[:160]
    if not title:
        raise HTTPException(status_code=400, detail="Укажите заголовок")
    if kind not in {"text", "link", "file"}:
        raise HTTPException(status_code=400, detail="Неизвестный тип материала")

    if "all" in targets:
        pc_ids = list(range(1, computer_count() + 1))
    else:
        try:
            pc_ids = sorted({int(value) for value in targets})
        except ValueError:
            raise HTTPException(status_code=400, detail="Некорректный список компьютеров")
        if not pc_ids or any(value < 1 or value > computer_count() for value in pc_ids):
            raise HTTPException(status_code=400, detail=f"Выберите компьютеры 1–{computer_count()}")

    stored_name = None
    original_name = None
    if kind == "file":
        if upload is None or not upload.filename:
            raise HTTPException(status_code=400, detail="Выберите файл")
        original_name = Path(upload.filename.replace("\\", "/")).name[:240]
        stored_name = f"{uuid4().hex}.bin"
        destination = UPLOAD_DIR / stored_name
        size = 0
        try:
            with destination.open("wb") as output:
                while chunk := await upload.read(1024 * 1024):
                    size += len(chunk)
                    if size > MAX_UPLOAD_BYTES:
                        raise HTTPException(status_code=413, detail="Максимальный размер файла — 50 МБ")
                    output.write(chunk)
        except Exception:
            destination.unlink(missing_ok=True)
            raise
        finally:
            await upload.close()
        body = ""
    elif kind == "text":
        body = body.strip()
        if not body or len(body) > MAX_TEXT_LENGTH:
            raise HTTPException(status_code=400, detail="Текст должен содержать от 1 до 20000 символов")
    else:
        body = body.strip()
        parsed = urlparse(body)
        if parsed.scheme not in {"http", "https"} or not parsed.netloc:
            raise HTTPException(status_code=400, detail="Ссылка должна начинаться с http:// или https://")

    material_id = uuid4().hex
    created_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
    try:
        with db() as connection:
            connection.execute(
                """INSERT INTO materials
                (id, title, kind, body, stored_name, original_name, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)""",
                (material_id, title, kind, body, stored_name, original_name, created_at),
            )
            connection.executemany(
                "INSERT INTO recipients(material_id, pc_id) VALUES (?, ?)",
                [(material_id, pc_id) for pc_id in pc_ids],
            )
    except Exception:
        if stored_name:
            (UPLOAD_DIR / stored_name).unlink(missing_ok=True)
        raise
    notify_clients()
    return {"ok": True, "id": material_id, "recipients": pc_ids}


@app.delete("/api/admin/materials/{material_id}")
async def delete_material(material_id: str, _: None = Depends(require_teacher)):
    with db() as connection:
        row = connection.execute(
            "SELECT stored_name FROM materials WHERE id = ?", (material_id,)
        ).fetchone()
        if row is None:
            raise HTTPException(status_code=404, detail="Материал не найден")
        connection.execute("DELETE FROM materials WHERE id = ?", (material_id,))
    if row["stored_name"]:
        (UPLOAD_DIR / row["stored_name"]).unlink(missing_ok=True)
    notify_clients()
    return {"ok": True}


@app.get("/api/files/{material_id}")
async def download_file(material_id: str, pc_id: int):
    with db() as connection:
        row = connection.execute(
            "SELECT * FROM materials WHERE id = ? AND kind = 'file'", (material_id,)
        ).fetchone()
        if row is None:
            raise HTTPException(status_code=404, detail="Файл не найден")
        if not 1 <= pc_id <= computer_count():
            raise HTTPException(status_code=400, detail="Некорректный номер компьютера")
        allowed = connection.execute(
            "SELECT 1 FROM recipients WHERE material_id = ? AND pc_id = ?",
            (material_id, pc_id),
        ).fetchone()
        if allowed is None:
            raise HTTPException(status_code=403, detail="Материал не предназначен этому компьютеру")
        path = UPLOAD_DIR / row["stored_name"]
        filename = row["original_name"] or "material"
    if not path.is_file():
        raise HTTPException(status_code=404, detail="Файл отсутствует в хранилище")
    return FileResponse(path, filename=filename, media_type="application/octet-stream")


@app.get("/api/events")
async def events(request: Request, pc_id: int):
    if not 1 <= pc_id <= computer_count():
        raise HTTPException(status_code=400, detail="Некорректный номер компьютера")
    queue: asyncio.Queue[str] = asyncio.Queue(maxsize=4)
    CLIENT_QUEUES.add(queue)

    async def stream():
        try:
            yield "event: ready\ndata: connected\n\n"
            while not await request.is_disconnected():
                try:
                    event = await asyncio.wait_for(queue.get(), timeout=20)
                    yield f"event: refresh\ndata: {event}\n\n"
                except asyncio.TimeoutError:
                    yield ": keep-alive\n\n"
        finally:
            CLIENT_QUEUES.discard(queue)

    return StreamingResponse(
        stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
