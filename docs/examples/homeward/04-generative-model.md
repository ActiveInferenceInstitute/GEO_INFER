# The generative model: states, cues, actions and matrices

Homeward is a one-factor categorical partially observable Markov decision
process (POMDP). The hidden state is the H3 cell the fish occupies (26 values),
the observation is a pair of noisy cues (12 values) and there are four actions.
This page defines the five arrays A, B, C, D and E, says how each is built from
the typed network and the declared parameters, and ends with an example that
rebuilds all five by hand and checks them against the committed fixtures.

Every habitat class, odor level and probability here is a declared assumption;
nothing is fitted to fish telemetry. The geometry that fixes the states and the
allowed moves is real (see [03](03-river-network-and-h3.md)).

## The five arrays at a glance

| Array | Shape | Meaning | Denominator |
| --- | --- | --- | --- |
| A | 12 x 26 | `A[o, s]`: probability of cue `o` in cell `s` | 64 |
| B | 26 x 26 x 4 | `B[s2, s, a]`: probability of moving from cell `s` to `s2` under action `a` | 4 |
| C | 12 | log preference (nats) for each cue, not normalised | floats |
| D | 26 | the agent's prior over the starting cell | 4 |
| E | 4 | habit prior over the four one-step policies | 8 |

Each column of A, and each `B[:, s, a]`, is a distribution, so both sum to
exactly 1 along axis 0. The denominator is the least common denominator of the
table's entries, always a power of two: every probability is an exact dyadic
fraction, so the YAML strings, the GNN source, the JSON artifact and the Lean
slice carry identical numbers (`_fraction` in `models/river_homing.py` rejects
floats and non-dyadic fractions). The agent uses A and B as its beliefs about
the world, and by default the simulated world draws cues and moves from the same
two arrays, so the process is matched to the agent (see
[05](05-simulation-loop.md)).

## States, cues and actions

**States.** The 26 cells in state order: 0 the sea cell, 1 to 16 the main stem
from the mouth upstream, 17 and 18 estuary sloughs, 19 to 21 lower Tryon Creek,
22 to 25 lower Rowdy Creek. Index 25 is home. The model carries no coordinates:
geometry enters through which cell may follow which, and through each cell's role.

**Cues.** `index = 3 * habitat + odor`. The table gives the index of each pair:

| Habitat | odor none | odor faint | odor strong |
| --- | --- | --- | --- |
| marine | 0 | 1 | 2 |
| estuary | 3 | 4 | 5 |
| river | 6 | 7 | 8 |
| creek | 9 | 10 | 11 |

**Actions.** `hold`, `downstream`, `upstream` (continue the current stream) and
`turn` (enter the stream that joins at this cell), one every six hours.

## Habitat and odor: the declared rules

`compile_river_homing` gives each cell a true habitat class and odor level from
its role and its hop distance to the sea (the sea is 0, the mouth 1):

- **Habitat.** Sea: marine. Sloughs, and main-stem cells with
  `hop - 1 <= estuary_hops` (2): estuary. Other main-stem cells: river.
  Tributary and natal cells: creek.
- **Odor.** The plume is the Rowdy confluence and every cell downstream of it to
  the sea. The confluence and the cell below it (`strong_plume_hops` = 1) are
  strong, the rest of the plume faint, and natal cells strong. Every other cell,
  including Tryon Creek and the sloughs, is none.

| Class | Cells (state indices) | Count |
| --- | --- | --- |
| marine | 0 | 1 |
| estuary | 1 to 3, 17, 18 | 5 |
| river | 4 to 16 | 13 |
| creek | 19 to 25 | 7 |
| odor strong | 9, 10, 22 to 25 | 6 |
| odor faint | 0 to 8 | 9 |
| odor none | 11 to 21 | 11 |

Cells with the same (habitat, odor) pair have identical columns of A, so the 26
cells are eight kinds: sea (marine, faint); cells 1 to 3 (estuary, faint);
sloughs (estuary, none); cells 4 to 8 (river, faint); cells 9 and 10 (river,
strong); cells 11 to 16 (river, none); Tryon Creek (creek, none); Rowdy Creek
(creek, strong). One cue cannot separate two cells of a kind; position is
inferred from the sequence of cues and from B.

## A: the cue likelihood

The two cues are drawn independently given the cell:
`A[3h + d, s] = H[habitat(s), h] * O[odor(s), d]`. Rows are the true class,
columns the observed one (`parameters` in `cascadia_homing.yaml`):

| True habitat | marine | estuary | river | creek |
| --- | --- | --- | --- | --- |
| marine | 3/4 | 1/4 | 0 | 0 |
| estuary | 1/8 | 3/4 | 1/8 | 0 |
| river | 0 | 1/8 | 3/4 | 1/8 |
| creek | 0 | 0 | 1/4 | 3/4 |

