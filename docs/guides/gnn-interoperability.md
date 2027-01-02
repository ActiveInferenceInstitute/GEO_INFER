# Exchange models with GNN

GNN exports a model to JSON. GEO-INFER-ACT validates and consumes the artifact
in its own environment. SPACE supplies ordered H3 cell identities and TIME
checks observation timing. Start with the contract for your model class.

| Model or purpose | Maintained guide |
| --- | --- |
| Discrete categorical models or linear Gaussian models | [GNN and GEO-INFER interchange](../../GEO-INFER-ACT/docs/gnn_interchange.md) |
| Discrete models with separate factors and modalities | [Factored interchange](../../GEO-INFER-ACT/docs/gnn_factored_interchange.md) |
| H3 closed-loop worked example | [Cascadia river homing](../../GEO-INFER-ACT/docs/cascadia_river_homing.md) |
| Cascadia variable identifiers and FEP source locations | [Check the model against its companions](../../GEO-INFER-INTRA/docs/integration/companion_releases.md#check-model-annotations-and-formal-references) |
| Formal notation corresponding to ACT constructs | [FEP_Formal notation bridge and its evidence boundary](../../GEO-INFER-ACT/docs/fep_lean_notation_bridge.md) |

## Reproduce the paired interchange

Prepare the GEO workspace and a separate GNN checkout at the revision in the
pair pin. Use the paired gate to verify the pin and retain the exported model,
numeric comparison and associated receipts. CI uses Python 3.11 and 3.12 for
GEO with a separate Python 3.12 exporter environment.
[Pair pin](../../.github/gnn-pair.json) · [Paired gate and prerequisites](../../GEO-INFER-TEST/docs/gate.md#gnn-companion-conformance)

Reviewed pin changes follow the pair-pin procedure. Published companion
identities for a GEO release live in the release-facing companion contract.
The ACT notation map describes formal counterparts. Its evidence boundary
explains which claims belong to native execution, to a formal proof, and to
a correspondence between constructs.
[Pair-pin procedure](../../GEO-INFER-TEST/docs/gnn_space_time_2026_09.md#gnn-pair-pin-bump-procedure) · [Companion releases](../../GEO-INFER-INTRA/docs/integration/companion_releases.md)
