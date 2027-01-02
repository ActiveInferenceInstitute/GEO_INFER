# GEO-INFER documentation

| Goal | Start here |
| --- | --- |
| Install one package and index a coordinate | [H3 quick start](../README.md#quick-start) |
| Build a spatial Active Inference model | [First SPACE → ACT analysis](../GEO-INFER-INTRA/docs/getting_started/first_analysis.md) |
| Replay measured river flows with one query per day | [Three USGS gauges](../GEO-INFER-INTRA/docs/examples/gauge_replay.md) |
| Map preliminary NOAA tide records and inspect time coverage | [Crescent City tide gauge](../GEO-INFER-PLACE/docs/api_reference.md#map-archived-noaa-coverage) |
| Inspect an interface or exchange a GNN model | [Workflow guides](guides/README.md) |
| Find a package and its supported interfaces | [Reference](reference/README.md) |
| Choose a worked example | [Examples](examples/README.md) |
| Validate a change or prepare a release | [Development](development/README.md) |
| Reproduce the framework manuscript | [Manuscript](manuscript/README.md) |

The INTRA module maintains the framework concepts, tutorials and integration
contracts. Each module owns its own implementation and operational README.
[INTRA documentation](../GEO-INFER-INTRA/docs/index.md)

[Thematic index](index.md) · [Flat index](documentation-index.md)

## Which spatial assumptions travel between modules?

Choose an analysis in the [methods](manuscript/03_methods.md) and identify its
producing and consuming modules in the
[module catalogue](manuscript/S02_module_catalog.md). Check the coordinate reference
system, spatial resolution and observation period at the handoff. Matching array shapes
can conceal different geographical support.

## Verify documentation changes

From the repository root, run the canonical documentation gate.

```bash
uv run --frozen python scripts/gate.py docs
```
