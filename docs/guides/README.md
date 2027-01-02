# GEO-INFER workflow guides

## Inspect a spatial operation before using it

For a single coordinate, start with the [H3 example](../../README.md#quick-start).
For API discovery in a focused workspace, run these commands from the
repository root. If API and SPACE are already installed together, start at
`geo-infer modules`.

```bash
uv sync --locked --no-dev --package geo-infer-api --package geo-infer-space
uv run --frozen --no-sync geo-infer modules
uv run --frozen --no-sync geo-infer catalog SPACE --query latlng --limit 5
uv run --frozen --no-sync geo-infer describe geo_infer_space:latlng_to_cell
```

Check the installed status of SPACE first. A catalog search finds definitions
in source files. The final command imports the public function and should
return `ok` with a callable signature accepting `lat`, `lng`, `resolution`
and optional `backend`. If the import fails, check the environment and
[interface requirements](../../GEO-INFER-INTRA/docs/integration/agent_interfaces.md)
before using a result in a model.

## Choose the next analysis

- [Install GEO-INFER and select a workspace profile](../../GEO-INFER-INTRA/docs/getting_started/installation_guide.md)
- [Run a first SPACE → ACT analysis](../../GEO-INFER-INTRA/docs/getting_started/first_analysis.md)
- [Replay measured USGS flows offline](../../GEO-INFER-INTRA/docs/examples/gauge_replay.md#reproduce-the-study-offline)
- [Exchange models with GNN and find FEP_Formal evidence](gnn-interoperability.md)
- [Compare flood-warning costs across spatial reporting zones](flood-warning-zones.md)
- [Replay the warning certificate](flood-warning-zones.md#replay-the-zone-policy) or [price a gauge-cell lookup](flood-warning-zones.md#is-it-worth-paying-for-the-gauge-cell-label).
- [Locate the research artifact and manuscript render workflows](research-workflow.md)

## Verify documentation changes

From the repository root, run the canonical documentation gate.

```bash
uv run --frozen python scripts/gate.py docs
```
