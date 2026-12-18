from fastapi.testclient import TestClient

from src.deployment import build_app


def test_deployed_app_requires_operator_and_preserves_same_origin_api(tmp_path):
    frontend = tmp_path / "frontend"
    frontend.mkdir()
    (frontend / "index.html").write_text("<html>Booktures</html>")
    password = "test-only-password-12345"
    app = build_app(tmp_path / "data", frontend, password, "https://booktures.example")
    with TestClient(app) as client:
        assert client.get("/health").status_code == 200
        assert client.get("/").status_code == 401
        assert client.get("/api/books").status_code == 401
        assert client.get("/", auth=("booktures", "wrong")).status_code == 401
        auth = ("booktures", password)
        response = client.get("/", auth=auth)
        assert response.status_code == 200
        assert "Booktures" in response.text
        assert response.headers["cache-control"] == "private, no-store"
        assert client.get("/api/books", auth=auth).json() == []
        assert client.post("/api/books/upload", auth=auth,
                           headers={"Origin": "https://other.example"}).status_code == 403
        assert client.post("/api/books/upload", auth=auth,
                           headers={"Content-Length": "100000000"}).status_code == 413


def test_deployed_app_fails_closed_for_weak_password(tmp_path):
    import pytest
    with pytest.raises(ValueError, match="password"):
        build_app(tmp_path, tmp_path, "", "https://booktures.example")

def test_mounted_upload_bounds_actual_bytes_even_with_small_declared_length(tmp_path, monkeypatch):
    from src import deployment
    from src.api import create_app

    frontend = tmp_path / "frontend"
    frontend.mkdir()
    (frontend / "index.html").write_text("<html>Booktures</html>")
    monkeypatch.setattr(
        deployment, "create_app",
        lambda root, **kwargs: create_app(root, max_upload_bytes=10, **kwargs),
    )
    password = "test-only-password-12345"
    app = build_app(tmp_path / "data", frontend, password, "https://booktures.example")
    boundary = "booktures-mount-test"
    body = (
        f"--{boundary}\r\n"
        'Content-Disposition: form-data; name="file"; filename="large.pdf"\r\n'
        "Content-Type: application/pdf\r\n\r\n"
    ).encode() + b"x" * (2 * 1024 * 1024) + f"\r\n--{boundary}--\r\n".encode()
    with TestClient(app) as client:
        auth = ("booktures", password)
        response = client.post(
            "/api/books/upload", auth=auth, content=body,
            headers={"Content-Type": f"multipart/form-data; boundary={boundary}", "Content-Length": "1"},
        )
        assert response.status_code == 413
        assert client.post(
            "/api/books/upload", auth=auth, headers={"Content-Length": "-1"}
        ).status_code == 400
        assert client.get("/api/books", auth=auth).json() == []
