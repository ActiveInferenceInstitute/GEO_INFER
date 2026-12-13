# The river network and its H3 cells

The fish lives on 26 H3 resolution-8 cells traced from real USGS river geometry
and sorted into a typed tree that drains to one sea cell. This page follows the
geometry from the retained NHDPlus HR flow lines to the 26 states: what data is
used, how lines become cells, how cells are selected and typed, which moves the
tree allows, and the light cone and 13-step lower bound that follow from it.

The cells, their roles and the allowed moves are real geometry and a declared
selection rule. Habitat classes, odor levels and probabilities, which sit on top
of them, are declared assumptions ([04](04-generative-model.md)); nothing here is
fitted to fish telemetry.

## Data source and selection

The flow lines are the USGS NHDPlus HR `NetworkNHDFlowline` layer (service
layer 3), retained by GEO-INFER-PLACE in
`GEO-INFER-PLACE/src/geo_infer_place/hydrography/data/smith_expanded/`. The
extraction took the whole reaches in HUC8 `18010101` that intersect the box
`[-124.22, 41.88, -124.16, 41.96]` (west, south, east, north), on 2026-09-05 UTC.
They are 59 features, with the source URL and a SHA-256 digest in `manifest.json`.

- **Checked before use.** `load_flowlines` refuses to run unless the file's
  SHA-256 and feature count match the manifest.
- **Direction of flow.** Every feature has `flowdir == 1`, meaning it is digitized
  in the direction of flow; the loader rejects any other value instead of
  reversing the line.
- **Coastline.** Three features have `ftype` 566 (coastline). They are not traced;
  they only locate the sea cell.

The excerpt is an envelope, not a whole watershed. Nothing was invented or
clipped into outlets; the network ends where the retained reaches end.

## H3 at resolution 8

H3 tiles the globe with hexagons (and twelve pentagons) at 16 resolutions. A cell
is named by a 15-digit hexadecimal string; at resolution 8 it starts `88`, as in
`88281c3667fffff`. The config sets `network.resolution: 8`. The mean cell has an
area of 0.737 km^2 and an edge of 0.531 km (`h3.average_hexagon_area` and
`average_hexagon_edge_length`). On this river the centres of adjacent cells are
0.87 to 0.93 km apart (great-circle distance), so one step of the fish, at most
one cell, is under a kilometre.

Resolution decides the number of states: the river is 16 cells long. A finer
resolution gives more cells per stream and changes every array and fixture.

## From lines to cells to a graph

`FlowCellGraph.from_features` (`core/h3_flow_network.py`) does the following for
each non-coastline line:

1. Sample the polyline every `2e-4` degrees by linear interpolation in longitude
   and latitude (`trace_cells`) and map each sample to its cell with
   `h3.latlng_to_cell`.
2. Collapse repeats. If two successive cells are not H3 neighbours, fill the gap
   with `h3.grid_path_cells`, so every consecutive pair is adjacent.
3. Add each consecutive pair as a directed edge, from upstream to downstream.
4. Keep for each cell the largest `qama` (mean annual flow) among the lines that
   touch it, as discharge, and count the `gnis_name` values.

The result for this excerpt is 52 cells and 57 directed edges with a single sink,
the river mouth `88281c3667fffff`. All 52 cells drain to it within 19 hops. The
edge set is not guaranteed to be a tree; for instance, two adjacent cells (main
stem 10 and 11 below) have edges in both directions. The selection below uses
breadth-first hop distance from the mouth, so only edges that move one hop away
from the mouth are followed.

## Selecting 26 cells

`compile_flow_network` applies the `network` block of `cascadia_homing.yaml`:

- **Main stem.** From the mouth, step to the predecessor that is one hop farther
  and has the largest discharge, while its discharge is at least
  `main_stem_min_discharge` (1000.0 in the units of `qama`; the reference page
  gives cfs). Here that is 16 cells with discharge between 4196 and 4446. It
  stops because the top cell has no traced predecessor: the excerpt ends there,
  and the cell centre is at 41.880 N, the box's southern edge.
- **Sea.** One of the mouth's six neighbours whose centre lies west of the
  interpolated coastline (`seaward: west`), the one farthest past it. It is on no
  flow line and lies 0.93 km from the mouth.
- **Side channels.** At each main-stem cell from the mouth upstream, take the
  traced predecessor not yet used and one hop farther, preferring one named
  `Rowdy Creek`, then the largest discharge, and walk it upstream, again preferring
  the largest discharge (and the name `Rowdy Creek` on the natal stream). It becomes
  the natal stream if it carries the name `natal_stream` (walked for `natal_cells` =
  4 cells), a slough if its confluence is within `slough_hops` = 2 hops of the mouth
  (1 cell), otherwise a tributary (`side_channel_cells` = 3 cells).

