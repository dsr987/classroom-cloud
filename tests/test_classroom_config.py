import sqlite3

import server.main as application


def login(client):
    response = client.post("/api/login", json={"password": "test-teacher-password"})
    assert response.status_code == 200


def test_classroom_size_controls_pages_health_and_broadcast(client):
    login(client)
    assert client.get("/api/admin/settings").json()["computer_count"] == 6

    updated = client.put("/api/admin/settings", json={"computer_count": 12})
    assert updated.status_code == 200
    assert updated.json()["computer_count"] == 12
    assert client.get("/health").json()["computers"] == 12
    assert client.get("/api/classroom").json()["computer_count"] == 12
    assert client.get("/pc/12").status_code == 200
    assert client.get("/pc/13").status_code == 404

    published = client.post(
        "/api/admin/materials",
        data={"title": "Для всего класса", "kind": "text", "body": "Задание", "targets": "all"},
    )
    assert published.status_code == 200
    assert published.json()["recipients"] == list(range(1, 13))
    assert client.get("/api/materials?pc_id=12").json()[0]["title"] == "Для всего класса"


def test_classroom_size_is_bounded(client):
    login(client)
    assert client.put("/api/admin/settings", json={"computer_count": 0}).status_code == 422
    assert client.put("/api/admin/settings", json={"computer_count": 61}).status_code == 422


def test_teacher_settings_require_authentication(client):
    assert client.get("/api/admin/settings").status_code == 401
    assert client.put("/api/admin/settings", json={"computer_count": 12}).status_code == 401


def test_migrate_existing_six_computer_database(tmp_path, monkeypatch):
    data_dir = tmp_path / "legacy-data"
    data_dir.mkdir()
    database_path = data_dir / "classroom.sqlite3"
    connection = sqlite3.connect(database_path)
    connection.executescript(
        """
        CREATE TABLE materials (
            id TEXT PRIMARY KEY,
            title TEXT NOT NULL,
            kind TEXT NOT NULL CHECK(kind IN ('text', 'link', 'file')),
            body TEXT,
            stored_name TEXT,
            original_name TEXT,
            created_at TEXT NOT NULL
        );
        CREATE TABLE recipients (
            material_id TEXT NOT NULL REFERENCES materials(id) ON DELETE CASCADE,
            pc_id INTEGER NOT NULL CHECK(pc_id BETWEEN 1 AND 6),
            PRIMARY KEY(material_id, pc_id)
        );
        INSERT INTO materials(id, title, kind, body, created_at)
            VALUES ('legacy', 'Старое задание', 'text', 'Сохранить', '2026-01-01T00:00:00+00:00');
        INSERT INTO recipients(material_id, pc_id) VALUES ('legacy', 6);
        """
    )
    connection.commit()
    connection.close()

    monkeypatch.setattr(application, "DATA_DIR", data_dir)
    monkeypatch.setattr(application, "UPLOAD_DIR", data_dir / "uploads")
    monkeypatch.setattr(application, "DB_PATH", database_path)
    application.initialize_database()

    connection = sqlite3.connect(database_path)
    row = connection.execute("SELECT material_id, pc_id FROM recipients").fetchone()
    schema = connection.execute(
        "SELECT sql FROM sqlite_master WHERE type='table' AND name='recipients'"
    ).fetchone()[0]
    connection.close()
    assert row == ("legacy", 6)
    assert "BETWEEN 1 AND 60" in schema
