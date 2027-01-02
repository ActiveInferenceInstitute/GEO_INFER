# GEO-INFER development and release

## Choose a check

Use a synchronized [workspace profile](../../README.md#choose-an-installation-profile)
and run from the repository root. For a documentation change, the local
docs gate checks generated guide freshness, links and documentation contracts.

```bash
uv run --frozen --no-sync python scripts/gate.py docs
```

For Python changes, start with the owning module's focused tests. Use the
[gate guide](../../GEO-INFER-TEST/docs/gate.md) to select wider checks and
review native dependencies before running scientific workloads. For a manuscript
change, follow the [research workflow](../guides/research-workflow.md).

## Change a generated guide

Both repository landing pages, module signposts and this guide are generated.
Edit the [generator](../../GEO-INFER-TEST/rewrite_readme_agents.py) or the
owning module's source metadata. From the repository root, run

```bash
uv run --frozen --no-sync python GEO-INFER-TEST/rewrite_readme_agents.py
git diff --stat
uv run --frozen --no-sync python GEO-INFER-TEST/rewrite_readme_agents.py --check
```

Inspect the full diff before staging. The check detects missing directory
guides and drift. Run the documentation gate above to test the wider set of
links and examples, then follow the [source and manuscript workflow](../../AGENTS.md#modular-hygiene-contract).

## Contributor references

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
