# GEO-INFER development and release

- [Set up the workspace and choose the module that owns a change](../../GEO-INFER-INTRA/docs/developer_guide/index.md)
- [Read the contribution requirements](../../CONTRIBUTING.md)
- [Use the test and release harness](../../GEO-INFER-TEST/docs/index.md)
- [Choose gate arms and find their measured wall times](../../GEO-INFER-TEST/docs/gate.md)
- [Read the GNN and FEP_Formal release identities](../../GEO-INFER-INTRA/docs/integration/companion_releases.md)
- [Find the maintained documentation policy](../../AGENTS.md#documentation-contract)
- [Report a security issue](../../SECURITY.md)
- [Review release changes](../../CHANGELOG.md)

## Verify documentation changes

From the repository root, run the canonical documentation gate.

```bash
uv run --frozen python scripts/gate.py docs
```
