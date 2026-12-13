# GEO-INFER documentation

- Install the workspace, run a geospatial analysis, or exchange a model
  with GNN. [Guides](guides/README.md)
- Find a module's package, implementation guide and supported interfaces.
  [Reference](reference/README.md)
- Follow a runnable example from its scenario through its model to its
  verification. [Examples](examples/README.md)
- Validate documentation and source, contribute, or prepare a release.
  [Development](development/README.md)
- Reproduce the framework manuscript and inspect research provenance.
  [Manuscript](manuscript/README.md)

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
