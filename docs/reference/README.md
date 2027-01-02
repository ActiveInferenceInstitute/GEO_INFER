# GEO-INFER reference

- [Browse modules by theme, package and operational guide](modules.md)
- [Look up package names and source and test counts](../../README.md#module-index)
- [Read the framework architecture](../../GEO-INFER-INTRA/docs/overview.md)
- [Find the public APIs](../../GEO-INFER-INTRA/docs/api/index.md)
- [Check installed interfaces from the CLI](../guides/README.md#inspect-a-spatial-operation-before-using-it)
- [Look up Active Inference conventions](../../GEO-INFER-INTRA/docs/active_inference_guide.md)
- [Look up Bayesian inference conventions](../../GEO-INFER-INTRA/docs/bayesian_inference_guide.md)
- [Look up H3 cell identifiers and spatial formats](../../GEO-INFER-INTRA/docs/geospatial/data_formats/h3/index.md)

## Verify documentation changes

From the repository root, run the canonical documentation gate.

```bash
uv run --frozen python scripts/gate.py docs
```
