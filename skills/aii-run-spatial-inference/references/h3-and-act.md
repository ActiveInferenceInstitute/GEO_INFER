# H3 cell and ACT walkthrough

## Complete the official first analysis

1. From the pinned GEO-INFER checkout, prepare the upstream workspace with `uv sync --all-packages`. Use `uv run --all-packages` for the walkthrough snippets as specified by the guide, and record the actual locked interpreter and dependency versions used.
2. Pass the documented WGS84 point `(37.7749, -122.4194)` to `geo_infer_space.latlng_to_cell` at resolution `9`, with latitude first. Round-trip the cell to its center with `cell_to_latlng`. Record the center and CRS with the cell because the center is a discretized spatial representation.
3. In `geo_infer_act`, run the documented 3-state, 3-observation `GenerativeModel`, deterministic `ActiveInferenceModel` seeded with `42`, and observation `[1.0, 0.0, 0.0]` with proposed actions `survey` and `wait`. Use `return_result=True` for the typed step result.
4. Compute the guide's separate categorical free-energy decomposition fixture through `FreeEnergyCalculator`. Check the value is finite and equals `complexity - accuracy` within the chosen numeric tolerance. Keep the decomposition fixture separate from the step result's own free-energy value.
5. Attach the result's beliefs, selected action label, and free energy to the H3 cell. Run the named contract checks once the workspace supplies both ACT and SPACE.

```sh
uv run python GEO-INFER-TEST/validate_active_inference_contract.py
uv run python GEO-INFER-TEST/validate_h3_active_inference_contract.py
uv run python -m pytest GEO-INFER-ACT/tests/unit/test_h3_active_inference.py -q
```

For the narrower ACT/SPACE fixture, this catalogue also records a run using a locked package selection with CPython 3.12.15 and uv 0.13.7. The fixture setup was:

```sh
uvx --from uv==0.13.7 uv sync --locked --no-dev --package geo-infer-act --package geo-infer-space
```

The evidence record `geo-public-quickstart` records this profile's observed H3 cell `89283082803ffff`, categorical free energy about `0.918079690`, and zero residual for the decomposition check. These observed values apply to the recorded fixture, and the full upstream test commands have their own scope.

## Check cell identity before comparing free energy

Freeze the coordinate convention, H3 resolution, time index, and no-data policy. Compare the native H3 cell identifier before reading the active-inference trace. Check an intentionally different resolution against its declared expected cell. An unexpected parent or child cell means the downstream free-energy rows refer to different inputs, even if their values are finite.

## Identify a resolution change before joining results

Record the example point and its resolution-9 index, then obtain its parent at resolution 8 with the installed H3 API. Because the parent covers multiple children, its label alone cannot identify which finer cell was used for a given observation. For a joined result, retain the original cell and resolution for each row and state the aggregation rule, if any. Keep the separately simulated action detached from measurements it was never evaluated against.