| True odor | none | faint | strong |
| --- | --- | --- | --- |
| none | 7/8 | 1/8 | 0 |
| faint | 1/8 | 3/4 | 1/8 |
| strong | 0 | 1/8 | 7/8 |

The habitat cue is right with probability 3/4 and otherwise names a neighbouring
class; the odor cue is right with probability 7/8 (none, strong) or 3/4 (faint).
Two columns: Rowdy Creek (creek, strong) gives creek and strong 21/32, river and
strong 7/32, creek and faint 3/32, river and faint 1/32. Cells 9 and 10 (river,
strong) give river and strong 21/32, estuary and strong 7/64, creek and strong
7/64, river and faint 3/32, estuary and faint 1/64, creek and faint 1/64.

A column has 4, 6 or 9 nonzero entries (7, 11 and 8 cells), 166 of 312 entries
in all. The zeros matter: a cue with probability 0 in a cell removes that cell
from the belief, so the belief support can shrink (see [05](05-simulation-loop.md)).

## B: the transition tensor

`B[s2, s, a]` is built from the three relations of the typed network: each cell
has a `successor` (downstream), an `upstream` (continuation of the same stream)
and, at four confluences, a `side` (first cell of the joining stream). Each
action moves the fish to one target with a declared probability and otherwise
leaves it where it is:

| Action | Target | Move probability | Parameter |
| --- | --- | --- | --- |
| `hold` | `successor` | 1/4 (drift) | `hold_drift` |
| `downstream` | `successor` | 3/4 | `downstream_move` |
| `upstream` | `upstream` | 1/2 | `upstream_move` |
| `turn` | `side` | 1/2 | `turn_move` |

If the target does not exist the fish stays with probability 1:

- The sea cell has no successor, so `hold` and `downstream` leave it in place.
  `upstream` from the sea moves to the mouth with probability 1/2.
- Five cells have no `upstream` target: the top of the main stem (16), both
  sloughs (17, 18), the top of Tryon Creek (21) and home (25). The other 21 can
  move upstream.
- `turn` changes the cell only at four cells with a side channel: main-stem
  cells 2 and 3 (sloughs), 8 (Tryon Creek, the decoy confluence) and 10 (Rowdy
  Creek, the natal confluence). Elsewhere it is the identity.
- The fish never leaves the 26 cells. B has 179 nonzero entries of 2704.

| From | `hold` | `downstream` | `upstream` | `turn` |
| --- | --- | --- | --- | --- |
| 10 | 10: 3/4, 9: 1/4 | 10: 1/4, 9: 3/4 | 10: 1/2, 11: 1/2 | 10: 1/2, 22: 1/2 |
| 9 | 9: 3/4, 8: 1/4 | 9: 1/4, 8: 3/4 | 9: 1/2, 10: 1/2 | 9: 1 |

B does not change with time. One step moves the fish at most one cell, about
0.9 km between cell centres, in six hours.

## C, D and E

**C** is a log preference over cues in nats: `odor_preference` (-2, 1, 2) for
(none, faint, strong), except creek with strong odor, which takes
`home_preference` 4. So `C = (-2, 1, 2, -2, 1, 2, -2, 1, 2, -2, 1, 4)`. The fish
prefers a cue, not a place; habitat matters only at creek with strong odor, the
most likely cue in a natal cell. The expected-free-energy code treats softmax(C)
as the preferred distribution over cues, and `log sum exp C` is 4.479
(`log_partition` in `diagnostics.json`).

**D** puts 3/4 on the sea cell and 1/4 on the mouth (`initial_sea`). It is the
agent's prior belief. The simulated fish starts in the sea cell
(`simulation.initial_state: sea`), not in a draw from D.

**E** is the habit prior over (hold, downstream, upstream, turn): `(1/8, 1/8,
1/2, 1/4)`, biased toward upstream migration. How C and E enter the inference is
in [06](06-active-inference-in-homeward.md).

## Changing assumptions in Experiment

[Experiment](11-extending-and-experiments.md) keeps this geometry and the
initial state fixed. Habitat and odor likelihood rows affect A. The four
movement probabilities affect B. Odor and home preferences affect C, and the
four habit weights affect E. Keep the two model roles separate. The simulated
world samples from its A and B, while the agent scores policies with its own
arrays. Changing only the process's preferences cannot directly move the fish.

## Check it yourself

The example runs in about a second from any directory, in the repository's
environment (it finds the data through the installed `geo_infer_act` package).
It loads the committed artifact and domain sidecar and asserts shapes, exact
normalisation, the declared C, D and E, cell counts, denominators and the
boundaries of B. The second block rebuilds A, B, C, D and E from the config and
the typed network with `fractions.Fraction` and compares them with the artifact
entry by entry. Every probability is dyadic, so `float(Fraction)` equals the
stored number exactly and the comparison is `==`. A changed rule or parameter
makes an assertion fail.

