"""Portable, path-free Homeward experiments using the model matrix contracts."""

from __future__ import annotations

from collections.abc import Mapping
import json
from typing import Annotated, Any, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from geo_infer_act.core.gnn_contract import _unique_object
from geo_infer_act.models.river_homing import RiverHomingParameters
from geo_infer_act.models.river_homing_study import Condition, condition_parameters
from geo_infer_act.runners.model_matrix_design import (
    DESIGN_BYTES,
    Digest,
    MatrixCase,
    MatrixDesign,
    MatrixModel,
    Name,
)
from geo_infer_act.runners.model_pair import PairDesign

Probability = Annotated[str, Field(pattern=r"^(0|1|[0-9]{1,2}/[1-9][0-9]?)$")]
Preference = Annotated[float, Field(ge=-8, le=8, multiple_of=0.25, allow_inf_nan=False)]
Three = tuple[Probability, Probability, Probability]
Four = tuple[Probability, Probability, Probability, Probability]


class ExperimentEnvironment(BaseModel):
    """Recorded host and owners, separate from the re-executable matrix receipt."""

    model_config = ConfigDict(
        frozen=True, strict=True, extra="forbid", str_min_length=1
    )
    revision: Annotated[str, Field(pattern=r"^[0-9a-f]{40}$")] | None
    act_dirty: bool | None
    platform: str
    architecture: str
    python: str
    versions: dict[str, str]
    inputs: dict[str, Digest]


class _Strict(BaseModel):
    model_config = ConfigDict(frozen=True, strict=True, extra="forbid")

    @model_validator(mode="after")
    def require_values(self) -> Self:
        if any(getattr(self, key) is None for key in self.model_fields_set):
            raise ValueError("omit unused settings instead of supplying null")
        return self


class CustomParameters(_Strict):
    """Only editable fields are accepted. Omitted fields inherit the reference."""

    habitat_likelihood: tuple[Four, Four, Four, Four] | None = None
    odor_likelihood: tuple[Three, Three, Three] | None = None
    hold_drift: Probability | None = None
    downstream_move: Probability | None = None
    upstream_move: Probability | None = None
    turn_move: Probability | None = None
    habit: Four | None = None
    odor_preference: tuple[Preference, Preference, Preference] | None = None
    home_preference: Preference | None = None

    @model_validator(mode="after")
    def check_grid(self) -> Self:
        settings = self.model_dump(exclude_none=True)
        if not settings:
            raise ValueError("custom parameters must include at least one setting")
        # Delegate probability ranges, dyadic fractions and exact row sums to ACT.
        params = RiverHomingParameters.from_mapping(settings)
        if any(value <= 0 for value in params.habit):
            raise ValueError("all four habit probabilities must be positive")
        probabilities = (
            *params.habit,
            params.hold_drift,
            params.downstream_move,
            params.upstream_move,
            params.turn_move,
            *(
                x
                for row in params.habitat_likelihood + params.odor_likelihood
                for x in row
            ),
        )
        if any(x.denominator > 64 for x in probabilities):
            raise ValueError("probabilities must be multiples of 1/64")
        return self


class ExperimentModel(_Strict):
    name: Name
    preset: Literal["reference", "uniform_habit", "uninformative_odor", "custom"]
    parameters: CustomParameters | None = None

    @model_validator(mode="after")
    def distinct_presets(self) -> Self:
        if (self.preset == "custom") != (self.parameters is not None):
            raise ValueError(
                "parameters are required and allowed only for custom models"
            )
        return self

    def compile_parameters(self, reference: Mapping[str, Any]) -> RiverHomingParameters:
        if self.parameters is not None:
            edits = self.parameters.model_dump(exclude_none=True)
            return RiverHomingParameters.from_mapping({**reference, **edits})
        return condition_parameters(
            RiverHomingParameters.from_mapping(reference), Condition(self.preset)
        )


class ExperimentRun(_Strict):
    steps: int = 48
    seeds: tuple[int, ...] = (7,)
    agent_seed: int = 0


class ExperimentDesign(_Strict):
    """A portable selection of models and cases on fixed Smith River geometry."""

    schema_version: Literal["geo-infer-act/homeward-experiment/1"]
    models: tuple[ExperimentModel, ...] = Field(min_length=1, max_length=8)
    cases: tuple[MatrixCase, ...] = Field(min_length=1, max_length=64)
    run: ExperimentRun = ExperimentRun()

    def matrix(self) -> MatrixDesign:
        return MatrixDesign(
            schema_version="geo-infer-act/model-matrix-design/1",
            models=tuple(
                MatrixModel(
                    name=m.name, artifact=f"{m.name}/smith_river_homing.geo-infer.json"
                )
                for m in self.models
            ),
            cases=self.cases,
            run=PairDesign(initial_state=0, **self.run.model_dump()),
        )

    @model_validator(mode="after")
    def check_matrix(self) -> Self:
        self.matrix()  # Validate names, selection, seed grid and workload before execution.
        return self


def validate_design(raw: bytes | str | Mapping[str, Any]) -> ExperimentDesign:
    """Parse duplicate-free, bounded UTF-8 before allocating an execution directory."""
    if isinstance(raw, Mapping):
        raw = json.dumps(raw, allow_nan=False)
    if isinstance(raw, str):
        raw = raw.encode("utf-8")
    if not isinstance(raw, bytes) or len(raw) > DESIGN_BYTES:
        raise ValueError("experiment design must be at most 64 KiB of UTF-8 JSON")
    try:
        json.loads(raw.decode("utf-8"), object_pairs_hook=_unique_object)
        return ExperimentDesign.model_validate_json(raw)
    except RecursionError as error:
        raise ValueError("experiment design is nested too deeply") from error


class StudyDesign(_Strict):
    """Paired seed blocks, each subject to all existing experiment constraints."""

    schema_version: Literal["geo-infer-act/homeward-study/1"]
    models: tuple[ExperimentModel, ...] = Field(min_length=1, max_length=8)
    cases: tuple[MatrixCase, ...] = Field(min_length=1, max_length=64)
    run: ExperimentRun
    batch_size: int = Field(default=16, ge=1, le=64)

    def batches(self) -> tuple[ExperimentDesign, ...]:
        seeds = self.run.seeds
        return tuple(
            ExperimentDesign(
                schema_version="geo-infer-act/homeward-experiment/1",
                cases=self.cases,
                models=self.models,
                run=self.run.model_copy(
                    update={"seeds": seeds[i : i + self.batch_size]}
                ),
            )
            for i in range(0, len(seeds), self.batch_size)
        )

    @model_validator(mode="after")
    def check_batches(self) -> Self:
        seeds = self.run.seeds
        if not 1 <= len(seeds) <= 64 or len(set(seeds)) != len(seeds):
            raise ValueError("a study requires 1 to 64 distinct process seeds")
        if len(seeds) * len(self.cases) * self.run.steps > 32768:
            raise ValueError("study exceeds 32768 observations")
        self.batches()
        return self


def validate_study(raw: bytes) -> StudyDesign:
    if len(raw) > DESIGN_BYTES:
        raise ValueError("study design exceeds 64 KiB")
    try:
        json.loads(raw.decode("utf-8"), object_pairs_hook=_unique_object)
        return StudyDesign.model_validate_json(raw)
    except RecursionError as error:
        raise ValueError("study design is nested too deeply") from error
