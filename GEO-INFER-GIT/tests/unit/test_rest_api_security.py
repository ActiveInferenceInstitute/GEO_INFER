"""Security regression tests for the GEO-INFER-GIT repository-management API."""

import inspect

import pytest
from fastapi.testclient import TestClient

import geo_infer_git.api.rest_api as rest_api


class _StubManager:
    def __init__(self):
        self.config = {"repositories": {}}

    def clone_repositories(self, configs, parallel=False):
        return {}

    def list_branches(self, repo_id):
        return []


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setenv(rest_api.API_TOKEN_ENV, "secret-token")
    rest_api.app.dependency_overrides.clear()
    rest_api.app.dependency_overrides[rest_api.get_repo_manager] = lambda: (
        _StubManager()
    )
    with TestClient(rest_api.app) as test_client:
        yield test_client
    rest_api.app.dependency_overrides.clear()


def test_mutating_route_requires_api_token(client):
    response = client.post(
        "/repositories",
        json={"clone_url": "https://github.com/example/repo.git"},
    )
    assert response.status_code == 401
    assert "access-control-allow-origin" not in response.headers


def test_mutating_route_rejects_wrong_token(client):
    response = client.post(
        "/repositories",
        headers={"X-API-Key": "wrong"},
        json={"clone_url": "https://github.com/example/repo.git"},
    )
    assert response.status_code == 401


def test_mutating_route_fails_closed_without_configured_token(client, monkeypatch):
    monkeypatch.delenv(rest_api.API_TOKEN_ENV, raising=False)
    response = client.post(
        "/repositories",
        headers={"X-API-Key": "anything"},
        json={"clone_url": "https://github.com/example/repo.git"},
    )
    assert response.status_code == 503


def test_mutating_route_accepts_bearer_token(client, monkeypatch):
    monkeypatch.setattr(rest_api, "repository_records", {})
    monkeypatch.setattr(rest_api, "repo_manager", _StubManager())
    response = client.post(
        "/repositories",
        headers={"Authorization": "Bearer secret-token"},
        json={
            "name": "demo",
            "clone_url": "https://github.com/example/demo.git",
        },
    )
    assert response.status_code == 200


@pytest.mark.parametrize(
    "clone_url",
    [
        "file:///etc/passwd",
        "http://github.com/example/repo.git",
        "git://github.com/example/repo.git",
        "https://localhost/repo.git",
        "https://127.0.0.1/repo.git",
        "https://10.0.0.5/repo.git",
        "https://169.254.169.254/latest/meta-data",
        "https://metadata.google.internal/computeMetadata/v1",
        "https://[::1]/repo.git",
        "https://example.local/repo.git",
        "https://service.internal/repo.git",
        "ssh://git@github.com/example/repo.git",
    ],
)
def test_clone_url_rejects_local_and_metadata_targets(clone_url):
    with pytest.raises(ValueError):
        rest_api.validate_clone_url(clone_url)


def test_clone_url_allows_public_https():
    assert (
        rest_api.validate_clone_url("https://github.com/example/repo.git")
        == "https://github.com/example/repo.git"
    )


def test_clone_url_honors_host_allowlist(monkeypatch):
    monkeypatch.setenv(rest_api.ALLOWED_CLONE_HOSTS_ENV, "github.com")
    assert rest_api.validate_clone_url("https://github.com/example/repo.git")
    with pytest.raises(ValueError):
        rest_api.validate_clone_url("https://gitlab.com/example/repo.git")


def test_cors_config_has_no_wildcard():
    origins = rest_api.configured_allowed_origins()
    assert origins
    assert "*" not in origins


def test_cors_config_rejects_wildcard_env(monkeypatch):
    monkeypatch.setenv(rest_api.ALLOWED_ORIGINS_ENV, "*")
    with pytest.raises(ValueError):
        rest_api.configured_allowed_origins()


def test_cors_preflight_only_allows_trusted_origin(client):
    response = client.options(
        "/repositories",
        headers={
            "Origin": "https://evil.example",
            "Access-Control-Request-Method": "POST",
        },
    )
    assert response.headers.get("access-control-allow-origin") != "*"
    assert "access-control-allow-origin" not in response.headers


def test_run_api_defaults_to_loopback(monkeypatch):
    signature = inspect.signature(rest_api.run_api)
    assert signature.parameters["host"].default == "127.0.0.1"
    captured = {}

    def fake_run(app_path, host, port, reload, log_level):
        captured["host"] = host

    monkeypatch.setattr(rest_api, "initialize_api", lambda config_path=None: None)
    monkeypatch.setattr(rest_api.uvicorn, "run", fake_run)
    rest_api.run_api()
    assert captured["host"] == "127.0.0.1"
