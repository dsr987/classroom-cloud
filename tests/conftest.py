from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import server.main as application


@pytest.fixture()
def client(tmp_path, monkeypatch):
    data_dir = tmp_path / "classroom-cloud-data"
    monkeypatch.setattr(application, "DATA_DIR", data_dir)
    monkeypatch.setattr(application, "UPLOAD_DIR", data_dir / "uploads")
    monkeypatch.setattr(application, "DB_PATH", data_dir / "classroom.sqlite3")
    monkeypatch.setattr(application, "PASSWORD_PATH", data_dir / "teacher-password.txt")
    monkeypatch.setattr(application, "SECRET_PATH", data_dir / "session-secret.txt")
    monkeypatch.setenv("CLASSROOM_CLOUD_PASSWORD", "test-teacher-password")
    with TestClient(application.app) as test_client:
        yield test_client
