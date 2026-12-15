---
name: aii-run-spatial-inference
description: "Index a public or synthetic location with H3, run a categorical GEO-INFER belief update, or inspect a spatial free-energy decomposition."
---


# Run a spatial active inference example

This exercise uses the public exports of GEO-INFER-SPACE and GEO-INFER-ACT. The learner should be able to interpret a categorical distribution and mark which quantities are agent beliefs, observations, actions, and evaluator outcomes. [First spatial inference analysis](https://github.com/ActiveInferenceInstitute/GEO_INFER/blob/c105c88f22e72c63eaaf9d9a08befb03a2064151/GEO-INFER-INTRA/docs/getting_started/first_analysis.md)

## Procedure

1. Convert a documented public point to an H3 cell, preserving latitude/longitude order and the representation’s resolution.
2. Compute one typed inference transition, then check the separately specified free-energy decomposition.
3. Attach the simulated beliefs, action and value to the cell after checking both package interfaces. Record which output is produced by each separate fixture.

## Interpret the output

Record the source revision, H3 resolution and coordinate order, state and observation dimensions, seed, action selection mode, input class, and the shape and finite values actually returned. The example indexes an isolated demonstration point and evaluates an abstract action label. Multi-cell or hierarchical results use additional typed interfaces and require appropriate H3 adjacency and resolution checks. Use public or synthetic coordinates in shared outputs. [GEO-INFER-ACT agent skill](https://github.com/ActiveInferenceInstitute/GEO_INFER/blob/c105c88f22e72c63eaaf9d9a08befb03a2064151/GEO-INFER-ACT/SKILL.md)

## Keep the spatial and inference evidence aligned

The recorded ACT and SPACE fixture maps `(37.7749, -122.4194)` to cell `89283082803ffff` at H3 resolution `9`, with latitude supplied first. Check the cell at the declared resolution before attaching the proposed `survey` action and normalized beliefs. A changed resolution yields a different index and calls for its own comparison.

Report the input coordinates, CRS, cell and resolution alongside the ACT fixture, belief vector and action. Check the separate free-energy example by recording the complexity, accuracy and residual of `F - (complexity - accuracy)`. Keep that residual with its own fixture when interpreting the typed step result.

## First check

Use the published point and return both the coordinate order and resolution with its H3 index. If another record uses the parent resolution, identify the parent relation before comparing labels or measurements. The separate ACT fixture provides a typed belief and action result. Retain it without assigning it to a changed cell or attaching a measured environmental outcome.

## Choose a reference

- [H3 cell and ACT walkthrough](references/h3-and-act.md). Open for the first-analysis commands, public coordinates, and narrower recorded ACT/SPACE fixture.

## Inputs

- GEO-INFER source checkout and locked environment
- Public or synthetic WGS84 coordinates
- Categorical observation and action labels

## Expected outputs

- H3 cell record with beliefs and proposed action
- Free-energy decomposition and native check status

## Skill prerequisites

- aii-discrete-perception

## Sources

- <https://github.com/ActiveInferenceInstitute/GEO_INFER/blob/c105c88f22e72c63eaaf9d9a08befb03a2064151/GEO-INFER-INTRA/docs/getting_started/first_analysis.md>
- <https://github.com/ActiveInferenceInstitute/GEO_INFER/blob/c105c88f22e72c63eaaf9d9a08befb03a2064151/GEO-INFER-ACT/SKILL.md>
- <https://github.com/ActiveInferenceInstitute/GEO_INFER/blob/c105c88f22e72c63eaaf9d9a08befb03a2064151/README.md>
