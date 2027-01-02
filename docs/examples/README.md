# GEO-INFER worked examples

These examples connect model inputs to an executable calculation and a way
to check its results.

| Example | Inputs and task | Reproduce |
| --- | --- | --- |
| [Three USGS gauges](../../GEO-INFER-INTRA/docs/examples/gauge_replay.md) | Use historical discharge readings to compare daily sensing policies in a held-out water year | [Offline replay and scores](../../GEO-INFER-INTRA/docs/examples/gauge_replay.md#reproduce-the-study-offline) · [Simulate a gauge outage](../../GEO-INFER-INTRA/docs/examples/gauge_replay.md#simulate-a-gauge-outage) |
| [Crescent City tide gauge](../../GEO-INFER-PLACE/docs/api_reference.md#map-archived-noaa-coverage) | Locate a NOAA station and inspect the preliminary record count and time basis | [Temporal replay](../../GEO-INFER-PLACE/docs/api_reference.md#replay-the-archived-crescent-city-tide-levels) |
| [Homeward](homeward/README.md) | USGS river geometry with simulated salmon movement and cues | [Reference replay and tests](homeward/09-verification-and-tests.md) |
| [Flood-warning decisions](../guides/flood-warning-zones.md) | Use fictional gauge cases to compare zone policies and price a precise cell lookup | [Replay the warning certificate](../guides/flood-warning-zones.md#replay-the-zone-policy) |

To add an example, follow
[Extending Homeward and writing your own example](homeward/11-extending-and-experiments.md).

## Verify documentation changes

From the repository root, run the canonical documentation gate.

```bash
uv run --frozen python scripts/gate.py docs
```
