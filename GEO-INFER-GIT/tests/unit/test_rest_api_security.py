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


@pytest.mark.parametrize(
    "name",
    [
        "",
        ".",
        "..",
        ".hidden",
        "../outside",
        "dir/repo",
        r"dir\repo",
        "/absolute",
        r"C:\repos",
        "a..b",
        "trailing.",
        "NUL.txt",
        "repo\n",
        "a" * 256,
    ],
)
def test_invalid_clone_name_is_rejected_before_record_or_task(
    client, monkeypatch, name
):
    monkeypatch.setattr(rest_api, "repository_records", {})

    async def unexpected_clone(*args):
        pytest.fail("invalid request scheduled a clone")

    monkeypatch.setattr(rest_api, "clone_repository_background", unexpected_clone)
    response = client.post(
        "/repositories",
        headers={"X-API-Key": "secret-token"},
        json={"name": name, "clone_url": "https://github.com/example/repo.git"},
    )
    assert response.status_code == 422
    assert response.json()["detail"][0]["loc"] == ["body", "name"]
    assert rest_api.repository_records == {}


@pytest.mark.parametrize("name", [None, "demo", "Geo_INFER-2.0"])
def test_repository_request_accepts_optional_and_portable_names(name):
    request = rest_api.RepositoryRequest(
        name=name, clone_url="https://github.com/example/repo.git"
    )
    assert request.name == name


def test_omitted_names_identify_the_record_and_clone_target(client, monkeypatch):
    manager = _StubManager()
    targets = []

    def capture_clones(configs, parallel=False):
        targets.extend(config["name"] for config in configs)
        return {}

    monkeypatch.setattr(manager, "clone_repositories", capture_clones)
    monkeypatch.setattr(rest_api, "repo_manager", manager)
    monkeypatch.setattr(rest_api, "repository_records", {})
    for remote, name in [
        ("alpha.git", "alpha"),
        ("beta.git-tools.git/?view=tree#section", "beta.git-tools"),
    ]:
        url = f"https://github.com/example/{remote}"
        response = client.post(
            "/repositories",
            headers={"X-API-Key": "secret-token"},
            json={"clone_url": url},
        )
        assert response.status_code == 200
        assert response.json()["id"] == f"github_{name}"
        assert response.json()["full_name"] == f"example/{name}"
        assert response.json()["name"] == name
        assert rest_api.RepoManager()._get_repo_name_from_url(url) == name
    assert set(rest_api.repository_records) == {"github_alpha", "github_beta.git-tools"}
    assert targets == ["alpha", "beta.git-tools"]

    conflict = client.post(
        "/repositories",
        headers={"X-API-Key": "secret-token"},
        json={"clone_url": "https://github.com/elsewhere/alpha.git"},
    )
    assert conflict.status_code == 409
    assert rest_api.repository_records["github_alpha"]["full_name"] == "example/alpha"
    assert targets == ["alpha", "beta.git-tools"]


@pytest.mark.parametrize(
    "remote", [".git", "..", ".hidden.git", "NUL.git", "a%2Fb.git"]
)
def test_invalid_derived_name_is_rejected_before_record_or_task(
    client, monkeypatch, remote
):
    monkeypatch.setattr(rest_api, "repository_records", {})

    async def unexpected_clone(*args):
        pytest.fail("invalid derived name scheduled a clone")

    monkeypatch.setattr(rest_api, "clone_repository_background", unexpected_clone)
    response = client.post(
        "/repositories",
        headers={"X-API-Key": "secret-token"},
        json={"clone_url": f"https://github.com/example/{remote}"},
    )
    assert response.status_code == 400
    assert "repository name" in response.json()["detail"]
    assert rest_api.repository_records == {}


@pytest.mark.parametrize(
    "config",
    [
        {"name": "../outside", "url": "https://example.org/repo.git"},
        {"url": "https://example.org/.."},
        {"url": "https://example.org/.git"},
    ],
)
def test_manager_rejects_unsafe_explicit_and_derived_names(
    tmp_path, config, monkeypatch
):
    def unexpected_clone(*args, **kwargs):
        pytest.fail("invalid target reached the Git client")

    monkeypatch.setattr(rest_api.git.Repo, "clone_from", unexpected_clone)
    manager = rest_api.RepoManager()
    manager.base_dir = tmp_path / "repos"
    with pytest.raises(ValueError, match="Invalid repository name"):
        manager._clone_single_repo(config)
    assert list(tmp_path.iterdir()) == []


def test_manager_rejects_redirected_existing_target(tmp_path, monkeypatch):
    manager = rest_api.RepoManager()
    manager.base_dir = tmp_path / "repos"
    target = manager.base_dir.resolve() / "demo"
    target.mkdir(parents=True)
    original_resolve = type(target).resolve

    def redirected(path, *args, **kwargs):
        if path == target:
            return tmp_path / "outside"
        return original_resolve(path, *args, **kwargs)

    monkeypatch.setattr(type(target), "resolve", redirected)
    with pytest.raises(ValueError, match="direct managed directory"):
        manager._clone_single_repo(
            {"name": "demo", "url": "https://example.org/demo.git"}
        )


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
