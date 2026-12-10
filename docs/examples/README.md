# GEO-INFER worked examples

These examples connect model inputs to an executable calculation and a way
to check its results.

- Homeward: an adult salmon infers its position and homes up the lower Smith
  River from noisy habitat and odor cues. [Homeward](homeward/README.md)
- Four fictional flood gauges illustrate the cost of sharing a warning across
  a zone and the value of paying for a precise location. [Warning decisions
  and replayable certificate](../guides/flood-warning-zones.md)

To add an example, follow
[Extending Homeward and writing your own example](homeward/11-extending-and-experiments.md).

## Verify documentation changes

From the repository root, run the canonical documentation gate.

```bash
uv run --frozen python scripts/gate.py docs
```