Four side channels result: sloughs at main-stem cells 2 and 3, Tryon Creek at 8
and Rowdy Creek at 10. Home, the upper cell of Rowdy Creek, has no traced
predecessor, so a larger `natal_cells` would not extend the natal stream. The
27 traced cells that are not selected belong to the upper reaches of Tryon Creek,
Ritmer Creek, Delilah Creek and unnamed channels. The cell order is: sea, main
stem from the mouth upstream, then the side channels in order of confluence.

## The 26 cells

```text
         sloughs                  Tryon Creek
        17  18                  19--20--21
         |   |                   |
 0-- 1-- 2-- 3-- 4-- 5-- 6-- 7-- 8-- 9--10--11--12--13--14--15--16   main stem
sea mouth                                |
                                        22--23--24--25   home
                                         Rowdy Creek (natal)
```

Cell 0 is the sea and cell 1 the river mouth. Each vertical bar is a confluence:
the stream above or below the line joins the main stem at that cell.

| Index | H3 cell | Role | Hops to sea | Joins main stem at cell |
| --- | --- | --- | --- | --- |
| 0 | `88281c3663fffff` | sea | 0 | |
| 1 to 16 | `88281c3667fffff`, `88281c3665fffff`, `88281c366dfffff`, `88281cad97fffff`, `88281cad95fffff`, `88281cad91fffff`, `88281cad9dfffff`, `88281cad8bfffff`, `88281cad81fffff`, `88281cad85fffff`, `88281cade3fffff`, `88281cade1fffff`, `88281cade9fffff`, `88281cad17fffff`, `88281cad15fffff`, `88281cad03fffff` | main | 1 to 16 | |
| 17, 18 | `88281cadb3fffff`, `88281cadbbfffff` | slough | 3, 4 | 2, 3 |
| 19 to 21 | `88281cadd5fffff`, `88281cad89fffff`, `88281cad8dfffff` | tributary (Tryon Creek) | 9 to 11 | 8 |
| 22 to 25 | `88281cada9fffff`, `88281cadadfffff`, `88281c32d3fffff`, `88281cada5fffff` | natal (Rowdy Creek) | 11 to 14 | 10 |

The roles are one sea cell, 16 main, 2 slough, 3 tributary and 4 natal cells. The
committed copy of the order is `smith_river_homing.state_ids.json`.

Landmarks (`landmarks` in `domain.json`, labels in `LANDMARK_LABELS`):

| Landmark | Index | Label | Centre (N, W) |
| --- | --- | --- | --- |
| `sea` | 0 | Pacific Ocean | 41.947, 124.217 |
| `outlet` | 1 | Smith River mouth | 41.950, 124.207 |
| `decoy_confluence` | 8 | Tryon Creek joins | 41.910, 124.192 |
| `natal_confluence` | 10 | Rowdy Creek joins | 41.915, 124.171 |
| `home` | 25 | home: upper Rowdy Creek | 41.928, 124.147 |

Tryon Creek joins the main stem at cell 8, 2 hops nearer the sea than Rowdy
Creek (cell 10). It is the wrong stream for this fish: a `turn` at cell 8 takes
it into Tryon Creek, a `turn` at cell 10 into Rowdy Creek. Home is the farthest cell of the natal stream, at hop distance 14; the farthest
cell of the whole network is the top of the main stem, at 16.

## Relations, adjacency and direction of flow

The typed network (`H3FlowNetwork`) stores three relations per cell:

| Relation | Meaning | Pairs here |
| --- | --- | --- |
| `successor` | the one downstream neighbour (`None` only at the sea) | 25 |
| `upstream` | the continuation of the same stream (`None` at a selected headwater) | 21 |
| `side` | the first cell of a stream joining here (`None` unless a confluence) | 4 |

`successor` always points toward the sea, from the flow direction of the lines.
`upstream` and `side` are its inverses. Building the network checks that every
relation joins H3 neighbours, that there is exactly one terminal cell with role
`sea`, that every cell drains to it, and that every `upstream` or `side` cell
drains back into its parent. `compile_river_homing` repeats the neighbour check.

Movement is limited to these 25 tree edges plus staying put. The 26 cells have 38
H3-neighbour pairs, so 13 pairs are adjacent on the map but not connected:
the two sloughs (17 and 18) neighbour each other, and cells 23 and 25 of Rowdy
Creek are adjacent with 24 between them. `domain.json` stores the neighbour
table as `h3_adjacency` and the hop distances as `hop_distance`. It stores no
coordinates, because `h3.cell_to_latlng` differs in the last digits between
platforms and would change the network digest.

