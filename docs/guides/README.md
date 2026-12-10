# GEO-INFER workflow guides

- [Install GEO-INFER and select a workspace profile](../../GEO-INFER-INTRA/docs/getting_started/installation_guide.md)
- [Run a first SPACE → ACT analysis](../../GEO-INFER-INTRA/docs/getting_started/first_analysis.md)
- [Exchange models with GNN and find FEP_Formal evidence](gnn-interoperability.md)
- [Compare flood-warning costs across spatial reporting zones](flood-warning-zones.md)
- [Replay the warning certificate](flood-warning-zones.md#replay-the-zone-policy) or [price a gauge-cell lookup](flood-warning-zones.md#is-it-worth-paying-for-the-gauge-cell-label).
- [Locate the research artifact and manuscript render workflows](research-workflow.md)

## Verify documentation changes

From the repository root, run the canonical documentation gate.

```bash
uv run --frozen python scripts/gate.py docs
```
