# How far ahead must an agent plan in a large river network?

The [Homeward example](cascadia_river_homing.md) chooses each move by looking one
step ahead in a network of 26 cells. This study asks whether looking further
ahead helps, and whether that changes in networks with thousands of cells.

**Answer.** With a strong habit of swimming upstream, looking two or three moves
ahead brings home almost every agent that a one-step planner loses, and further
moves add nothing measurable. With a weaker upstream habit, looking three moves
ahead or more traps nearly every agent near the river mouth. From 231 to 20,041
cells, no network needed more than four moves.

The model describes a returning salmon, but every probability is a declared
assumption. The results are about planning in this model, not about real fish.

## Method

`run_planning_depth` runs one closed loop per seed and depth. At each step the
agent senses a habitat and odor cue, updates its exact belief over all cells,
scores every sequence of moves of the given depth, and takes the first move that
is most probable under those scores and the habit prior. Every depth faces the
same random numbers. A run ends at home or at the step limit, and runs that never
arrive count at the limit.

Scores are pymdp's: expected preference plus expected information gain, summed
over the planned moves. Beliefs are not updated inside a plan, so a sequence is
fixed in advance.

### Why this runs on a laptop

Checking every sequence normally costs `4^depth` belief updates over the whole
network. `LookaheadPlanner` instead groups cells that the remaining moves cannot
tell apart. The last move only needs to separate the few distinct cue patterns,
the move before it a few more, and so on. The scores are the same numbers: they
match pymdp 1.0.5 at depth one and a dense calculation at depths one to four to
within `1e-11`.

One decision at 5,041 cells took 0.85 ms at depth six and 12.5 ms at depth eight,
including the belief update. The full study made 19.5 million decisions in 1.2
CPU hours. It needs no GPU.

## Results

Networks: the retained lower Smith River lines traced at three H3 resolutions,
and two declared regular rivers with a tributary every ten cells. Steps are
means over all seeds; the saving is against depth one with a 95% interval.

| Network | Cells | Depth | Home | Mean steps | Steps saved (95%) |
| --- | ---: | ---: | ---: | ---: | ---: |
| Smith River, resolution 10 | 231 | 1 | 119/128 | 236 | |
| | | 2 | 128/128 | 195 | 41 (15 to 68) |
| | | 8 | 128/128 | 197 | 39 (13 to 66) |
| Smith River, resolution 12 | 2,000 | 1 | 114/128 | 1,596 | |
| | | 2 | 128/128 | 1,202 | 394 (198 to 590) |
| | | 6 | 128/128 | 1,203 | 394 (197 to 590) |
| Smith River, resolution 13 | 5,247 | 1 | 52/64 | 4,926 | |
| | | 2 | 62/64 | 3,451 | 1,476 (627 to 2,324) |
| | | 5 | 63/64 | 3,305 | 1,622 (740 to 2,503) |
| Regular river | 5,041 | 1 | 109/128 | 555 | |
| | | 2 | 123/128 | 431 | 124 (62 to 186) |
| | | 4 | 128/128 | 387 | 168 (97 to 239) |
| | | 8 | 128/128 | 387 | 168 (97 to 239) |
| Regular river | 20,041 | 1 | 55/64 | 1,825 | |
| | | 3 | 63/64 | 1,345 | 480 (165 to 794) |
| | | 5 | 64/64 | 1,285 | 540 (209 to 871) |

At resolution 10, all nine agents that a one-step planner lost had swum past
their home stream. They sat at the top of the main river, certain of their
position, still choosing to swim upstream. One step back looks no better than
staying, so only a longer plan shows that turning around pays.

### One hundred parameter settings

Settings vary the movement probabilities, preferences and habit on the 5,041-cell
river, with 64 seeds each. The outcome splits by the habit prior for swimming
upstream:

| Upstream habit | Settings | Home, depth 1 | Home, depth 3 | Home, depth 5 |
| --- | ---: | ---: | ---: | ---: |
| 1/2 or 5/8 | 45 | 2,187/2,880 | 2,815/2,880 | 2,862/2,880 |
| 3/8 | 55 | 2,760/3,520 | 2/3,520 | 0/3,520 |

With the strong habit, depth three saved steps in 44 of 45 settings. With the
weak habit it cost steps in 46 of 55 and helped in none.

The trap sits where estuary meets river. Cues there vary more, so a longer plan
that stays near the boundary promises repeated information gain. A weak habit
cannot outweigh it and the agent moves back and forth. The plan counts that gain
at every step because beliefs are not updated inside it. An agent that imagined
its own future learning might not be trapped; this study does not test that.

Judging a first move by its single best sequence instead of all sequences gives
the same split for the four habits tested (`--part rule`).

### Altered assumptions

With a uniform habit, or with odor cues that carry no information, no agent
reached home at any depth from one to five in either network tested.

## Limits

- The agent knows the network and its own probabilities exactly.
- Finer resolutions trace the same 59 river lines with more cells. They do not add
  streams. Cue ranges set in cells, such as the two-cell estuary, cover less
  ground at finer resolutions.
- Resolutions 11 to 13 need two declared rules, `outlet="largest"` and
  `max_sea_gap`: one short line never joins the main river, and the traced river
  ends before the coastline.
- The regular rivers are abstract. A network of a whole basin would need more
  survey lines than this repository retains.
- The number of groups depends on how repetitive the network is. An irregular
  network groups less and costs more, but the scores stay exact.

## Run it

```bash
uv run --no-sync python GEO-INFER-ACT/examples/cascadia/planning_depth_study.py \
  --part smoke --output /tmp/planning-depth-smoke.json
```

Use `--part size`, `conditions`, `sensitivity` or `rule` for the full parts. The
retained edition, with the arrival step of every seed, is
[`planning_depth_20261222.json`](../examples/cascadia/data/planning_depth_20261222.json).
Its timings come from a two-core x86-64 machine running two parts at once.

```python
import numpy as np

from geo_infer_act.core.flow_planning import LookaheadPlanner
from geo_infer_act.models.river_homing_sparse import branching_river_homing

river = branching_river_homing(
    main_stem=1000,
    natal_confluence=150,
    natal_length=40,
    tributary_spacing=10,
    tributary_length=40,
)
planner = LookaheadPlanner(river.model, 3)
belief = river.model.initial[:, None]
assert river.model.states == 5041
assert planner.sequence_scores(belief).shape == (1, 64)
assert planner.group_counts[-1] < 60
assert planner.choose(belief)[0] in range(4)
```