```python
import importlib.util
import json
from collections import Counter
from fractions import Fraction
from math import lcm
from pathlib import Path

import numpy as np
import yaml

package = importlib.util.find_spec("geo_infer_act")
example = Path(package.origin).resolve().parents[2] / "examples" / "cascadia"
data = example / "data"
artifact = json.loads((data / "smith_river_homing.geo-infer.json").read_text())
domain = json.loads((data / "smith_river_homing.domain.json").read_text())
config = yaml.safe_load((example / "cascadia_homing.yaml").read_text())

# Shapes and exact normalisation of the committed artifact.
matrices = {k: np.array(v, dtype=float) for k, v in artifact["matrices"].items()}
A, B, C, D, E = (matrices[name] for name in "ABCDE")
assert artifact["dimensions"] == {"states": 26, "observations": 12, "actions": 4}
assert (A.shape, B.shape) == ((12, 26), (26, 26, 4))
assert (C.shape, D.shape, E.shape) == ((12,), (26,), (4,))
assert (A.sum(axis=0) == 1).all() and (B.sum(axis=0) == 1).all()  # exact: dyadic entries
assert D.sum() == 1 and E.sum() == 1 and (A >= 0).all() and (B >= 0).all()

# Declared preferences, initial belief and habit prior.
assert C.tolist() == [-2.0, 1.0, 2.0, -2.0, 1.0, 2.0, -2.0, 1.0, 2.0, -2.0, 1.0, 4.0]
assert E.tolist() == [0.125, 0.125, 0.5, 0.25]  # hold, downstream, upstream, turn
sea, mouth = domain["landmarks"]["sea"]["index"], domain["landmarks"]["outlet"]["index"]
assert (sea, mouth) == (0, 1) and D[sea] == 0.75 and D[mouth] == 0.25

# Sizes: cells per role, habitat class and odor level; denominators of each table.
roles = [cell["role"] for cell in domain["network"]["cells"]]
assert dict(Counter(roles)) == {"sea": 1, "main": 16, "slough": 2, "tributary": 3, "natal": 4}
assert dict(Counter(domain["habitat"])) == {"marine": 1, "estuary": 5, "river": 13, "creek": 7}
assert dict(Counter(domain["odor"])) == {"none": 11, "faint": 9, "strong": 6}
assert [c["cell"] for c in domain["network"]["cells"]] == artifact["space"]["state_ids"]
denominators = {
    name: lcm(*(Fraction(float(x)).denominator for x in np.ravel(matrices[name])))
    for name in "ABDE"
}
assert denominators == domain["denominators"] == {"A": 64, "B": 4, "D": 4, "E": 8}

# Cells with the same (habitat, odor) pair share one column of A: eight kinds in all.
assert len({tuple(A[:, state]) for state in range(26)}) == 8
assert len({tuple(A[:, state]) for state in (22, 23, 24, 25)}) == 1  # Rowdy Creek
assert sorted(Counter(np.count_nonzero(A, axis=0)).items()) == [(4, 7), (6, 11), (9, 8)]

# Boundaries of B: four cells have a side channel; headwaters cannot go upstream.
assert [s for s in range(26) if B[s, s, 3] < 1] == [2, 3, 8, 10]
assert [s for s in range(26) if B[s, s, 2] == 1] == [16, 17, 18, 21, 25]
assert B[0, 0, 0] == 1 and B[0, 0, 1] == 1  # the sea cell has no downstream neighbour
assert B[10, 10, 3] == 0.5 and B[22, 10, 3] == 0.5  # turn at the Rowdy confluence
print("fixtures: shapes, normalisation, declared values and sizes agree")
```

