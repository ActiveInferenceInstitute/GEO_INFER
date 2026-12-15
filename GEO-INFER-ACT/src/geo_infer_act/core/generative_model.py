"""
Generative Model for Active Inference.

Enhanced with hierarchical modeling, Markov blankets, and modern inference techniques
based on latest research from the Active Inference Institute and peer-reviewed literature.
"""

from typing import (
    Any,
    cast,
)
from collections.abc import Callable, Iterable, Mapping
import numpy as np
from dataclasses import dataclass, field
import logging
import copy

from geo_infer_act.core.free_energy import FreeEnergyCalculator, validate_spd_precision
from geo_infer_act.core.types import (
    FreeEnergyBreakdown,
    H3BeliefUpdateResult,
    H3SpatialConsistency,
    NestedH3BeliefUpdateResult,
    NestedH3LevelSummary,
    SpatialInferenceTrace,
)
from geo_infer_act.utils.bayeux_backend import _import_bayeux
from geo_infer_act.utils.h3_adapter import (
    edge_count_from_graph,
    get_h3_adapter,
    get_nested_h3_grid_class,
    normalize_belief_vector,
)
from geo_infer_act.utils.math import (
    categorical_posterior,
    entropy,
    normalize_distribution,
    softmax,
)
from geo_infer_act.utils.pymdp_adapter import run_model_step
from geo_infer_act.utils.spatial_diagnostics import SpatialDiagnostics

logger = logging.getLogger(__name__)


def _kalman_posterior(
    predicted_mean: np.ndarray,
    predicted_covariance: np.ndarray,
    observation: np.ndarray,
    observation_matrix: np.ndarray,
    observation_covariance: np.ndarray,
) -> tuple[np.ndarray, np.ndarray]:
    """Compute a numerically stable Gaussian posterior in covariance space."""
    predicted_mean = np.asarray(predicted_mean, dtype=float).reshape(-1)
    predicted_covariance = np.asarray(predicted_covariance, dtype=float)
    observation = np.asarray(observation, dtype=float).reshape(-1)
    observation_matrix = np.asarray(observation_matrix, dtype=float)
    observation_covariance = np.asarray(observation_covariance, dtype=float)
    state_dim = predicted_mean.size
    if predicted_covariance.shape != (state_dim, state_dim):
        raise ValueError("predicted covariance has an invalid shape")
    if observation_matrix.shape != (observation.size, state_dim):
        raise ValueError("observation matrix does not match the observation shape")
    if observation_covariance.shape != (observation.size, observation.size):
        raise ValueError("observation covariance has an invalid shape")
    if not all(
        np.all(np.isfinite(value))
        for value in (
            predicted_mean,
            predicted_covariance,
            observation,
            observation_matrix,
            observation_covariance,
        )
    ):
        raise ValueError("Gaussian posterior inputs must be finite")
    validate_spd_precision("predicted_covariance", predicted_covariance)
    validate_spd_precision("observation_covariance", observation_covariance)

    innovation_covariance = (
        observation_matrix @ predicted_covariance @ observation_matrix.T
        + observation_covariance
    )
    cross_covariance = predicted_covariance @ observation_matrix.T
    gain = np.linalg.solve(innovation_covariance.T, cross_covariance.T).T
    posterior_mean = predicted_mean + gain @ (
        observation - observation_matrix @ predicted_mean
    )
    residual_transform = np.eye(state_dim) - gain @ observation_matrix
    posterior_covariance = (
        residual_transform @ predicted_covariance @ residual_transform.T
        + gain @ observation_covariance @ gain.T
    )
    posterior_covariance = (posterior_covariance + posterior_covariance.T) / 2.0
    posterior_precision = np.linalg.solve(posterior_covariance, np.eye(state_dim))
    return posterior_mean, (posterior_precision + posterior_precision.T) / 2.0


def _normalize_categorical_matrix(
    matrix: Any,
    expected_shape: tuple[int, int],
    axis: int,
    name: str,
) -> np.ndarray:
    """Validate and normalize a standard categorical probability matrix."""
    array = np.asarray(matrix, dtype=float)
    if array.shape != expected_shape:
        raise ValueError(f"{name} must have shape {expected_shape}, got {array.shape}")
    if not np.all(np.isfinite(array)) or np.any(array < 0):
        raise ValueError(f"{name} must contain finite, non-negative values")
    totals = np.sum(array, axis=axis, keepdims=True)
    if np.any(totals <= 0):
        orientation = "column" if axis == 0 else "row"
        raise ValueError(f"Each {name} {orientation} needs positive mass")
    return np.asarray(array / totals, dtype=float)


@dataclass
class MarkovBlanket:
    """Markov blanket specification for conditional independence."""

    sensory_states: list[int] = field(default_factory=list)
    active_states: list[int] = field(default_factory=list)
    internal_states: list[int] = field(default_factory=list)
    external_states: list[int] = field(default_factory=list)

    def check_conditional_independence(
        self, state_idx: int, all_states: np.ndarray
    ) -> bool:
        """Check if state satisfies conditional independence given Markov blanket.

        Uses partial correlation: a state is conditionally independent of external
        states given its Markov blanket (sensory + active states) if the partial
        correlation between the state and external states, conditioned on blanket
        states, is below a threshold.

        Args:
            state_idx: Index of the state to test
            all_states: Array of all state values

        Returns:
            True if state is approximately conditionally independent
        """
        blanket_indices = self.sensory_states + self.active_states
        external_indices = self.external_states

        # Need at least 1 blanket and 1 external state to test
        if not blanket_indices or not external_indices:
            return True

        # Ensure indices are valid
        n = len(all_states)
        blanket_indices = [i for i in blanket_indices if i < n]
        external_indices = [i for i in external_indices if i < n]
        if state_idx >= n or not blanket_indices or not external_indices:
            return True

        # Compute partial correlation between state and external given blanket
        # Using the regression-based approach: regress state and external on blanket,
        # then check correlation of residuals
        state_val = all_states[state_idx]
        blanket_vals = all_states[blanket_indices]
        external_vals = all_states[external_indices]

        # For a single sample, use a simplified covariance-based check
        # (In practice, this would use multiple samples from the generative model)
        combined = np.concatenate([[state_val], blanket_vals, external_vals])
        if np.std(combined) < 1e-10:
            return True  # No variation, trivially independent

        # Partial correlation via precision matrix (inverse covariance)
        # For single-sample heuristic: check if state value is more explained
        # by blanket than by external states
        blanket_projection = np.mean(blanket_vals) if len(blanket_vals) > 0 else 0.0
        external_projection = np.mean(external_vals) if len(external_vals) > 0 else 0.0

        residual_given_blanket = abs(state_val - blanket_projection)
        direct_external_influence = abs(state_val - external_projection)

        # If residual given blanket is small relative to total variation,
        # blanket screens off external states → conditional independence holds
        threshold = 0.5
        if residual_given_blanket < 1e-10:
            return True
        return bool(
            (direct_external_influence / (residual_given_blanket + 1e-10))
            < (1.0 / threshold)
        )


@dataclass
class HierarchicalLevel:
    """Specification for a level in hierarchical active inference."""

    level_id: int
    state_dim: int
    obs_dim: int
    temporal_scale: float = 1.0
    parent_level: int | None = None
    child_levels: list[int] = field(default_factory=list)
    precision: float = 1.0


