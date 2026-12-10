# GEO-INFER-TEST API Reference

This page documents the stable programmatic surfaces used by repository tests
and local tooling. The command-line scripts remain the canonical release gate.

## Test runner

```python
from geo_infer_test import GeoInferTestRunner, TestConfiguration

config = TestConfiguration(
    modules_to_test=["SPACE"],
    test_types=["unit", "integration"],
    parallel_execution=False,
    timeout_seconds=300,
)
runner = GeoInferTestRunner(config)
discovered = runner.discover_tests()
report = runner.run_all_tests()
```

### TestConfiguration

Defined in `geo_infer_test.core.test_runner`.

| Field | Type | Meaning |
| --- | --- | --- |
| `modules_to_test` | `list[str]` | Uppercase module suffixes such as `ACT` or `SPACE`. |
| `test_types` | `list[str]` | Directory categories such as `unit`, `integration`, `performance`, or `load`. |
| `parallel_execution` | `bool` | Run discovered files through the programmatic runner concurrently. |
| `max_workers` | `int` | Executor worker limit when parallel execution is enabled. |
| `timeout_seconds` | `int` | Per-test execution timeout for the programmatic runner. |
| `fail_fast` | `bool` | Stop sequential execution after a FAIL or ERROR result. |
| `coverage_enabled` | `bool` | Retained configuration flag for coverage-aware integrations. |
| `performance_benchmarks` | `bool` | Retained configuration flag for benchmark-aware integrations. |
| `log_integration_enabled` | `bool` | Enable GEO-INFER-LOG integration for runner messages. |

### TestOutcome

The package exports `geo_infer_test.models.types.TestOutcome`, re-exported as
`geo_infer_test.TestOutcome`, for validator and fixture results:

```python
from geo_infer_test import TestOutcome

result = TestOutcome(
    test_name="probabilities_are_normalized",
    passed=True,
    duration_seconds=0.12,
    message="ok",
    category="unit",
)
```

`details` is a free-form dict, `timestamp` is stamped automatically, and
`category` defaults to `"general"`. The internal runner also uses a richer
execution result in `geo_infer_test.core.test_runner`; consult that source
before depending on internal fields.

## Discovery

```python
from geo_infer_test.core.test_discoverer import TestDiscoverer

discoverer = TestDiscoverer()
tests = discoverer.discover_all_tests(["ACT", "SPACE"])
print(tests)
```

TestDiscoverer.SUPPORTED_TEST_TYPES currently includes `unit`,
`integration`, `performance`, `load`, and `stress`. The unified CLI uses
the narrower release categories described in [the command matrix](index.md).

## Shared assertions

```python
from geo_infer_test import (
    assert_finite,
    assert_model_contract,
    assert_probability,
    assert_seed_replay,
    assert_visualization_manifest,
)
```

Use these against real outputs. They are contract assertions, not substitutes
for behavior tests.

## CLI entry points

`GEO-INFER-TEST/pyproject.toml` declares one console script,
`geo-infer-profile` (the profiling CLI); there are no `geo-test`,
`geo-test-runner`, or `geo-test-report` console commands. The test and
validation command surface is the module's own scripts, run through the shared
workspace interpreter:

```bash
uv run python GEO-INFER-TEST/run_unified_tests.py --list-modules
uv run python GEO-INFER-TEST/run_unified_tests.py --module ACT
uv run python GEO-INFER-TEST/run_unified_tests.py --category unit
```

The contract validators follow the same pattern (`validate_repo_contracts.py`,
`validate_test_contracts.py`, `validate_model_contracts.py`,
`run_model_audit.py`); see [the command matrix](index.md) for the full list.