```python
# Rebuild A, B, C, D and E by hand from the config, the typed network and the rules.
params = config["parameters"]
HABITATS, ODORS = ("marine", "estuary", "river", "creek"), ("none", "faint", "strong")
cells = domain["network"]["cells"]
index = {cell["cell"]: i for i, cell in enumerate(cells)}
by_cell = {cell["cell"]: cell for cell in cells}
hops, n = domain["hop_distance"], len(cells)

habitat = []
for cell in cells:
    role, hop = cell["role"], hops[cell["cell"]]
    if role == "sea":
        habitat.append("marine")
    elif role == "slough" or (role == "main" and hop - 1 <= params["estuary_hops"]):
        habitat.append("estuary")
    else:
        habitat.append("river" if role == "main" else "creek")

odor = ["none"] * n
plume, current = [], domain["landmarks"]["natal_confluence"]["cell"]
while current is not None:  # the Rowdy confluence and every cell down to the sea
    plume.append(current)
    current = by_cell[current]["successor"]
for position, cell in enumerate(plume):
    odor[index[cell]] = "strong" if position <= params["strong_plume_hops"] else "faint"
for cell in cells:
    if cell["role"] == "natal":
        odor[index[cell["cell"]]] = "strong"
assert habitat == domain["habitat"] and odor == domain["odor"]

# A[3 * habitat + odor, state] = P(habitat cue | class) * P(odor cue | level).
H = [[Fraction(x) for x in row] for row in params["habitat_likelihood"]]
O = [[Fraction(x) for x in row] for row in params["odor_likelihood"]]
A_hand = [
    [H[HABITATS.index(habitat[s])][h] * O[ODORS.index(odor[s])][d] for s in range(n)]
    for h in range(4)
    for d in range(3)
]

# B[next, previous, action]: with probability p the action moves to its target, else stay.
keys = ("hold_drift", "downstream_move", "upstream_move", "turn_move")
p = [Fraction(params[key]) for key in keys]
B_hand = [[[Fraction(0)] * 4 for _ in range(n)] for _ in range(n)]
for s, cell in enumerate(cells):
    targets = (cell["successor"], cell["successor"], cell["upstream"], cell["side"])
    for a, target in enumerate(targets):
        B_hand[s][s][a] = 1 if target is None else 1 - p[a]
        if target is not None:
            B_hand[index[target]][s][a] = p[a]

# C: odor preference by odor level; creek with strong odor is home. D and E as declared.
home = ("creek", "strong")
C_hand = [
    params["home_preference"] if (HABITATS[h], ODORS[d]) == home else params["odor_preference"][d]
    for h in range(4)
    for d in range(3)
]
D_hand = [Fraction(0)] * n
D_hand[sea] = Fraction(params["initial_sea"])
D_hand[mouth] = 1 - Fraction(params["initial_sea"])
E_hand = [Fraction(x) for x in params["habit"]]

# Exact equality with the committed artifact, entry by entry (float(Fraction) is exact).
assert all(float(A_hand[o][s]) == A[o, s] for o in range(12) for s in range(n))
assert all(float(B_hand[i][j][a]) == B[i, j, a] for i in range(n) for j in range(n) for a in range(4))
assert C_hand == C.tolist()
assert [float(x) for x in D_hand] == D.tolist() and [float(x) for x in E_hand] == E.tolist()
print("A, B, C, D and E rebuilt from the rules equal the committed artifact exactly")
```

## Read the arrays in the dashboard

On **Model → Matrices**, open A at step 0 and move right from cell 0 to
cell 1. The same observation has a different probability. Switch to B and
choose upstream. Read down a column to find all possible destinations from a
single origin. Switch to E to compare the prior weights over actions with
the calculated policy probabilities. The model uses column-stochastic A
and B. Summing across a row generally gives no probability law.

Select row 4 of A, then **Try cue 4**. At step 0 the two possible
locations contribute equally, although their likelihoods differ. The
[worked example](06-active-inference-in-homeward.md#change-only-the-first-cue)
shows why. The preview always uses the agent's likelihoods. A separate
environment model can generate cues the agent did not expect at that cell.

## Where this lives

- `GEO-INFER-ACT/src/geo_infer_act/models/river_homing.py`: `RiverHomingParameters`
  (`from_mapping`), `compile_river_homing` (habitat, odor, A, B through its
  `put` helper, C, D, E), `RiverHomingModel.gnn_spec`.
- `GEO-INFER-ACT/src/geo_infer_act/core/gnn_spec.py` renders the GNN source;
  `core/gnn_contract.py` (`GNNArtifact`) validates A `(o, s)`, B `(s, s, u)`,
  C `(o,)`, D `(s,)`, E `(u,)` and column normalisation.
- `GEO-INFER-ACT/examples/cascadia/cascadia_homing.yaml`: every declared parameter.
- `GEO-INFER-ACT/examples/cascadia/data/`: `smith_river_homing.geo-infer.json`,
  `smith_river_homing.domain.json`, `smith_river_homing.gnn.md`.

## Related

- Previous: [03 The river network and its H3 cells](03-river-network-and-h3.md).
  Next: [05 The closed simulation loop](05-simulation-loop.md).
- [06 How active inference is used](06-active-inference-in-homeward.md): what A to
  E do in the inference.
- [07 GNN specification, export and provenance](07-gnn-and-provenance.md): how
  these arrays become the artifact.
- [11 Extending Homeward](11-extending-and-experiments.md): what must change
  together when a parameter changes.
- Reference: [Cascadia river homing](../../../GEO-INFER-ACT/docs/cascadia_river_homing.md),
  [model matrix](../../../GEO-INFER-ACT/docs/cascadia_model_matrix.md).
