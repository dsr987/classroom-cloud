import os
import shutil
import tempfile
from pathlib import Path

_TEST_DATA = tempfile.mkdtemp(prefix="classroom-cloud-tests-")
os.environ["CLASSROOM_CLOUD_DATA_DIR"] = _TEST_DATA
os.environ["CLASSROOM_CLOUD_PASSWORD"] = "test-teacher-password"

from fastapi.testclient import TestClient
from server.main import app


def pytest_sessionfinish(session, exitstatus):
    import shutil
    shutil.rmtree(_TEST_DATA, ignore_errors=True)


import pytest


@pytest.fixture()
def client():
    from server.main import DATA_DIR
    shutil.rmtree(DATA_DIR, ignore_errors=True)
    with TestClient(app) as test_client:
        yield test_client
