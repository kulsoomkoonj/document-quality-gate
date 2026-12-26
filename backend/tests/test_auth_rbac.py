from fastapi.testclient import TestClient

from tests.conftest import CSRF, login


def test_login_refresh_rotation_and_logout(client: TestClient, users):
    login(client, "admin", "AdminDemo!2026")
    me = client.get("/api/auth/me")
    assert me.status_code == 200
    assert me.json()["role"] == "admin"
    first_refresh = client.cookies.get("dqg_refresh")
    refreshed = client.post("/api/auth/refresh", headers=CSRF)
    assert refreshed.status_code == 200
    second_refresh = client.cookies.get("dqg_refresh")
    assert first_refresh and second_refresh and first_refresh != second_refresh

    reuse = TestClient(client.app)
    reuse.cookies.set("dqg_refresh", first_refresh)
    reused = reuse.post("/api/auth/refresh", headers=CSRF)
    assert reused.status_code == 401

    login(client, "admin", "AdminDemo!2026")
    logged_out = client.post("/api/auth/logout", headers=CSRF)
    assert logged_out.status_code == 200
    assert client.get("/api/auth/me").status_code == 401


def test_login_rejects_bad_password(client: TestClient, users):
    response = client.post(
        "/api/auth/login",
        json={"username": "admin", "password": "wrong-password"},
        headers=CSRF,
    )
    assert response.status_code == 401


def test_csrf_required_on_login(client: TestClient, users):
    response = client.post("/api/auth/login", json={"username": "admin", "password": "AdminDemo!2026"})
    assert response.status_code == 403


def test_rbac_operator_cannot_review_or_edit_thresholds(client: TestClient, users, profile):
    login(client, "operator", "OperatorDemo!2026")
    assert client.get("/api/audit").status_code == 403
    assert client.get("/api/review-queue").status_code == 403
    denied = client.put(
        f"/api/threshold-profiles/{profile.id}",
        json={"thresholds": profile.thresholds},
        headers=CSRF,
    )
    assert denied.status_code == 403


def test_rbac_reviewer_cannot_edit_thresholds(client: TestClient, users, profile):
    login(client, "reviewer", "ReviewerDemo!2026")
    assert client.get("/api/audit").status_code == 200
    denied = client.put(
        f"/api/threshold-profiles/{profile.id}",
        json={"thresholds": profile.thresholds},
        headers=CSRF,
    )
    assert denied.status_code == 403


def test_admin_can_version_thresholds(client: TestClient, users, profile):
    login(client, "admin", "AdminDemo!2026")
    updated = dict(profile.thresholds)
    updated["blur"] = {**updated["blur"], "pass_min": 95.0}
    response = client.put(
        f"/api/threshold-profiles/{profile.id}",
        json={"thresholds": updated},
        headers=CSRF,
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["version"] == 2
    assert body["thresholds"]["blur"]["pass_min"] == 95.0
    assert body["is_active"] is True
    listed = client.get("/api/threshold-profiles").json()
    versions = [item["version"] for item in listed if item["name"] == "default"]
    assert 1 in versions and 2 in versions
