"""Credentialed CORS must never pair with a wildcard origin list."""

import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]

FILES = (
    "GEO-INFER-COMMS/src/geo_infer_comms/api/rest_api.py",
    "GEO-INFER-DATA/src/geo_infer_data/api/rest_api.py",
    "GEO-INFER-ECON/src/geo_infer_econ/api/economic_api.py",
    "GEO-INFER-HEALTH/src/geo_infer_health/cli.py",
    "GEO-INFER-SPACE/src/geo_infer_space/api/rest_api.py",
)


def test_wildcard_origins_never_enable_credentials():
    for relative in FILES:
        tree = ast.parse((ROOT / relative).read_text(encoding="utf-8"))
        calls = [
            node
            for node in ast.walk(tree)
            if isinstance(node, ast.Call)
            and any(
                isinstance(argument, ast.Name) and argument.id == "CORSMiddleware"
                for argument in node.args
            )
        ]
        assert calls, f"{relative}: no CORSMiddleware call found"
        for call in calls:
            options = {keyword.arg: keyword.value for keyword in call.keywords}
            origins = options.get("allow_origins")
            credentials = options.get("allow_credentials")
            wildcard = isinstance(origins, ast.List) and any(
                isinstance(element, ast.Constant) and element.value == "*"
                for element in origins.elts
            )
            if wildcard:
                assert not (
                    isinstance(credentials, ast.Constant) and credentials.value is True
                ), f"{relative}: wildcard origins enable credentials"