## How cells become states

State `i` is the `i`-th cell of `network.cells`. The same order indexes the
columns of A, both leading axes of B, the entries of D and every belief vector;
the GNN artifact records it in `space.state_ids` with `space.kind: "h3"`, and the
loader requires canonical cells at one resolution. The geometry reaches the model
in two ways: through the three relations, which become B ([04](04-generative-model.md)),
and through each cell's role and hop distance, from which habitat and odor are
declared.

## The prior light cone and the 13-step bound

The agent's prior D puts mass on the sea and the mouth, so a fish starts in one
of two cells. `H3FlowNetwork.reachable(sources, steps)` returns the cells reachable
in at most `steps` moves (stay, `successor`, `upstream` or `side`). Its size
grows with the step:

| Step | 0 | 4 | 8 | 12 | 13 | 14 | 15 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Cells in the cone | 2 | 8 | 13 | 22 | 24 | 25 | 26 |
| Cells with prior mass in the reference run | 2 | 5 | 9 | 7 | 8 | 9 | 10 |

Home is in the cone first at step 13. That is the lower bound: nine `upstream`
moves from the mouth to the Rowdy confluence (cells 1 to 10), one `turn` into
Rowdy Creek (cell 22) and three more `upstream` moves (to cell 25). `analyze`
computes it as `home_lower_bound_steps`, and no plan shorter than 13 steps puts
positive probability on home. The fish in the reference run starts in the sea, one
move before the mouth, so its own minimum is 14.

Two checks use the cone. `prior_light_cone_violations` lists steps where the
agent's prior has mass outside the cone (none in the reference run), and
`home_prior_mass_before_bound` is the largest prior mass on home before step 13
(0.0). The belief stays well inside the cone because cues with probability 0 in
a cell remove it. The reference page lists Lean theorems that prove the bound for
the exported tables; this page recomputes it from the network and does not check
the proofs.

### Two distances to home

The initial distribution gives the outlet some probability. The shortest
route from that distribution's support takes 13 moves. The simulated salmon
starts one edge farther away at sea, so a route from its actual start takes
at least 14 moves. Neither value predicts the arrival time. Changing movement
probabilities can even remove a route while leaving the drawn graph intact.

## Limits of the geometry

- The network is a tree with one path to each cell: no braids, side loops or
  off-channel habitat. A real river can offer several routes.
- Tributaries are short: three cells of Tryon Creek, four of Rowdy Creek and one
  of each slough. Ritmer Creek, Delilah Creek and the rest are not modelled.
- The sea is one cell next to the mouth. There is no estuary plume geometry, tide
  or open water.
- The step is at most one cell in six hours, about 0.15 km per hour at 0.9 km per
  cell, a property of the discretisation, not a speed estimate for salmon.
- Selection thresholds (`main_stem_min_discharge`, the walk lengths,
  `slough_hops`) are declared rules. Another threshold or box gives another
  network, and with it new fixtures and new reference constants.
- The excerpt ends where the retained reaches end: the main stem stops at the
  southern edge of the box, and Rowdy Creek has no traced cell above home.

## Where this lives

- `GEO-INFER-ACT/src/geo_infer_act/core/h3_flow_network.py`: `trace_cells`,
  `FlowCellGraph`, `compile_flow_network`, `H3FlowNetwork` (`reachable`,
  `hop_distance`, `h3_adjacency`).
- `GEO-INFER-ACT/examples/cascadia/cascadia_homing.yaml`: the `network` block.
- `GEO-INFER-ACT/examples/cascadia/data/`: `smith_river_homing.state_ids.json`,
  `smith_river_homing.domain.json`.
- `GEO-INFER-PLACE/src/geo_infer_place/hydrography/data/smith_expanded/`:
  `flowlines.geojson`, `manifest.json`, `ACQUISITION.md`.

## Related

- Previous: [02 Run Homeward and read its results](02-quickstart.md). Next:
  [04 The generative model](04-generative-model.md).
- [05 The closed simulation loop](05-simulation-loop.md): the fish on these cells.
- [07 GNN specification, export and provenance](07-gnn-and-provenance.md): the
  state-ID order in the artifact.
- [12 Glossary, FAQ and references](12-glossary-faq-references.md): why 26 cells,
  why H3.
- Reference: [Cascadia river homing](../../../GEO-INFER-ACT/docs/cascadia_river_homing.md).
