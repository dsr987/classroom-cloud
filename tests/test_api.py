def login(client):
    response = client.post("/api/login", json={"password": "test-teacher-password"})
    assert response.status_code == 200


def publish(client, title, target_ids, kind="text", body="Sample task"):
    return client.post(
        "/api/admin/materials",
        data={"title": title, "kind": kind, "body": body, "targets": target_ids},
    )


def test_health_and_student_pages(client):
    assert client.get("/health").json()["status"] == "ok"
    assert client.get("/pc/1").status_code == 200
    assert client.get("/pc/6").status_code == 200
    assert client.get("/pc/7").status_code == 404


def test_teacher_api_requires_login(client):
    assert client.get("/api/admin/materials").status_code == 401
    login(client)
    assert client.get("/api/session").json()["authenticated"] is True


def test_publish_to_all_and_individual_computers(client):
    login(client)
    all_result = publish(client, "Общее задание", ["all"])
    assert all_result.status_code == 200
    assert all_result.json()["recipients"] == [1, 2, 3, 4, 5, 6]

    selected = publish(client, "Для компьютеров 2 и 5", ["2", "5"])
    assert selected.status_code == 200
    assert selected.json()["recipients"] == [2, 5]

    assert [item["title"] for item in client.get("/api/materials?pc_id=1").json()] == ["Общее задание"]
    assert {item["title"] for item in client.get("/api/materials?pc_id=2").json()} == {
        "Общее задание", "Для компьютеров 2 и 5"
    }
    assert [item["title"] for item in client.get("/api/materials?pc_id=5").json()] == [
        "Для компьютеров 2 и 5", "Общее задание"
    ]


def test_file_download_is_limited_to_recipients(client):
    login(client)
    response = client.post(
        "/api/admin/materials",
        data={"title": "Файл", "kind": "file", "targets": "3"},
        files={"upload": ("task.txt", b"Task contents", "text/plain")},
    )
    assert response.status_code == 200
    material_id = response.json()["id"]
    assert client.get(f"/api/files/{material_id}?pc_id=3").content == b"Task contents"
    assert client.get(f"/api/files/{material_id}?pc_id=2").status_code == 403
    assert client.get(f"/api/files/{material_id}").status_code == 422


def test_delete_material(client):
    login(client)
    created = publish(client, "Удаляемое", ["1"])
    material_id = created.json()["id"]
    deleted = client.delete(f"/api/admin/materials/{material_id}")
    assert deleted.status_code == 200
    assert client.get("/api/materials?pc_id=1").json() == []