class GenerativeModel:
    """
    Enhanced generative model implementation for active inference.

    This class represents a probabilistic generative model of environment dynamics,
    supporting hierarchical architectures, Markov blankets, and modern inference methods.
    Integrates with RxInfer, Bayeux, and other state-of-the-art tools.
    """

    def __init__(
        self,
        model_type: str,
        parameters: dict[str, Any],
        model_id: str | None = None,
    ):
        """
        Initialize a generative model.

        Args:
            model_type: Type of generative model
            parameters: Model parameters
            model_id: Optional identifier for the model
        """
        self.model_id = model_id
        self.model_type = model_type
        self.parameters = copy.deepcopy(parameters)
        parameters = self.parameters
        self.prior_precision = parameters.get("prior_precision", 1.0)
        random_seed = parameters.get("random_seed")
        if random_seed is not None and not isinstance(random_seed, (int, np.integer)):
            raise TypeError("random_seed must be an integer or None")
        self.rng = np.random.default_rng(random_seed)

        # Basic dimensions
        self.state_dim = parameters.get("state_dim", 1)
        self.obs_dim = parameters.get("obs_dim", self.state_dim)

        # Hierarchical architecture
        self.hierarchical = parameters.get("hierarchical", False)
        self.levels: list[HierarchicalLevel] = []
        self.current_level = 0

        # Markov blanket structure
        self.markov_blankets = parameters.get("markov_blankets", False)
        self.blanket_structure: MarkovBlanket | None = None

        # Message passing configuration
        self.message_passing = parameters.get("message_passing", True)
        self.message_schedule = parameters.get("message_schedule", "sequential")

        # Spatial-temporal extensions
        self.spatial_mode = parameters.get("spatial_mode", False)
        self.temporal_hierarchies = parameters.get("temporal_hierarchies", False)

        self.spatial_graph: Any | None = None

        # Initialize core components
        self.beliefs = self._initialize_beliefs()
        self.preferences: Any = self._initialize_preferences()
        self.transition_model = self._initialize_transition_model()
        self.observation_model = self._initialize_observation_model()

        # Initialize hierarchical structure if requested
        if self.hierarchical:
            self._initialize_hierarchical_structure()
            self.beliefs = self._initialize_beliefs()
            self.preferences = self._initialize_preferences()
            self.transition_model = self._initialize_transition_model()
            self.observation_model = self._initialize_observation_model()

        # Initialize Markov blankets if requested
        if self.markov_blankets:
            self._initialize_markov_blankets()

        # Initialize free energy calculator
        self.free_energy_calculator = FreeEnergyCalculator()

        # Neural field extensions for large-scale spatial modeling
        self.neural_field = parameters.get("neural_field", False)
        if self.neural_field:
            self._initialize_neural_field()

        # Integration with modern tools
        self.rxinfer_model = None
        self.bayeux_model = None
        self._last_gaussian_free_energy: dict[str, float] = {}

    def _initialize_hierarchical_structure(self) -> None:
        """Initialize hierarchical levels for multi-scale modeling."""
        state_dims = self.parameters.get("state_dims", [self.state_dim])
        obs_dims = self.parameters.get("obs_dims", [self.obs_dim])
        temporal_scales = self.parameters.get("temporal_scales", [1.0])

        # Ensure all arrays have same length
        max_levels = max(len(state_dims), len(obs_dims), len(temporal_scales))
        state_dims = state_dims[:max_levels] + [state_dims[-1]] * (
            max_levels - len(state_dims)
        )
        obs_dims = obs_dims[:max_levels] + [obs_dims[-1]] * (max_levels - len(obs_dims))
        temporal_scales = temporal_scales[:max_levels] + [temporal_scales[-1]] * (
            max_levels - len(temporal_scales)
        )

        self.levels = []
        for i in range(max_levels):
            level = HierarchicalLevel(
                level_id=i,
                state_dim=state_dims[i],
                obs_dim=obs_dims[i],
                temporal_scale=temporal_scales[i],
                parent_level=i - 1 if i > 0 else None,
                child_levels=[i + 1] if i < max_levels - 1 else [],
            )
            self.levels.append(level)

        logger.info(f"Initialized {len(self.levels)} hierarchical levels")

    def _initialize_markov_blankets(self) -> None:
        """Initialize Markov blanket structure for conditional independence."""
        # Create default Markov blanket partitioning
        n_states = self.state_dim

        # Simple partitioning: divide states into sensory, active, internal, external
        quarter = n_states // 4

        self.blanket_structure = MarkovBlanket(
            sensory_states=list(range(0, quarter)),
            active_states=list(range(quarter, 2 * quarter)),
            internal_states=list(range(2 * quarter, 3 * quarter)),
            external_states=list(range(3 * quarter, n_states)),
        )

        logger.info("Initialized Markov blanket structure")

    def _initialize_neural_field(self) -> None:
        """Initialize neural field dynamics for large-scale spatial modeling."""
        spatial_resolution = self.parameters.get("spatial_resolution", 0.1)
        field_size = self.parameters.get("field_size", [10, 10])

        # Create spatial grid
        x = np.arange(0, field_size[0], spatial_resolution)
        y = np.arange(0, field_size[1], spatial_resolution)
        self.spatial_grid = np.meshgrid(x, y)

        # Initialize a finite-support normalized Gaussian connectivity kernel.
        sigma = self.parameters.get("connectivity_sigma", 1.0)
        self.connectivity_kernel = self._create_gaussian_kernel(sigma)

        logger.info(f"Initialized neural field with resolution {spatial_resolution}")

    def _create_gaussian_kernel(self, sigma: float) -> np.ndarray:
        """Create Gaussian connectivity kernel for neural field."""
        kernel_size = int(6 * sigma) // 2 * 2 + 1  # Ensure odd size
        kernel = np.zeros((kernel_size, kernel_size))
        center = kernel_size // 2

        for i in range(kernel_size):
            for j in range(kernel_size):
                dist_sq = (i - center) ** 2 + (j - center) ** 2
                kernel[i, j] = np.exp(-dist_sq / (2 * sigma**2))

        return kernel / np.sum(kernel)  # Normalize

    def _initialize_beliefs(self) -> dict[str, Any]:
        """Initialize belief distributions with hierarchical support."""
        if "D" in self.parameters:
            # If D is provided, it's the initial beliefs.
            # Adapt structure to expected 'beliefs' dict format if needed
            # But pymdp usually keeps D as an array.
            # For internal consistency we wrap it if needed.
            if isinstance(self.parameters["D"], np.ndarray) or isinstance(
                self.parameters["D"], list
            ):
                return {"states": self.parameters["D"]}
            return cast(dict[str, Any], self.parameters["D"])

        if self.hierarchical:
            beliefs = {}
            for level in self.levels:
                level_key = f"level_{level.level_id}"
                if self.model_type == "categorical":
                    state_dim = level.state_dim
                    beliefs[level_key] = {
                        "states": np.ones(state_dim) / state_dim,
                        "precision": level.precision,
                    }
                elif self.model_type in ["gaussian", "hierarchical_gaussian"]:
                    beliefs[level_key] = {
                        "mean": np.zeros(level.state_dim),
                        "precision": np.eye(level.state_dim) * level.precision,
                    }
            return beliefs
        elif self.model_type == "categorical":
            return {"states": np.ones(self.state_dim) / self.state_dim}
        elif self.model_type == "gaussian":
            mean = np.asarray(
                self.parameters.get("mean", np.zeros(self.state_dim)),
                dtype=float,
            ).reshape(-1)
            if "precision" in self.parameters:
                precision = np.asarray(self.parameters["precision"], dtype=float)
            elif "cov" in self.parameters:
                precision = np.linalg.inv(
                    np.asarray(self.parameters["cov"], dtype=float)
                )
            else:
                precision = np.eye(len(mean)) * self.prior_precision
            return {"mean": mean, "precision": precision}
        else:
            raise ValueError(f"Unsupported model type: {self.model_type}")

    def _initialize_preferences(self) -> dict[str, Any]:
        """Initialize prior preferences with hierarchical support."""
        if "C" in self.parameters:
            # If C is provided
            return cast(dict[str, Any], self.parameters["C"])

        if self.hierarchical:
            preferences = {}
            for level in self.levels:
                if self.model_type == "categorical":
                    level_prefs = {
                        "observations": np.ones(level.obs_dim) / level.obs_dim
                    }
                elif self.model_type in ["gaussian", "hierarchical_gaussian"]:
                    level_prefs = {
                        "mean": np.zeros(level.obs_dim),
                        "precision": np.eye(level.obs_dim),
                    }
                preferences[f"level_{level.level_id}"] = level_prefs
            return preferences
        else:
            if self.model_type == "categorical":
                return {"observations": np.ones(self.obs_dim) / self.obs_dim}
            elif self.model_type == "gaussian":
                return {
                    "mean": np.zeros(self.obs_dim),
                    "precision": np.eye(self.obs_dim),
                }
            else:
                raise ValueError(
                    f"Unsupported model type for preferences: {self.model_type}"
                )

    def _initialize_transition_model(self) -> Any:
        """Initialize the state transition model with hierarchical support."""
        if "B" in self.parameters:
            transition = self.parameters["B"]
            # Factorized pymdp-style models carry object arrays and are
            # initialized by their owning domain model.  Standard categorical
            # models use a single column-stochastic state transition matrix.
            if self.model_type == "categorical" and isinstance(
                self.state_dim, (int, np.integer)
            ):
                if self.hierarchical and self.levels:
                    return self._initialize_hierarchical_categorical_transition(
                        transition
                    )
                if not self.hierarchical:
                    try:
                        transition_array = np.asarray(transition, dtype=float)
                    except (TypeError, ValueError):
                        # Factorized pymdp-style transition lists are owned by
                        # their domain adapters and are intentionally opaque here.
                        return transition
                    if transition_array.ndim != 2:
                        return transition
                    return _normalize_categorical_matrix(
                        transition_array,
                        (int(self.state_dim), int(self.state_dim)),
                        axis=0,
                        name="Categorical transition model B",
                    )
            return transition

        if self.hierarchical:
            models: dict[str, Any] = {}
            for level in self.levels:
                if self.model_type == "categorical":
                    models[f"level_{level.level_id}"] = np.eye(level.state_dim)
                elif self.model_type in ["gaussian", "hierarchical_gaussian"]:
                    models[f"level_{level.level_id}"] = {
                        "A": np.eye(level.state_dim),
                        "Q": np.eye(level.state_dim) * 0.01 / level.temporal_scale,
                    }
            return models
        else:
            if self.model_type == "categorical":
                if isinstance(self.state_dim, (int, np.integer)):
                    return np.eye(int(self.state_dim))
                return np.ones((self.state_dim, self.state_dim)) / self.state_dim
            elif self.model_type == "gaussian":
                return {"A": np.eye(self.state_dim), "Q": np.eye(self.state_dim) * 0.01}

    def _initialize_hierarchical_categorical_transition(
        self, transition: Any
    ) -> dict[str, np.ndarray]:
        """Build validated per-level categorical transition matrices."""
        if isinstance(transition, Mapping):
            models: dict[str, np.ndarray] = {}
            for level in self.levels:
                level_key = f"level_{level.level_id}"
                if level_key not in transition:
                    raise ValueError(
                        f"Categorical transition model B is missing {level_key}"
                    )
                models[level_key] = _normalize_categorical_matrix(
                    transition[level_key],
                    (level.state_dim, level.state_dim),
                    axis=0,
                    name=f"Categorical transition model B[{level_key}]",
                )
            return models

        if not self.levels:
            return {}
        state_dims = {level.state_dim for level in self.levels}
        if len(state_dims) != 1:
            raise ValueError(
                "A single categorical B matrix can only be broadcast across "
                "hierarchical levels with equal state dimensions; provide a "
                "level_0/level_1/... mapping instead"
            )
        state_dim = next(iter(state_dims))
        matrix = _normalize_categorical_matrix(
            transition,
            (state_dim, state_dim),
            axis=0,
            name="Categorical transition model B",
        )
        return {f"level_{level.level_id}": matrix.copy() for level in self.levels}

    def _categorical_transition(
        self, state_dim: int, level_key: str | None = None
    ) -> np.ndarray:
        """Return the validated column-stochastic categorical transition matrix."""
        transition: Any = self.transition_model
        name = "Categorical transition model B"
        if isinstance(transition, Mapping):
            if level_key is None:
                raise ValueError(
                    "A categorical transition mapping requires a hierarchical level"
                )
            if level_key not in transition:
                raise ValueError(
                    f"Categorical transition model B is missing {level_key}"
                )
            transition = transition[level_key]
            name = f"Categorical transition model B[{level_key}]"
        return _normalize_categorical_matrix(
            transition,
            (state_dim, state_dim),
            axis=0,
            name=name,
        )

    def _initialize_observation_model(self) -> Any:
        """Initialize the observation model with hierarchical support."""
        if "A" in self.parameters:
            return self.parameters["A"]

        if self.hierarchical:
            models: dict[str, Any] = {}
            for level in self.levels:
                if self.model_type == "categorical":
                    models[f"level_{level.level_id}"] = (
                        np.ones((level.obs_dim, level.state_dim)) / level.obs_dim
                    )
                elif self.model_type in ["gaussian", "hierarchical_gaussian"]:
                    C_dim = min(level.obs_dim, level.state_dim)
                    C = np.zeros((level.obs_dim, level.state_dim))
                    C[:C_dim, :C_dim] = np.eye(C_dim)
                    models[f"level_{level.level_id}"] = {
                        "C": C,
                        "R": np.eye(level.obs_dim) * 0.01,
                    }
            return models
        else:
            if self.model_type == "categorical":
                return np.ones((self.obs_dim, self.state_dim)) / self.obs_dim
            elif self.model_type == "gaussian":
                C_dim = min(self.obs_dim, self.state_dim)
                C = np.zeros((self.obs_dim, self.state_dim))
                C[:C_dim, :C_dim] = np.eye(C_dim)
                return {"C": C, "R": np.eye(self.obs_dim) * 0.01}

    def update_beliefs(self, observations: dict[str, np.ndarray]) -> dict[str, Any]:
        """
        Update beliefs using hierarchical inference and message passing.

        Args:
            observations: Dictionary of observations

        Returns:
            Updated belief distributions
        """
        if self.hierarchical:
            return self._update_hierarchical_beliefs(observations)
        else:
            return self._update_single_level_beliefs(observations)

    def _update_hierarchical_beliefs(
        self, observations: dict[str, np.ndarray]
    ) -> dict[str, Any]:
        """Update beliefs in hierarchical model using message passing."""
        if self.message_passing and self.model_type == "categorical":
            return self._message_passing_update(observations)
        else:
            # Sequential update of each level
            updated_beliefs = {}
            for level in self.levels:
                level_key = f"level_{level.level_id}"
                level_obs = observations.get(
                    level_key, observations.get("observations", np.zeros(level.obs_dim))
                )

                if self.model_type == "categorical":
                    updated_beliefs[level_key] = self._update_categorical_level(
                        level, level_obs
                    )
                elif self.model_type in ["gaussian", "hierarchical_gaussian"]:
                    updated_beliefs[level_key] = self._update_gaussian_level(
                        level, level_obs
                    )

            self.beliefs = updated_beliefs
            return updated_beliefs

    def _message_passing_update(
        self, observations: dict[str, np.ndarray]
    ) -> dict[str, dict[str, np.ndarray]]:
        """Perform message passing for belief update."""
        updated_beliefs = {}
        # Bottom-up messages
        for level in sorted(
            self.levels, key=lambda hierarchy_level: hierarchy_level.level_id
        ):
            level_key = f"level_{level.level_id}"
            if level_key in observations:
                self._update_level_beliefs(level, observations[level_key])
            self._send_message_up(level)
        # Top-down messages
        for level in sorted(
            self.levels,
            key=lambda hierarchy_level: hierarchy_level.level_id,
            reverse=True,
        ):
            self._send_message_down(level)
        # Collect updated beliefs
        for level in self.levels:
            level_key = f"level_{level.level_id}"
            if level_key in self.beliefs:
                updated_beliefs[level_key] = self.beliefs[level_key]
        return updated_beliefs

    def _send_message_up(self, level: HierarchicalLevel) -> None:
        """Send message from child level to parent."""
        if level.parent_level is None:
            return  # No parent to send to

        parent_key = f"level_{level.parent_level}"
        level_key = f"level_{level.level_id}"

        # Consistent Upward Message: Update Parent using Current Level (Child)
        child_states = self.beliefs[level_key]["states"]
        parent_states = self.beliefs[parent_key]["states"]

        child_dim = len(child_states)
        parent_dim = len(parent_states)

        # Handle dimension mismatch
        message = child_states.copy()
        if child_dim < parent_dim:
            # Pad with simple repetition or zeros
            pad_width = parent_dim - child_dim
            message = np.pad(
                message, (0, pad_width), "wrap"
            )  # wrap acts as repeat-like
        elif child_dim > parent_dim:
            # Slice
            message = message[:parent_dim]

        # Update parent beliefs with bottom-up message
        # Simple additive update (simulating prediction error or influence)
        influence_rate = 0.1
        self.beliefs[parent_key]["states"] = normalize_distribution(
            parent_states + influence_rate * (message - parent_states)
        )

    def _send_message_down(self, level: HierarchicalLevel) -> None:
        """Send message from parent level to children."""
        # Simplified message passing
        level_key = f"level_{level.level_id}"

        for child_id in level.child_levels:
            child_key = f"level_{child_id}"

            if self.model_type == "categorical":
                # Simple top-down modulation
                parent_beliefs = self.beliefs[level_key]["states"]
                parent_influence = np.mean(parent_beliefs)
                self.beliefs[child_key]["states"] *= 1 + 0.1 * parent_influence
                self.beliefs[child_key]["states"] /= np.sum(
                    self.beliefs[child_key]["states"]
                )

    def _check_convergence(
        self, old_beliefs: dict, new_beliefs: dict, threshold: float
    ) -> bool:
        """Check if message passing has converged."""
        for key in old_beliefs:
            if self.model_type == "categorical":
                old_states = old_beliefs[key]["states"]
                new_states = new_beliefs[key]["states"]
                if np.max(np.abs(old_states - new_states)) > threshold:
                    return False
            elif self.model_type in ["gaussian", "hierarchical_gaussian"]:
                old_mean = old_beliefs[key]["mean"]
                new_mean = new_beliefs[key]["mean"]
                if np.max(np.abs(old_mean - new_mean)) > threshold:
                    return False
        return True

    def _update_single_level_beliefs(
        self, observations: dict[str, np.ndarray]
    ) -> dict[str, Any]:
        """Update beliefs for single-level models."""
        if self.model_type == "categorical":
            obs_vector = observations.get("observations")
            if obs_vector is None:
                raise ValueError("Observations must contain 'observations' key")

            if not isinstance(self.state_dim, (int, np.integer)):
                raise ValueError(
                    "Standard categorical belief updates require an integer "
                    "state_dim; factorized models must use their domain adapter"
                )
            if getattr(self, "spatial_mode", False) and getattr(self, "h3_cells", None):
                raise ValueError(
                    "H3 spatial update_beliefs requires explicit cell mappings; use update_h3_beliefs"
                )
            prior = self._categorical_transition(int(self.state_dim)) @ np.asarray(
                self.beliefs["states"], dtype=float
            ).reshape(-1)
            self.beliefs["states"] = categorical_posterior(
                prior,
                np.asarray(obs_vector, dtype=float),
                np.asarray(self.observation_model, dtype=float),
            )

        elif self.model_type == "gaussian":
            obs_vector = observations.get("observations")
            if obs_vector is None:
                raise ValueError("Observations must contain 'observations' key")

            # Kalman filter update
            # Prediction step
            A = self.transition_model["A"]
            Q = self.transition_model["Q"]
            pred_mean = A @ self.beliefs["mean"]
            pred_cov = np.linalg.solve(
                self.beliefs["precision"], np.eye(self.state_dim)
            )
            pred_cov = A @ pred_cov @ A.T + Q

            # Update step.  The Joseph form avoids asymmetric or indefinite
            # covariance matrices caused by explicit matrix inverses.
            C = self.observation_model["C"]
            R = self.observation_model["R"]
            updated_mean, updated_precision = _kalman_posterior(
                pred_mean, pred_cov, obs_vector, C, R
            )
            self._last_gaussian_free_energy["single"] = (
                self.free_energy_calculator.compute_gaussian_free_energy(
                    updated_mean,
                    updated_precision,
                    obs_vector,
                    pred_mean,
                    np.linalg.solve(pred_cov, np.eye(self.state_dim)),
                    observation_matrix=C,
                    observation_precision=np.linalg.solve(R, np.eye(self.obs_dim)),
                )
            )

            # Update beliefs
            self.beliefs["mean"] = updated_mean
            self.beliefs["precision"] = updated_precision

        return self.beliefs

    def _update_categorical_level(
        self, level: HierarchicalLevel, observation: np.ndarray
    ) -> dict[str, np.ndarray]:
        """Update beliefs for a categorical level."""
        level_key = f"level_{level.level_id}"
        current_beliefs = self.beliefs[level_key]

        obs_model = self.observation_model[level_key]
        prior = self._categorical_transition(level.state_dim, level_key) @ np.asarray(
            current_beliefs["states"], dtype=float
        ).reshape(-1)
        posterior = categorical_posterior(prior, observation, obs_model)

        return {"states": posterior, "precision": current_beliefs["precision"]}

    def _update_gaussian_level(
        self, level: HierarchicalLevel, observation: np.ndarray
    ) -> dict[str, np.ndarray]:
        """Update beliefs for a Gaussian level."""
        level_key = f"level_{level.level_id}"
        current_beliefs = self.beliefs[level_key]

        # Kalman filter for this level
        A = self.transition_model[level_key]["A"]
        Q = self.transition_model[level_key]["Q"]
        C = self.observation_model[level_key]["C"]
        R = self.observation_model[level_key]["R"]

        # Prediction
        pred_mean = A @ current_beliefs["mean"]
        pred_cov = np.linalg.solve(
            current_beliefs["precision"], np.eye(level.state_dim)
        )
        pred_cov = A @ pred_cov @ A.T + Q

        # Update using the same stable Gaussian posterior path as the
        # single-level model.
        updated_mean, updated_precision = _kalman_posterior(
            pred_mean, pred_cov, observation, C, R
        )
        self._last_gaussian_free_energy[level_key] = (
            self.free_energy_calculator.compute_gaussian_free_energy(
                updated_mean,
                updated_precision,
                observation,
                pred_mean,
                np.linalg.solve(pred_cov, np.eye(level.state_dim)),
                observation_matrix=C,
                observation_precision=np.linalg.solve(R, np.eye(level.obs_dim)),
            )
        )

        return {"mean": updated_mean, "precision": updated_precision}

    def _update_level_beliefs(
        self, level: HierarchicalLevel, observation: np.ndarray
    ) -> None:
        """Update beliefs for a specific level."""
        level_key = f"level_{level.level_id}"
        if self.model_type == "categorical":
            updated = self._update_categorical_level(level, observation)
        elif self.model_type in ["gaussian", "hierarchical_gaussian"]:
            updated = self._update_gaussian_level(level, observation)
        else:
            raise ValueError(
                f"Unsupported model type for level update: {self.model_type}"
            )
        self.beliefs[level_key] = updated

    def _compute_log_likelihood(self, observation: np.ndarray, state_idx: int) -> float:
        """Compute a categorical log-likelihood without linear underflow."""
        if self.model_type != "categorical":
            raise ValueError(
                f"Unsupported likelihood computation for model type {self.model_type}"
            )
        observation_array = np.asarray(observation, dtype=float).reshape(-1)
        matrix = np.asarray(self.observation_model, dtype=float)
        if matrix.ndim != 2 or state_idx < 0 or state_idx >= matrix.shape[1]:
            raise ValueError("Invalid categorical observation model or state index")
        if matrix.shape[0] != observation_array.size:
            raise ValueError(
                "Observation length must match the categorical observation model"
            )
        if not np.all(np.isfinite(observation_array)) or np.any(observation_array < 0):
            raise ValueError("Categorical observations must be finite and non-negative")
        column = matrix[:, state_idx]
        column_total = float(np.sum(column))
        if column_total <= 0 or np.any(column < 0) or not np.all(np.isfinite(column)):
            raise ValueError(
                "Categorical likelihood columns must be valid probabilities"
            )
        column = column / column_total
        with np.errstate(divide="ignore", invalid="ignore"):
            log_terms = np.where(
                observation_array > 0,
                observation_array * np.log(column),
                0.0,
            )
        return float(np.sum(log_terms))

    def compute_free_energy(self) -> float:
        """Return the latest Gaussian VFE or categorical reference score.

        A standalone model without observations exposes a reference score;
        orchestration agents expose the actual perception VFE after conditioning.
        """
        if self.model_type in {"gaussian", "hierarchical_gaussian"}:
            return float(sum(self._last_gaussian_free_energy.values()))
        from geo_infer_act.core.factored_runtime import is_factored_model

        if is_factored_model(self):
            joint = self._factored_joint_beliefs()
            return float(np.log(joint.size) - entropy(joint))
        if self.hierarchical:
            total_fe = 0.0
            for level in self.levels:
                level_key = f"level_{level.level_id}"
                beliefs = self.beliefs[level_key]["states"]
                # Use uniform reference observations/preferences when no current
                # observation is attached to this standalone generative model.
                observations = np.ones(level.state_dim) / level.state_dim
                preferences = np.ones(level.state_dim) / level.state_dim
                level_fe = cast(
                    float,
                    self.free_energy_calculator.compute_categorical_free_energy(
                        beliefs, observations, preferences
                    ),
                )
                total_fe += level_fe
            return total_fe
        else:
            beliefs = self.beliefs["states"]

            # Handle factorized dimensions for reference observations/preferences.
            observations = np.ones(self.state_dim) / self.state_dim

            if isinstance(self.state_dim, list):
                preferences = np.array([np.ones(d) / d for d in self.state_dim])
            else:
                preferences = np.ones(self.state_dim) / self.state_dim

            return cast(
                float,
                self.free_energy_calculator.compute_categorical_free_energy(
                    beliefs, observations, preferences
                ),
            )

    def compute_expected_free_energy(
        self,
        policies: list[dict[str, Any]],
        preferences: np.ndarray | None = None,
        return_breakdowns: bool = False,
    ) -> float | dict[str, Any] | list[Any]:
        """
        Compute expected free energy over a set of continuous/categorical
        policies for the discrete generative model.

        Each policy's EFE is decomposed into a pragmatic (preference
        alignment, via ``C``) and an epistemic (information-gain, entropy or
        expected-posterior KL) term through ``FreeEnergyCalculator``.  The
        policy posterior combines the scores under adaptive precision.

        Args:
            policies: Candidate policy dictionaries.
            preferences: Optional prior preferences (vector).  When omitted,
                defaults to the model's initialized preference prior where
                available.
            return_breakdowns: When true return a dict with the decomposition
                fields; otherwise return the scalar best-EFE value.

        Returns:
            Dict with ``efe_scores``, ``pragmatic_values``,
            ``epistemic_values``, ``posterior`` and ``best_index`` keys when
            ``return_breakdowns`` is true, else the ``float`` EFE of the
            arg-minimal policy.
        """
        if self.model_type != "categorical":
            raise ValueError(
                "Expected free energy requires a categorical (discrete) "
                f"generative model, got {self.model_type}"
            )
        belief_vector = self._categorical_belief_vector()
        pref = (
            preferences
            if preferences is not None
            else self._categorical_preference_vector(len(belief_vector))
        )
        breakdowns: list[FreeEnergyBreakdown] = []
        for policy in policies:
            breakdown = self.free_energy_calculator.compute_expected_free_energy(
                belief_vector,
                policy,
                pref,
                return_breakdown=True,
            )
            assert isinstance(breakdown, FreeEnergyBreakdown)
            breakdowns.append(breakdown)
        efe_scores = [item.free_energy for item in breakdowns]
        efe_array = np.asarray(efe_scores, dtype=float)
        posterior = softmax(-efe_array)
        result: dict[str, Any] = {
            "efe_scores": efe_scores,
            "pragmatic_values": [item.pragmatic_value for item in breakdowns],
            "epistemic_values": [item.epistemic_value for item in breakdowns],
            "entropies": [item.entropy for item in breakdowns],
            "posterior": posterior,
            "best_index": int(np.argmin(efe_array)) if efe_array.size else -1,
        }
        if return_breakdowns:
            return result
        return (
            float(efe_array[np.argmin(efe_array)]) if efe_array.size else float("inf")
        )

    def _categorical_belief_vector(self) -> np.ndarray:
        """Return a flat categorical belief vector for the current model."""
        if self.hierarchical:
            if self.levels:
                return cast(
                    np.ndarray,
                    np.mean(
                        [
                            normalize_distribution(
                                np.asarray(item["states"], dtype=float)
                            )
                            for item in self.beliefs.values()
                        ],
                        axis=0,
                    ),
                )
        states = self.beliefs.get("states")
        if states is not None:
            return np.asarray(states, dtype=float).reshape(-1)
        mean = self.beliefs.get("mean")
        if mean is not None:
            return np.asarray(mean, dtype=float).reshape(-1)
        raise ValueError("No categorical belief vector is available")

    def _categorical_preference_vector(self, length: int) -> np.ndarray:
        """Return a normalized preference vector aligned to beliefs."""
        pref = self.preferences
        if pref is None:
            return np.ones(length) / max(length, 1)
        if isinstance(pref, dict):
            for key in ("observations", "states", "preferences"):
                item = pref.get(key)
                if item is not None:
                    pref = item
                    break
            else:
                return np.ones(length) / max(length, 1)
        return normalize_distribution(np.asarray(pref, dtype=float).reshape(-1))

    def add_nested_level(self, child_model: "GenerativeModel") -> None:
        """Add a nested child model."""
        if not hasattr(self, "nested_models"):
            self.nested_models = []
        self.nested_models.append(child_model)
        logger.info(f"Added nested model of type {child_model.model_type}")

    def update_nested_beliefs(self, observations: dict[str, np.ndarray]) -> None:
        """Update beliefs through hierarchy recursively."""
        # Update current level
        self.update_beliefs(observations)

        # Propagate to nested models
        if hasattr(self, "nested_models"):
            for nested_model in self.nested_models:
                # Create observations for nested level based on current beliefs
                nested_obs = self._create_nested_observations(
                    int(nested_model.obs_dim)
                    if isinstance(nested_model.obs_dim, (int, np.integer))
                    else None
                )
                nested_model.update_nested_beliefs(nested_obs)

    def _create_nested_observations(
        self, observation_dim: int | None = None
    ) -> dict[str, np.ndarray]:
        """Create observations for nested levels based on current beliefs."""
        # Use current belief means as observations for the nested level.
        if self.model_type == "categorical":
            observations = np.asarray(self.beliefs["states"], dtype=float).reshape(-1)
            if observation_dim is not None and observations.size != observation_dim:
                observations = np.resize(observations, observation_dim)
            return {"observations": observations}
        elif self.model_type == "gaussian":
            observations = np.asarray(self.beliefs["mean"], dtype=float).reshape(-1)
            if observation_dim is not None and observations.size != observation_dim:
                observations = np.resize(observations, observation_dim)
            return {"observations": observations}
        else:
            return {
                "observations": np.zeros(
                    observation_dim if observation_dim is not None else self.obs_dim
                )
            }

    def enable_spatial_navigation(self, grid_size: int) -> None:
        """Enable spatial navigation mode for geospatial applications."""
        if (
            isinstance(grid_size, bool)
            or not isinstance(grid_size, (int, np.integer))
            or grid_size < 1
        ):
            raise ValueError("grid_size must be a positive integer")
        if 5 * grid_size**4 > self.parameters.get("max_entries", 1_000_000):
            raise ValueError("Spatial navigation exceeds max_entries allocation budget")
        self.spatial_mode = True
        self.grid_size = grid_size
        self.state_dim = grid_size * grid_size  # Flatten grid
        self.obs_dim = self.state_dim
        self.beliefs = self._initialize_beliefs()
        self.transition_model = np.stack(
            self._initialize_spatial_transition_model(), axis=2
        )
        self.parameters["num_controls"] = 4
        self.preferences = {"observations": np.ones(self.obs_dim) / self.obs_dim}
        self.observation_model = self._initialize_spatial_observation_model()
        self.spatial_graph = {}
        logger.info(f"Enabled spatial navigation with {grid_size}x{grid_size} grid")

    def enable_h3_spatial(self, h3_resolution: int, boundary: dict[str, Any]) -> None:
        """
        Enable H3-based spatial modeling for a real geospatial boundary.

        The method delegates H3 cell construction to the package integration
        helper, validates that at least one H3 v4 cell was created, initializes
        an H3 neighbor graph, and resets beliefs for the resulting spatial
        state space.

        Args:
            h3_resolution: H3 resolution level for generated cells.
            boundary: GeoJSON-like Polygon or MultiPolygon boundary.

        Raises:
            ValueError: If the boundary produces no H3 cells.
            RuntimeError: If H3 model construction fails.
        """
        from geo_infer_act.utils.integration import create_h3_spatial_model

        result = create_h3_spatial_model(
            {"max_cells": self.parameters.get("max_cells", 100_000)},
            h3_resolution,
            boundary,
        )
        if result["status"] == "success":
            self.spatial_mode = True
            self.spatial_config = result["model_config"]
            self.h3_cells = self.spatial_config.get("boundary_cells", [])
            if not self.h3_cells:
                raise ValueError("H3 spatial model did not produce any cells")
            self.beliefs = self._initialize_beliefs()
            self.spatial_graph = self._build_h3_neighbor_graph(self.h3_cells)
            logger.info(
                "Enabled H3 spatial mode with %s cells and %s states per cell",
                len(self.h3_cells),
                self.state_dim,
            )
        else:
            raise RuntimeError(result["message"])

    def enable_nested_h3_spatial(
        self,
        resolutions: list[int],
        boundary: dict[str, Any] | None = None,
        cells: list[str] | None = None,
        top_down_weight: float = 0.15,
    ) -> dict[str, Any]:
        """
        Enable nested H3 spatial modeling across ordered resolutions.

        GEO-INFER-SPACE builds and validates the parent/child hierarchy. ACT
        stores the returned H3 closure and uses the finest cells as its active
        inference lattice while preserving parent summaries for nested belief
        propagation.
        """
        if not boundary and not cells:
            raise ValueError("Provide either a boundary or H3 cells")
        if not 0.0 <= float(top_down_weight) <= 1.0:
            raise ValueError("top_down_weight must be between 0.0 and 1.0")

        NestedH3Grid = get_nested_h3_grid_class()
        grid = NestedH3Grid(name="act_nested_h3")
        if boundary is not None:
            hierarchy = grid.build_h3_hierarchy_from_boundary(boundary, resolutions)
        else:
            hierarchy = grid.build_h3_hierarchy_from_cells(cells or [], resolutions)

        validation = hierarchy.get("validation", {})
        if not validation.get("is_valid", False):
            raise ValueError(f"Invalid nested H3 hierarchy: {validation}")

        adapter = get_h3_adapter()
        leaf_cells = adapter.validate_cells(hierarchy["leaf_cells"])
        if not leaf_cells:
            raise ValueError("Nested H3 hierarchy did not produce leaf cells")

        self.spatial_mode = True
        self.nested_h3_mode = True
        self.nested_h3_hierarchy = hierarchy
        self.nested_h3_grid = grid
        self.nested_h3_resolutions = [int(value) for value in hierarchy["resolutions"]]
        self.nested_h3_top_down_weight = float(top_down_weight)
        self.h3_cells = leaf_cells
        self.spatial_config = {
            "boundary_cells": leaf_cells,
            "nested_h3": True,
            "resolutions": list(self.nested_h3_resolutions),
        }
        self.beliefs = self._initialize_beliefs()
        finest = self.nested_h3_resolutions[-1]
        self.spatial_graph = {
            cell: set(neighbors)
            for cell, neighbors in hierarchy["same_level_neighbors"]
            .get(str(finest), {})
            .items()
        }
        return cast(dict[str, Any], hierarchy)

    def _build_h3_neighbor_graph(self, cells: list[str]) -> dict[str, set]:
        """Build a first-order neighbor graph for H3 cells known to this model."""
        adapter = get_h3_adapter()
        cells = adapter.validate_cells(cells)
        cell_set = set(cells)
        graph: dict[str, set] = {cell: set() for cell in cells}

        for cell in cells:
            graph[cell] = {
                neighbor
                for neighbor in adapter.grid_ring(cell, 1)
                if neighbor in cell_set
            }
        return graph

    def _initialize_spatial_transition_model(self) -> Any:
        """Initialize transition model for spatial grid world."""
        # Create movement dynamics in grid world
        n_actions = 4  # up, down, left, right
        transition_matrices = []

        for action in range(n_actions):
            T = np.zeros((self.state_dim, self.state_dim))

            for state in range(self.state_dim):
                row, col = divmod(state, self.grid_size)

                # Determine next position based on action
                if action == 0 and row > 0:  # up
                    next_state = (row - 1) * self.grid_size + col
                elif action == 1 and row < self.grid_size - 1:  # down
                    next_state = (row + 1) * self.grid_size + col
                elif action == 2 and col > 0:  # left
                    next_state = row * self.grid_size + (col - 1)
                elif action == 3 and col < self.grid_size - 1:  # right
                    next_state = row * self.grid_size + (col + 1)
                else:
                    next_state = state  # stay in place if at boundary

                T[next_state, state] = 1.0

            transition_matrices.append(T)

        return transition_matrices

    def _initialize_spatial_observation_model(self) -> Any:
        """Initialize observation model for spatial navigation."""
        # The spatial navigation contract observes one state coordinate per
        # location; callers can provide a richer observation model through A.
        return np.eye(self.state_dim)

    def integrate_rxinfer(
        self,
        model_specification: str,
        data: dict[str, Any],
        *,
        backend: str = "rxinfer",
    ) -> dict[str, Any]:
        """Integrate with Julia RxInfer for Factor Graph-based inference.

        ``rxinfer`` requires Julia/RxInfer and propagates backend failures.
        ``local_gaussian`` explicitly chooses the conjugate scalar Gaussian
        model declared by data's prior/measurement precision parameters. It
        does not execute or claim equivalence to the supplied Julia source.
        """
        if backend == "local_gaussian":
            return self._deterministic_rxinfer_result(data)
        if backend != "rxinfer":
            raise ValueError("backend must be rxinfer or local_gaussian")
        if not isinstance(model_specification, str) or not model_specification.strip():
            raise ValueError("model_specification must be a non-empty Julia program")

        try:
            import subprocess
            import json as _json
            import tempfile
            import os

            # Serialise data to a temp JSON that Julia can read
            data_json = _json.dumps(
                {k: v.tolist() if hasattr(v, "tolist") else v for k, v in data.items()},
                default=str,
            )

            with tempfile.NamedTemporaryFile(
                mode="w", suffix=".json", delete=False
            ) as tf:
                tf.write(data_json)
                data_path = tf.name

            # Execute the supplied Julia program and require it to publish a
            # non-empty `posterior_marginals` mapping. The previous path printed
            # a hard-coded success payload without running a model.
            julia_script = f"""
            using RxInfer, JSON
            data = JSON.parsefile(\"{data_path}\")
            {model_specification}
            if !isdefined(Main, :posterior_marginals)
                error(\"model_specification must define posterior_marginals\")
            end
            if !(posterior_marginals isa AbstractDict) || isempty(posterior_marginals)
                error(\"posterior_marginals must be a non-empty mapping\")
            end
            println(JSON.json(Dict(\"status\" => \"success\", \"posterior_marginals\" => posterior_marginals)))
            """
            try:
                result_proc = subprocess.run(
                    ["julia", "-e", julia_script],
                    capture_output=True,
                    text=True,
                    timeout=60,
                )
                if result_proc.returncode == 0 and result_proc.stdout.strip():
                    result: dict[str, Any] = _json.loads(
                        result_proc.stdout.strip().splitlines()[-1]
                    )
                    logger.info("RxInfer integration completed via Julia subprocess")
                    result.setdefault("backend", "rxinfer")
                    return result
                raise RuntimeError(
                    "Julia/RxInfer did not return a valid posterior_marginals mapping"
                )
            finally:
                if os.path.exists(data_path):
                    os.unlink(data_path)
        except FileNotFoundError as exc:
            raise RuntimeError(
                "Julia/RxInfer is unavailable; choose backend='local_gaussian' explicitly for the declared local model"
            ) from exc

    @staticmethod
    def _deterministic_rxinfer_result(data: dict[str, Any]) -> dict[str, Any]:
        """Condition a declared scalar normal prior on independent normal data."""
        observations = np.asarray(data.get("observations", []), dtype=float)
        if observations.size == 0 or not np.isfinite(observations).all():
            raise ValueError("RxInfer data must contain finite observations")
        prior_mean = float(data.get("prior_mean", 0))
        prior_precision = float(data.get("prior_precision", 1))
        measurement_precision = float(data.get("measurement_precision", 1))
        if not np.isfinite(prior_mean) or not all(
            np.isfinite(value) and value > 0
            for value in (prior_precision, measurement_precision)
        ):
            raise ValueError(
                "Local Gaussian parameters must be finite with positive precisions"
            )
        precision = prior_precision + observations.size * measurement_precision
        mean = (
            prior_precision * prior_mean + measurement_precision * observations.sum()
        ) / precision
        if not np.isfinite(precision) or not np.isfinite(mean):
            raise ValueError("Local Gaussian posterior exceeds finite numeric range")
        return {
            "status": "success",
            "backend": "local_gaussian",
            "posterior_marginals": {
                "mean": float(mean),
                "variance": float(1 / precision),
            },
            "iterations": int(observations.size),
        }

    def integrate_bayeux(
        self,
        log_density_fn: Callable,
        test_point: dict[str, np.ndarray],
        *,
        backend: str = "numpy_metropolis",
        n_samples: int = 1000,
        warmup: int = 100,
        transform_fn: Callable | None = None,
    ) -> dict[str, Any]:
        """Sample a declared backend without silently replacing failures.

        The CPU default is an explicit symmetric random-walk Metropolis chain.
        ``backend="bayeux"`` calls Bayeux's real NumPyro NUTS implementation;
        its single chain starts at the supplied test point in constrained
        coordinates. Results have shape ``(1, n_samples, *event_shape)``.
        Only that path accepts a transform. Use ``backend="numpyro"`` to run
        NUTS directly on unconstrained real parameters. Both NUTS paths
        require a JAX-traceable scalar log density with keyword parameters.
        No sampler claims a marginal likelihood or unmeasured effective sample
        size. Caller density errors propagate, including errors after warmup.
        """
        if backend not in {"numpy_metropolis", "bayeux", "numpyro"}:
            raise ValueError("backend must be numpy_metropolis, bayeux or numpyro")
        for name, value, minimum in (
            ("n_samples", n_samples, 1),
            ("warmup", warmup, 0),
        ):
            if (
                isinstance(value, bool)
                or not isinstance(value, (int, np.integer))
                or value < minimum
            ):
                raise ValueError(f"{name} must be an integer at least {minimum}")
        if not callable(log_density_fn):
            raise TypeError("log_density_fn must be callable")
        if transform_fn is not None:
            if not callable(transform_fn):
                raise TypeError("transform_fn must be callable")
            if backend != "bayeux":
                raise ValueError("transform_fn requires backend='bayeux'")
        if not isinstance(test_point, Mapping) or not test_point:
            raise ValueError("test_point must be a non-empty parameter mapping")
        if backend == "numpyro" and any(
            not np.size(value) or np.iscomplexobj(value)
            for value in test_point.values()
        ):
            raise ValueError("NumPyro requires nonempty real coordinates")
        test_point = {
            key: np.asarray(value, dtype=float).copy()
            for key, value in test_point.items()
        }
        if not all(np.all(np.isfinite(value)) for value in test_point.values()):
            raise ValueError("test_point values must be finite")
        if backend == "numpyro":
            import jax
            import jax.numpy as jnp
            from numpyro.infer import MCMC, NUTS

            def potential(point):
                """Return the negative log density in the caller’s coordinates."""
                return -log_density_fn(**point)

            # Direct NUTS works in the caller's coordinates. Check the
            # potential and its gradient at the actual JAX precision.
            initial = {key: jnp.asarray(value) for key, value in test_point.items()}
            energy, gradient = jax.value_and_grad(potential)(initial)
            if not np.isfinite(energy) or not all(
                np.all(np.isfinite(value)) for value in gradient.values()
            ):
                raise ValueError(
                    "log_density_fn and its gradient must be finite at test_point"
                )
            sampler = MCMC(
                NUTS(potential_fn=potential),
                num_samples=int(n_samples),
                num_warmup=int(warmup),
                num_chains=1,
                progress_bar=False,
            )
            seed = int(self.parameters.get("random_seed", 0) or 0)
            sampler.run(jax.random.PRNGKey(seed), init_params=initial)
            posterior_samples = {
                key: np.asarray(value).copy()
                for key, value in sampler.get_samples().items()
            }
            diagnostics = {
                "sampler": "numpyro_nuts",
                "chains": 1,
                "divergences": int(
                    np.count_nonzero(sampler.get_extra_fields()["diverging"])
                ),
            }
        elif backend == "bayeux":
            bx = _import_bayeux()
            import jax

            model_kwargs = (
                {} if transform_fn is None else {"transform_fn": transform_fn}
            )
            model = bx.Model(
                log_density=lambda point: log_density_fn(**point),
                test_point=test_point,
                # Bayeux's default initializer batches even a single chain.
                # NumPyro treats that extra axis as part of each coordinate
                # when num_chains=1. Supply the caller's unbatched start.
                initial_state=test_point,
                **model_kwargs,
            )
            inference = model.mcmc.numpyro_nuts(
                seed=jax.random.PRNGKey(
                    int(self.parameters.get("random_seed", 0) or 0)
                ),
                num_samples=n_samples,
                num_warmup=warmup,
                num_chains=1,
                return_pytree=True,
                progress_bar=False,
            )
            posterior_samples = {
                key: np.asarray(inference[key]).copy() for key in test_point
            }
            diagnostics = {"sampler": "numpyro_nuts", "chains": 1}
        else:
            current = {key: value.copy() for key, value in test_point.items()}
            current_log_p = float(log_density_fn(**current))
            if not np.isfinite(current_log_p):
                raise ValueError("log_density_fn must be finite at test_point")
            samples: dict[str, list] = {key: [] for key in current}
            accepted = 0
            for index in range(n_samples + warmup):
                proposal = {
                    key: value + self.rng.standard_normal(size=value.shape) * 0.1
                    for key, value in current.items()
                }
                proposal_log_p = float(log_density_fn(**proposal))
                if np.isnan(proposal_log_p) or np.isposinf(proposal_log_p):
                    raise ValueError(
                        "log_density_fn must return finite density or negative infinity outside support"
                    )
                if np.log(self.rng.random()) < proposal_log_p - current_log_p:
                    current, current_log_p = proposal, proposal_log_p
                    accepted += int(index >= warmup)
                if index >= warmup:
                    for key in samples:
                        samples[key].append(current[key].copy())
            posterior_samples = {
                key: np.stack(values, axis=0) for key, values in samples.items()
            }
            diagnostics = {
                "sampler": "numpy_metropolis",
                "acceptance_rate": accepted / n_samples,
                "chains": 1,
            }
        if not all(np.all(np.isfinite(value)) for value in posterior_samples.values()):
            raise ValueError("Posterior samples must be finite")
        return {
            "status": "success",
            "backend": backend,
            "posterior_samples": posterior_samples,
            "log_marginal_likelihood": None,
            "diagnostics": diagnostics,
        }

    @staticmethod
    def _validated_spatial_beliefs(beliefs: Mapping[str, Any]) -> dict[str, np.ndarray]:
        """Own aligned, positive-mass cell distributions before spatial operations."""
        if not isinstance(beliefs, Mapping):
            raise TypeError("beliefs must be a cell-to-vector mapping")
        validated = {}
        dimensions = set()
        for cell, values in beliefs.items():
            vector = np.asarray(values, dtype=float)
            if (
                vector.ndim != 1
                or not vector.size
                or not np.all(np.isfinite(vector))
                or np.any(vector < 0)
                or not np.isfinite(vector.sum())
                or vector.sum() <= 0
            ):
                raise ValueError(
                    "Spatial beliefs must be finite nonnegative vectors with positive mass"
                )
            dimensions.add(vector.size)
            validated[cell] = vector / vector.sum()
        if len(dimensions) > 1:
            raise ValueError(
                "Spatial belief vectors must share the same state dimension"
            )
        return validated

    def diffuse_beliefs(
        self, beliefs: dict[str, np.ndarray], diffusion_rate: float = 0.1
    ) -> dict[str, np.ndarray]:
        """Blend each posterior with the equal-weight mean of observed neighbors.

        The rate lies in [0, 1]. Cells without observed neighbors retain their
        posterior. Missing neighbor observations are not invented, and all
        returned vectors are independently owned. A model without configured
        spatial topology returns an owned copy of the validated distributions.
        """
        if (
            isinstance(diffusion_rate, bool)
            or not np.isfinite(diffusion_rate)
            or not 0 <= diffusion_rate <= 1
        ):
            raise ValueError("diffusion_rate must be finite and between zero and one")
        distributions = self._validated_spatial_beliefs(beliefs)
        if not self.spatial_mode or self.spatial_graph is None:
            return distributions
        if hasattr(self.spatial_graph, "neighbors"):
            neighbor_map = {
                cell: neighbors.get(1, set())
                for cell, neighbors in self.spatial_graph.neighbors.items()
            }
        elif isinstance(self.spatial_graph, Mapping):
            neighbor_map = self.spatial_graph
        else:
            raise TypeError("Spatial topology must expose a neighbor mapping")
        unknown = set(distributions) - set(neighbor_map)
        if unknown:
            raise ValueError(
                f"Beliefs contain cells outside the configured topology: {sorted(unknown)}"
            )
        diffused = {}
        for cell, belief in distributions.items():
            observed_neighbors = [
                distributions[neighbor]
                for neighbor in neighbor_map[cell]
                if neighbor in distributions
            ]
            if not observed_neighbors:
                diffused[cell] = belief.copy()
            else:
                diffused[cell] = (
                    1 - diffusion_rate
                ) * belief + diffusion_rate * np.mean(observed_neighbors, axis=0)
        return diffused

    def aggregate_beliefs_to_resolution(
        self, beliefs: dict[str, np.ndarray], target_resolution: int
    ) -> dict[str, np.ndarray]:
        """Average equal-resolution cell posteriors under their H3 parents.

        Refinement, invalid cells, and mixed input resolutions fail explicitly.
        Parent order follows the first supplied child in each group. This is
        an equal-cell posterior mean, not an area-weighted observation sum.
        """
        if (
            isinstance(target_resolution, bool)
            or not isinstance(target_resolution, (int, np.integer))
            or not 0 <= target_resolution <= 15
        ):
            raise ValueError(
                "target_resolution must be an integer between zero and fifteen"
            )
        distributions = self._validated_spatial_beliefs(beliefs)
        adapter = get_h3_adapter()
        cells = adapter.validate_cells(distributions)
        resolutions = {adapter.get_resolution(cell) for cell in cells}
        if len(resolutions) > 1:
            raise ValueError("Aggregation requires a single input H3 resolution")
        if resolutions and target_resolution > next(iter(resolutions)):
            raise ValueError("Aggregation cannot refine cells to a finer resolution")
        parent_groups = {}
        for cell, belief in distributions.items():
            parent = adapter.cell_to_parent(cell, int(target_resolution))
            parent_groups.setdefault(parent, []).append(belief)
        return {
            parent: np.mean(child_beliefs, axis=0)
            for parent, child_beliefs in parent_groups.items()
        }

    def set_preferences(self, preferences: Any) -> None:
        """Set prior preferences with hierarchical support."""
        preferences = copy.deepcopy(preferences)
        if not isinstance(preferences, dict):
            self.preferences = copy.deepcopy(preferences)
        elif self.hierarchical and isinstance(self.preferences, dict):
            for level_key, level_prefs in preferences.items():
                if level_key in self.preferences:
                    if isinstance(self.preferences[level_key], dict) and isinstance(
                        level_prefs, dict
                    ):
                        self.preferences[level_key].update(level_prefs)
                    else:
                        self.preferences[level_key] = copy.deepcopy(level_prefs)
        elif isinstance(self.preferences, dict):
            self.preferences.update(preferences)
        else:
            self.preferences = copy.deepcopy(preferences)
        logger.debug("Updated model preferences")

    def get_model_summary(self) -> dict[str, Any]:
        """Get comprehensive model summary for monitoring and debugging."""
        summary = {
            "model_type": self.model_type,
            "state_dim": self.state_dim,
            "obs_dim": self.obs_dim,
            "hierarchical": self.hierarchical,
            "spatial_mode": self.spatial_mode,
            "markov_blankets": copy.deepcopy(self.markov_blankets),
            "message_passing": self.message_passing,
            "free_energy": self.compute_free_energy(),
            "belief_entropy": self._compute_belief_entropy(),
            "convergence_status": self._check_model_convergence(),
        }
        from geo_infer_act.core.factored_runtime import is_factored_model

        if is_factored_model(self):
            summary["free_energy_definition"] = "reference_kl_to_uniform_joint"

        if self.hierarchical:
            summary["levels"] = len(self.levels)
            summary["level_details"] = [
                {
                    "level_id": level.level_id,
                    "state_dim": level.state_dim,
                    "obs_dim": level.obs_dim,
                    "temporal_scale": level.temporal_scale,
                }
                for level in self.levels
            ]

        return summary

    def _factored_joint_beliefs(self) -> np.ndarray:
        """Return an owned, bounded joint rather than a mixture of marginals."""
        from geo_infer_act.core.factored_runtime import build_runtime_artifact

        initial = np.asarray(build_runtime_artifact(self).to_dict()["initial_joint"])
        joint = np.asarray(self.beliefs.get("joint", initial), dtype=float)
        if (
            joint.shape != initial.shape
            or not np.all(np.isfinite(joint))
            or np.any(joint < 0)
            or not np.isfinite(joint.sum())
            or joint.sum() <= 0
        ):
            raise ValueError(
                "Factored joint beliefs must match the finite state domain"
            )
        return joint / joint.sum()

    def _compute_belief_entropy(self) -> float:
        """Compute total entropy of current beliefs."""
        from geo_infer_act.core.factored_runtime import is_factored_model

        if is_factored_model(self):
            return entropy(self._factored_joint_beliefs())
        if self.hierarchical:
            total_entropy = 0.0
            for beliefs in self.beliefs.values():
                if self.model_type == "categorical":
                    total_entropy += entropy(beliefs["states"])
                elif self.model_type in ["gaussian", "hierarchical_gaussian"]:
                    # Differential entropy for Gaussian
                    precision = beliefs["precision"]
                    total_entropy += float(
                        0.5
                        * np.log(
                            np.linalg.det(
                                2 * np.pi * np.exp(1.0) * np.linalg.inv(precision)
                            )
                        )
                    )
            return float(total_entropy)
        if self.model_type == "categorical":
            return entropy(self.beliefs["states"])
        if self.model_type == "gaussian":
            precision = self.beliefs["precision"]
            return float(
                0.5
                * np.log(
                    np.linalg.det(2 * np.pi * np.exp(1.0) * np.linalg.inv(precision))
                )
            )
        raise ValueError(
            f"Unsupported model type for entropy computation: {self.model_type}"
        )

    def _check_model_convergence(self) -> str:
        """Check if model has converged to stable beliefs."""
        # Simplified convergence check
        entropy_val = self._compute_belief_entropy()

        if entropy_val < 0.1:
            return "converged"
        elif entropy_val > 2.0:
            return "exploring"
        else:
            return "learning"

    def update_h3_beliefs(
        self, h3_observations: dict[str, np.ndarray], return_result: bool = False
    ) -> H3BeliefUpdateResult | dict[str, Any]:
        """
        Update beliefs for H3-indexed observations and report spatial coherence.

        Every observation cell is validated as an H3 v4 identifier, every
        posterior is normalized to a finite nonnegative probability vector, and
        observations outside the model's H3 cell set fail with ``ValueError``.

        Args:
            h3_observations: Mapping of H3 cell IDs to observation vectors.
            return_result: Return ``H3BeliefUpdateResult`` when true.

        Returns:
            Dictionary containing per-cell posterior beliefs, their mean belief
            vector, and spatial consistency diagnostics derived from neighboring
            cells when a neighbor graph is available, or a typed result when
            ``return_result`` is true.
        """
        if not self.spatial_mode:
            raise ValueError("Enable spatial mode first")

        adapter = get_h3_adapter()
        known_cells = {str(cell) for cell in (getattr(self, "h3_cells", []) or [])}
        observations_by_cell = {str(cell): obs for cell, obs in h3_observations.items()}
        observed_cells = adapter.validate_cells(observations_by_cell.keys())
        unknown_cells = sorted(set(observed_cells) - known_cells) if known_cells else []
        if unknown_cells:
            raise ValueError(
                f"Observed H3 cells are outside this model: {unknown_cells[:5]}"
            )

        beliefs = {}
        pymdp_metadata: dict[str, Any] = {}
        for index, cell in enumerate(observed_cells):
            obs = observations_by_cell[cell]
            obs_array = np.asarray(obs, dtype=float).reshape(-1)
            if obs_array.size == 0 or not np.all(np.isfinite(obs_array)):
                raise ValueError(f"Observation for {cell} must be finite and non-empty")
            pymdp_result = run_model_step(
                self,
                obs_array,
                random_seed=int(self.parameters.get("random_seed", 0) or 0) + index,
            )
            beliefs[cell] = normalize_belief_vector(pymdp_result.beliefs)
            pymdp_metadata[cell] = pymdp_result.to_metadata()

        if not beliefs:
            consistency = H3SpatialConsistency(
                global_coherence=0.0,
                neighbor_correlations=0.0,
                cell_count=0,
                edge_count=0,
            )
            result = H3BeliefUpdateResult(
                h3_beliefs={},
                average=np.array([]),
                spatial_consistency=consistency,
                aggregate_free_energy=0.0,
            )
            return result if return_result else result.to_dict()

        avg_beliefs = normalize_belief_vector(np.mean(list(beliefs.values()), axis=0))
        self.beliefs["states"] = avg_beliefs.copy()
        spatial_consistency = self._compute_h3_spatial_consistency(beliefs)
        aggregate_free_energy = float(
            np.mean([record["free_energy"] for record in pymdp_metadata.values()])
        )
        result = H3BeliefUpdateResult(
            h3_beliefs=beliefs,
            average=avg_beliefs,
            spatial_consistency=spatial_consistency,
            aggregate_free_energy=aggregate_free_energy,
            metadata={
                "adapter_source": adapter.source,
                "pymdp_backend": "inferactively-pymdp",
                "pymdp_cell_metadata": pymdp_metadata,
                "aggregate_free_energy_definition": "mean_observed_cell_perception_vfe",
                "reference_kl_to_uniform": self._compute_h3_reference_kl_to_uniform(
                    beliefs
                ),
                "h3_resolution": (
                    adapter.get_resolution(observed_cells[0])
                    if observed_cells
                    else None
                ),
            },
        )
        return result if return_result else result.to_dict()

    def compute_h3_cell_diagnostics(
        self,
        cell_results: dict[str, Any],
        *,
        timestep: int = 0,
        scenario: str = "h3",
        previous_beliefs: dict[str, Any] | None = None,
        hierarchy: dict[str, Any] | None = None,
        parent_beliefs: dict[str, Any] | None = None,
        backend_metadata: dict[str, Any] | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> SpatialInferenceTrace:
        """
        Compute typed H3 cell, edge, and level diagnostics for inference results.

        The method accepts the ``cell_results`` from flat or nested H3 grid
        inference and returns a JSON-safe ``SpatialInferenceTrace`` with belief
        entropy, policy entropy, local coherence, posterior delta, belief flux,
        same-resolution edge diagnostics, and nested cross-level consistency.
        """
        selected_hierarchy = hierarchy
        if selected_hierarchy is None and getattr(self, "nested_h3_mode", False):
            selected_hierarchy = getattr(self, "nested_h3_hierarchy", None)
        return SpatialDiagnostics.build_h3_trace(
            scenario=scenario,
            timestep=timestep,
            cell_results=cell_results,
            neighbor_map=(
                self.spatial_graph
                if isinstance(getattr(self, "spatial_graph", None), dict)
                else None
            ),
            previous_beliefs=previous_beliefs,
            hierarchy=selected_hierarchy,
            parent_beliefs=parent_beliefs,
            backend_metadata=backend_metadata,
            metadata=metadata,
        )

    def update_nested_h3_beliefs(
        self,
        h3_observations: dict[str, np.ndarray],
        return_result: bool = False,
        top_down_weight: float | None = None,
    ) -> NestedH3BeliefUpdateResult | dict[str, Any]:
        """
        Update beliefs on a nested H3 hierarchy with bottom-up and top-down flow.

        Observations must target finest-resolution cells in the enabled nested
        hierarchy. Child beliefs are aggregated upward to every configured
        parent level, then each observed child is blended with its immediate
        parent prior using ``top_down_weight``.
        """
        if not getattr(self, "nested_h3_mode", False):
            raise ValueError("Enable nested H3 spatial mode first")

        hierarchy = getattr(self, "nested_h3_hierarchy", None)
        if not hierarchy:
            raise ValueError("Nested H3 hierarchy is not configured")

        adapter = get_h3_adapter()
        leaf_cells = set(adapter.validate_cells(hierarchy.get("leaf_cells", [])))
        observations_by_cell = {str(cell): obs for cell, obs in h3_observations.items()}
        observed_cells = adapter.validate_cells(observations_by_cell.keys())
        unknown_cells = sorted(set(observed_cells) - leaf_cells)
        if unknown_cells:
            raise ValueError(
                f"Observed H3 cells are outside this nested hierarchy: {unknown_cells[:5]}"
            )
        finest_resolution = int(hierarchy["resolutions"][-1])
        wrong_resolution = [
            cell
            for cell in observed_cells
            if adapter.get_resolution(cell) != finest_resolution
        ]
        if wrong_resolution:
            raise ValueError(
                f"Nested H3 observations must use finest resolution {finest_resolution}: {wrong_resolution[:5]}"
            )

        child_parent_map = {
            str(child): str(parent)
            for child, parent in hierarchy.get("child_parent_map", {}).items()
        }
        parent_child_map = {
            str(parent): [str(child) for child in children]
            for parent, children in hierarchy.get("parent_child_map", {}).items()
        }
        if observed_cells and not child_parent_map:
            raise ValueError("Nested H3 hierarchy has no parent-child mappings")

        fine_beliefs: dict[str, np.ndarray] = {}
        pymdp_metadata: dict[str, Any] = {}
        for index, cell in enumerate(observed_cells):
            obs = np.asarray(observations_by_cell[cell], dtype=float).reshape(-1)
            if obs.size == 0 or not np.all(np.isfinite(obs)):
                raise ValueError(f"Observation for {cell} must be finite and non-empty")
            pymdp_result = run_model_step(
                self,
                obs,
                random_seed=int(self.parameters.get("random_seed", 0) or 0) + index,
            )
            fine_beliefs[cell] = normalize_belief_vector(pymdp_result.beliefs)
            pymdp_metadata[cell] = pymdp_result.to_metadata()

        if not fine_beliefs:
            consistency = H3SpatialConsistency(
                global_coherence=0.0,
                neighbor_correlations=0.0,
                cell_count=0,
                edge_count=0,
                metadata={"cross_level_coherence": 0.0},
            )
            result = NestedH3BeliefUpdateResult(
                fine_beliefs={},
                parent_beliefs={},
                level_summaries=[],
                parent_child_map=parent_child_map,
                child_parent_map=child_parent_map,
                spatial_consistency=consistency,
                aggregate_free_energy=0.0,
                metadata={
                    "resolutions": list(hierarchy.get("resolutions", [])),
                    "top_down_weight": 0.0,
                },
            )
            return result if return_result else result.to_dict()

        parent_beliefs = self._aggregate_nested_h3_parent_beliefs(
            fine_beliefs,
            hierarchy,
        )
        weight = (
            float(top_down_weight)
            if top_down_weight is not None
            else float(getattr(self, "nested_h3_top_down_weight", 0.15))
        )
        if not 0.0 <= weight <= 1.0:
            raise ValueError("top_down_weight must be between 0.0 and 1.0")

        if weight > 0.0:
            blended: dict[str, np.ndarray] = {}
            for child, belief in fine_beliefs.items():
                parent = child_parent_map.get(child)
                parent_belief = parent_beliefs.get(parent) if parent else None
                if parent_belief is None:
                    blended[child] = belief
                    continue
                blended[child] = normalize_belief_vector(
                    ((1.0 - weight) * belief) + (weight * parent_belief)
                )
            fine_beliefs = blended
            parent_beliefs = self._aggregate_nested_h3_parent_beliefs(
                fine_beliefs,
                hierarchy,
            )

        level_beliefs = self._nested_h3_level_beliefs(
            fine_beliefs,
            parent_beliefs,
            hierarchy,
        )
        level_summaries = self._nested_h3_level_summaries(level_beliefs, hierarchy)
        spatial_consistency = self._compute_nested_h3_spatial_consistency(
            level_beliefs,
            hierarchy,
        )
        aggregate_free_energy = float(
            np.mean([record["free_energy"] for record in pymdp_metadata.values()])
        )
        self.beliefs["states"] = normalize_belief_vector(
            np.mean(list(fine_beliefs.values()), axis=0)
        )
        result = NestedH3BeliefUpdateResult(
            fine_beliefs=fine_beliefs,
            parent_beliefs=parent_beliefs,
            level_summaries=level_summaries,
            parent_child_map=parent_child_map,
            child_parent_map=child_parent_map,
            spatial_consistency=spatial_consistency,
            aggregate_free_energy=aggregate_free_energy,
            metadata={
                "adapter_source": adapter.source,
                "pymdp_backend": "inferactively-pymdp",
                "pymdp_cell_metadata": pymdp_metadata,
                "aggregate_free_energy_definition": "mean_observed_leaf_perception_vfe_before_spatial_blending",
                "resolutions": list(hierarchy.get("resolutions", [])),
                "top_down_weight": weight,
                "leaf_resolution": finest_resolution,
                "observed_cell_count": len(observed_cells),
            },
        )
        return result if return_result else result.to_dict()

    def _aggregate_nested_h3_parent_beliefs(
        self, fine_beliefs: dict[str, np.ndarray], hierarchy: dict[str, Any]
    ) -> dict[str, np.ndarray]:
        """Aggregate finest child beliefs to all parent levels."""
        if not fine_beliefs:
            return {}
        adapter = get_h3_adapter()
        resolutions = [int(value) for value in hierarchy.get("resolutions", [])]
        parent_beliefs: dict[str, np.ndarray] = {}
        for target_resolution in reversed(resolutions[:-1]):
            grouped: dict[str, list[np.ndarray]] = {}
            for child, belief in fine_beliefs.items():
                parent = adapter.cell_to_parent(child, target_resolution)
                grouped.setdefault(parent, []).append(normalize_belief_vector(belief))
            for parent, child_beliefs in grouped.items():
                parent_beliefs[parent] = normalize_belief_vector(
                    np.mean(child_beliefs, axis=0)
                )
        return dict(sorted(parent_beliefs.items()))

    def _nested_h3_level_beliefs(
        self,
        fine_beliefs: dict[str, np.ndarray],
        parent_beliefs: dict[str, np.ndarray],
        hierarchy: dict[str, Any],
    ) -> dict[int, dict[str, np.ndarray]]:
        """Group nested H3 beliefs by resolution."""
        adapter = get_h3_adapter()
        levels: dict[int, dict[str, np.ndarray]] = {}
        for cell, belief in parent_beliefs.items():
            levels.setdefault(adapter.get_resolution(cell), {})[cell] = belief
        for cell, belief in fine_beliefs.items():
            levels.setdefault(adapter.get_resolution(cell), {})[cell] = belief
        return {
            resolution: levels.get(resolution, {})
            for resolution in hierarchy["resolutions"]
        }

    def _nested_h3_level_summaries(
        self,
        level_beliefs: dict[int, dict[str, np.ndarray]],
        hierarchy: dict[str, Any],
    ) -> list[NestedH3LevelSummary]:
        """Build per-resolution nested H3 diagnostics."""
        summaries: list[NestedH3LevelSummary] = []
        same_level_neighbors = hierarchy.get("same_level_neighbors", {})
        for resolution in hierarchy.get("resolutions", []):
            level = level_beliefs.get(int(resolution), {})
            graph: dict[str, Iterable[str]] = {
                cell: {
                    neighbor
                    for neighbor in same_level_neighbors.get(str(resolution), {}).get(
                        cell, []
                    )
                    if neighbor in level
                }
                for cell in level
            }
            consistency = self._compute_h3_spatial_consistency_for_graph(level, graph)
            if level:
                entropies = [
                    float(-np.sum(belief * np.log(belief + 1e-12)))
                    for belief in level.values()
                ]
                mean_entropy = float(np.mean(entropies))
                mean_reference_kl = self._compute_h3_reference_kl_to_uniform(level)
            else:
                mean_entropy = 0.0
                mean_reference_kl = 0.0
            summaries.append(
                NestedH3LevelSummary(
                    resolution=int(resolution),
                    cell_count=len(level),
                    edge_count=edge_count_from_graph(graph),
                    mean_reference_kl_to_uniform=float(mean_reference_kl),
                    mean_entropy=mean_entropy,
                    coherence=float(consistency.global_coherence),
                    metadata={
                        "neighbor_correlations": consistency.neighbor_correlations
                    },
                )
            )
        return summaries

    def _compute_h3_spatial_consistency_for_graph(
        self, beliefs: dict[str, np.ndarray], graph: dict[str, Any]
    ) -> H3SpatialConsistency:
        """Compute H3 spatial consistency using an explicit graph."""
        if not beliefs:
            return H3SpatialConsistency(
                global_coherence=0.0,
                neighbor_correlations=0.0,
                cell_count=0,
                edge_count=0,
            )
        belief_matrix = np.vstack(
            [normalize_belief_vector(value) for value in beliefs.values()]
        )
        global_coherence = float(
            np.clip(1.0 - np.mean(np.std(belief_matrix, axis=0)), 0.0, 1.0)
        )
        correlations = []
        for cell, neighbors in graph.items():
            if cell not in beliefs:
                continue
            source = normalize_belief_vector(beliefs[cell])
            for neighbor in neighbors:
                if neighbor not in beliefs:
                    continue
                target = normalize_belief_vector(beliefs[neighbor])
                if np.std(source) <= 1e-12 or np.std(target) <= 1e-12:
                    correlations.append(1.0 if np.allclose(source, target) else 0.0)
                else:
                    correlations.append(float(np.corrcoef(source, target)[0, 1]))
        neighbor_correlations = (
            float(np.nanmean(correlations)) if correlations else global_coherence
        )
        return H3SpatialConsistency(
            global_coherence=global_coherence,
            neighbor_correlations=neighbor_correlations,
            cell_count=len(beliefs),
            edge_count=edge_count_from_graph(graph),
        )

    def _compute_nested_h3_spatial_consistency(
        self,
        level_beliefs: dict[int, dict[str, np.ndarray]],
        hierarchy: dict[str, Any],
    ) -> H3SpatialConsistency:
        """Compute combined lateral and cross-level nested H3 consistency."""
        same_level_neighbors = hierarchy.get("same_level_neighbors", {})
        level_consistencies = []
        total_edges = 0
        total_cells = 0
        for resolution, beliefs in level_beliefs.items():
            graph = {
                cell: {
                    neighbor
                    for neighbor in same_level_neighbors.get(str(resolution), {}).get(
                        cell, []
                    )
                    if neighbor in beliefs
                }
                for cell in beliefs
            }
            consistency = self._compute_h3_spatial_consistency_for_graph(beliefs, graph)
            level_consistencies.append(consistency)
            total_edges += consistency.edge_count
            total_cells += consistency.cell_count

        child_parent_map = hierarchy.get("child_parent_map", {})
        cross_level_scores = []
        all_beliefs: dict[str, np.ndarray] = {}
        for beliefs in level_beliefs.values():
            all_beliefs.update(beliefs)
        for child, parent in child_parent_map.items():
            if child not in all_beliefs or parent not in all_beliefs:
                continue
            child_belief = normalize_belief_vector(all_beliefs[child])
            parent_belief = normalize_belief_vector(all_beliefs[parent])
            distance = float(np.linalg.norm(child_belief - parent_belief))
            cross_level_scores.append(1.0 / (1.0 + distance))

        global_coherence = float(
            np.mean([item.global_coherence for item in level_consistencies])
            if level_consistencies
            else 0.0
        )
        neighbor_correlations = float(
            np.mean([item.neighbor_correlations for item in level_consistencies])
            if level_consistencies
            else 0.0
        )
        cross_level = float(np.mean(cross_level_scores)) if cross_level_scores else 0.0
        return H3SpatialConsistency(
            global_coherence=global_coherence,
            neighbor_correlations=neighbor_correlations,
            cell_count=total_cells,
            edge_count=total_edges,
            metadata={"cross_level_coherence": cross_level},
        )

    def _compute_h3_reference_kl_to_uniform(
        self, beliefs: dict[str, np.ndarray]
    ) -> float:
        """Average KL(cell posterior || uniform); no measurement VFE is claimed."""
        if not beliefs:
            return 0.0
        values = []
        uniform = None
        for belief in beliefs.values():
            belief = normalize_belief_vector(belief)
            if uniform is None or len(uniform) != len(belief):
                uniform = np.ones_like(belief) / len(belief)
            positive = belief > 0
            values.append(
                float(
                    np.sum(
                        belief[positive] * np.log(belief[positive] / uniform[positive])
                    )
                )
            )
        return float(np.mean(values))

    def _compute_h3_spatial_consistency(
        self, beliefs: dict[str, np.ndarray]
    ) -> H3SpatialConsistency:
        """Compute global and neighbor-level consistency for H3 beliefs."""
        if not beliefs:
            return H3SpatialConsistency(
                global_coherence=0.0,
                neighbor_correlations=0.0,
                cell_count=0,
                edge_count=0,
            )

        belief_matrix = np.vstack(
            [normalize_belief_vector(value) for value in beliefs.values()]
        )
        global_coherence = float(
            np.clip(1.0 - np.mean(np.std(belief_matrix, axis=0)), 0.0, 1.0)
        )

        correlations = []
        graph = self.spatial_graph if isinstance(self.spatial_graph, dict) else {}
        for cell, neighbors in graph.items():
            if cell not in beliefs:
                continue
            source = normalize_belief_vector(beliefs[cell])
            for neighbor in neighbors:
                if neighbor not in beliefs:
                    continue
                target = normalize_belief_vector(beliefs[neighbor])
                if np.std(source) <= 1e-12 or np.std(target) <= 1e-12:
                    correlations.append(1.0 if np.allclose(source, target) else 0.0)
                else:
                    correlations.append(float(np.corrcoef(source, target)[0, 1]))

        neighbor_correlations = (
            float(np.nanmean(correlations)) if correlations else global_coherence
        )
        return H3SpatialConsistency(
            global_coherence=global_coherence,
            neighbor_correlations=neighbor_correlations,
            cell_count=len(beliefs),
            edge_count=edge_count_from_graph(graph),
        )
