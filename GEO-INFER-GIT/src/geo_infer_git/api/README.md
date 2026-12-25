# GEO-INFER-GIT/src/geo_infer_git/api

Api workspace within `GEO-INFER-GIT`.

## Contents

- `__init__.py`
- `errors.py`
- `rest_api.py`

## Public Interface

- `errors.py:ErrorHandlerMiddleware` (class)
- `errors.py:register_error_handlers` (function)
- `rest_api.py:configured_allowed_origins` (function)
- `rest_api.py:configured_api_token` (function)
- `rest_api.py:validate_clone_url` (function)
- `rest_api.py:require_api_token` (function)
- `rest_api.py:RepositoryRequest` (class)
- `rest_api.py:RepositoryResponse` (class)
- `rest_api.py:CloneRequest` (class)
- `rest_api.py:CloneResponse` (class)
- `rest_api.py:SyncRequest` (class)
- `rest_api.py:SyncResponse` (class)
- `rest_api.py:BranchRequest` (class)
- `rest_api.py:BranchResponse` (class)
- `rest_api.py:MergeRequest` (class)
- `rest_api.py:MergeResponse` (class)
- `rest_api.py:HealthResponse` (class)
- `rest_api.py:SystemStatusResponse` (class)
- `rest_api.py:get_repo_manager` (function)
- `rest_api.py:get_github_api` (function)

## Module Metadata

- Module: `GEO-INFER-GIT`
- Package: `geo_infer_git`
- Version: `0.5.1`
- Install: `uv sync --package geo-infer-git`
- Tests: `uv run python GEO-INFER-TEST/run_unified_tests.py --module GIT`

## Dependencies

- `urllib3>=2.0.6`
- `fastapi>=0.104.0`
- `starlette>=0.27.0`
- `GitPython>=3.1.0`
- `jsonschema>=4.17.0`
- `pydantic>=2.5.0`
- `pyyaml>=6.0`
- `requests>=2.28.1`
- `tqdm>=4.65.0`
- `uvicorn[standard]>=0.24.0`


## Validation

```bash
uv run python GEO-INFER-TEST/run_unified_tests.py --module GIT
```


## Documentation Notes

This README describes current repository state only. Keep examples and claims tied to importable code, tracked files, or validation commands.
