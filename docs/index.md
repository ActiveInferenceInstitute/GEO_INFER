# GEO-INFER documentation index

## Start a task

| Goal | Start here |
| --- | --- |
| Install a single package and index a coordinate | [H3 quick start](../README.md#quick-start) |
| Run a spatial Active Inference analysis | [First SPACE → ACT analysis](../GEO-INFER-INTRA/docs/getting_started/first_analysis.md) |
| Find a public interface or exchange a model | [Workflow guides](guides/README.md) |
| Validate a change or prepare a release | [Development and release](development/README.md) |
| Reproduce the paper or verify artifacts | [Research workflow](guides/research-workflow.md) |

## Worked examples

- [Three USGS gauges](../GEO-INFER-INTRA/docs/examples/gauge_replay.md) compares
  one-query-per-day sensing policies on a held-out year of measured flow.
  [Simulate a gauge outage](../GEO-INFER-INTRA/docs/examples/gauge_replay.md#simulate-a-gauge-outage)
  to see how missing readings affect later forecasts.
- [Crescent City tide gauge](../GEO-INFER-PLACE/docs/api_reference.md#map-archived-noaa-coverage)
  maps preliminary NOAA observations and separates reported timestamps
  from the time basis needed for trend analysis.
- [Homeward](examples/homeward/README.md) uses observed river geometry and
  simulated movement and cues to explain salmon homing.
- [Flood-warning decisions](guides/flood-warning-zones.md) uses fictional cases
  to compare shared zone policies and price a gauge-cell lookup.
- [All examples](examples/README.md)

## Central documentation hub

The INTRA module maintains the framework guide, architecture, integration
contracts, tutorials and release history. [INTRA documentation](../GEO-INFER-INTRA/docs/index.md)

## Modules by theme

Use the [themed package reference](reference/modules.md), or look up source and
test counts in the [alphabetical root module table](../README.md#module-index).

- [Spatial and place-based analysis](reference/modules.md#spatial--place-based-analysis)
- [Bayesian and Active Inference](reference/modules.md#bayesian--active-inference)
- [Agents and AI orchestration](reference/modules.md#agents--ai-orchestration)
- [Governance, risk and domain modeling](reference/modules.md#governance-risk--domain-modeling)
- [Data, API and applications](reference/modules.md#data-api--applications)
- [Infrastructure and validation](reference/modules.md#infrastructure--validation)
