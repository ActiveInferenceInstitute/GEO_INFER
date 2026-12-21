"""Real installed Bayeux/NumPyro backend behavior with an analytical target."""

import json
import os
import sys
import tomllib
from pathlib import Path
from textwrap import dedent

import numpy as np
import pytest

from geo_infer_act.core.generative_model import GenerativeModel
from geo_infer_act.utils.integration import ModernToolsIntegration, integrate_bayeux
from geo_infer_test.process import run_process


def test_direct_backends_keeps_shared_tools_and_direct_sampler_requirements():
    """A wheel consumer can require current JAX without selecting Bayeux."""
    manifest = Path(__file__).resolve().parents[2] / "pyproject.toml"
    extras = tomllib.loads(manifest.read_text(encoding="utf-8"))["project"][
        "optional-dependencies"
    ]
    legacy = set(extras["backends"])
    direct = set(extras["direct-backends"])
    sampler = set(extras["numpyro"])
    assert legacy - direct == {"bayeux-ml>=0.0.1", "jax>=0.4.38,<0.5"}
    assert direct - legacy == sampler
    assert len(direct) == len(extras["direct-backends"])
    # A cold import with the workspace's older Torch cannot catch a wheel
    # resolving to 2.16, where Pyro's torch.jit.script lookup fails.
    assert {"torch>=1.9.0,<2.16", "pyro-ppl>=1.7.0"} <= legacy & direct


@pytest.mark.parametrize("surface", ["generative", "integration_hub"])
def test_real_numpyro_nuts_matches_scalar_gaussian_target(surface):
    import jax.numpy as jnp

    def density(x):
        return -0.5 * jnp.sum(((x - 1.5) / 0.7) ** 2)

    point = {"x": jnp.array([1.5])}
    if surface == "generative":
        result = GenerativeModel(
            "categorical", {"state_dim": 2, "random_seed": 7}
        ).integrate_bayeux(density, point, backend="bayeux", n_samples=100, warmup=100)
    else:
        result = ModernToolsIntegration({"random_seed": 7}).create_bayeux_model(
            lambda parameters: density(parameters["x"]),
            point,
            n_samples=100,
            warmup=100,
        )
    samples = np.asarray(result["posterior_samples"]["x"])
    assert samples.shape == (1, 100, 1)
    assert np.all(np.isfinite(samples))
    assert samples.mean() == pytest.approx(1.5, abs=0.35)
    assert samples.var() == pytest.approx(0.49, abs=0.30)
    assert result["backend"] == "bayeux"
    if surface == "integration_hub":
        assert result["tool"] == "bayeux"
    assert result["diagnostics"] == {"sampler": "numpyro_nuts", "chains": 1}
    assert result["log_marginal_likelihood"] is None
    assert "effective_sample_size" not in result["diagnostics"]
    np.testing.assert_array_equal(point["x"], [1.5])


def test_cold_numpyro_backend_through_both_public_surfaces(tmp_path):
    """A new process recompiles dependencies under strict warning handling."""
    code = dedent(
        """
        import json,sys,warnings
        import numpy as np
        import jax.numpy as jnp
        from geo_infer_act.core.generative_model import GenerativeModel
        from geo_infer_act.utils.integration import ModernToolsIntegration
        assert not any(name in sys.modules for name in ('bayeux','blackjax','jaxopt'))
        def density(x): return -.5*jnp.sum(((x-1.5)/.7)**2)
        results = []
        for surface in ('generative','integration_hub'):
            before = list(warnings.filters)
            point = {'x':jnp.array([1.5])}
            if surface == 'generative':
                result = GenerativeModel('categorical', {'state_dim':2,'random_seed':7}).integrate_bayeux(density,point,backend='bayeux',n_samples=100,warmup=100)
            else:
                result = ModernToolsIntegration({'random_seed':7}).create_bayeux_model(lambda parameters:density(parameters['x']),point,n_samples=100,warmup=100)
            samples = np.asarray(result['posterior_samples']['x']).reshape(-1)
            assert samples.size == 100 and np.isfinite(samples).all()
            np.testing.assert_allclose(samples.mean(),1.5,atol=.2,rtol=0)
            np.testing.assert_allclose(samples.var(),.49,atol=.2,rtol=0)
            np.testing.assert_array_equal(point['x'],[1.5])
            assert result['backend'] == 'bayeux'
            assert result['diagnostics'] == {'sampler':'numpyro_nuts','chains':1}
            assert result['log_marginal_likelihood'] is None
            assert warnings.filters == before
            results.append({'surface':surface,'mean':float(samples.mean()),'variance':float(samples.var()),'draws':samples.size})
        print(json.dumps(results))
        """
    )
    environment = os.environ.copy()
    for name in ("PYTHONPATH", "PYTHONHOME"):
        environment.pop(name, None)
    # ArviZ 0.23 records its migration advisory in the user's cache once
    # per day. A fresh bytecode prefix alone cannot reproduce a first import.
    environment["HOME"] = environment["USERPROFILE"] = str(tmp_path)
    environment["XDG_CACHE_HOME"] = environment["LOCALAPPDATA"] = str(
        tmp_path / "cache"
    )
    environment["MPLCONFIGDIR"] = str(tmp_path / "mpl")
    # Also recompile the dependency sources without saving bytecode.
    environment["PYTHONPYCACHEPREFIX"] = str(tmp_path / "fresh-bytecode-prefix")
    environment["PYTHONDONTWRITEBYTECODE"] = "1"
    result = run_process(
        [sys.executable, "-W", "error", "-c", code],
        env=environment,
        cwd=tmp_path,
        timeout=180,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    observed = json.loads(result.stdout)
    assert [row["surface"] for row in observed] == ["generative", "integration_hub"]
    assert all(row["draws"] == 100 for row in observed)


def test_direct_numpyro_nuts_matches_correlated_gaussian_target():
    """Check joint moments and coordinates on an unconstrained two-site posterior."""
    import jax.numpy as jnp

    def density(x, y):
        return -0.5 * (x**2 + ((y - 1.5 - 0.6 * x) / 0.8) ** 2)

    model = GenerativeModel("categorical", {"state_dim": 2, "random_seed": 7})
    point = {"x": np.array(0.0), "y": np.array(1.5)}
    result = model.integrate_bayeux(
        density, point, backend="numpyro", n_samples=800, warmup=250
    )
    assert result["backend"] == "numpyro"
    posterior = result["posterior_samples"]
    assert set(posterior) == set(point)
    assert np.shape(posterior["x"]) == np.shape(posterior["y"]) == (800,)
    samples = np.stack([posterior["x"], posterior["y"]])
    np.testing.assert_allclose(samples.mean(axis=1), [0, 1.5], atol=0.18, rtol=0)
    np.testing.assert_allclose(np.cov(samples), [[1, 0.6], [0.6, 1]], atol=0.2, rtol=0)
    np.testing.assert_array_equal([point["x"], point["y"]], [0.0, 1.5])
    assert result["log_marginal_likelihood"] is None
    assert result["diagnostics"] == {
        "sampler": "numpyro_nuts",
        "chains": 1,
        "divergences": 0,
    }

    with pytest.raises(ValueError, match="transform_fn requires"):
        model.integrate_bayeux(
            density, point, backend="numpyro", transform_fn=lambda values: values
        )
    # A finite density alone is insufficient when the starting gradient diverges.
    with pytest.raises(ValueError, match="gradient"):
        model.integrate_bayeux(
            lambda x: -jnp.sqrt(x), {"x": np.array(0.0)}, backend="numpyro"
        )
    with pytest.raises(ValueError, match="finite"):
        model.integrate_bayeux(
            lambda x: jnp.log(x), {"x": np.array(-1.0)}, backend="numpyro"
        )

    for invalid in (np.array([]), np.array([1 + 2j])):
        with pytest.raises(ValueError, match="nonempty real"):
            model.integrate_bayeux(
                lambda x: -jnp.sum(x**2), {"x": invalid}, backend="numpyro"
            )


@pytest.mark.parametrize("surface", ["integration_hub", "mapping"])
def test_direct_numpyro_mapping_preserves_parameters_and_diagnostics(surface):
    """Both mapping APIs must select direct NUTS and keep the caller's point."""
    import jax.numpy as jnp

    config = {"random_seed": 7}
    point = {"x": np.array([1.5])}

    def density(parameters):
        return -0.5 * jnp.sum(((parameters["x"] - 1.5) / 0.7) ** 2)

    options = {"backend": "numpyro", "n_samples": 200, "warmup": 100}
    if surface == "integration_hub":
        hub = ModernToolsIntegration(config)
        result = hub.create_bayeux_model(density, point, **options)
        assert hub.available_tools["numpyro"]
    else:
        result = integrate_bayeux(
            config, {"log_density": density, "test_point": point, **options}
        )
    assert result["backend"] == result["tool"] == "numpyro"
    assert result["diagnostics"] == {
        "sampler": "numpyro_nuts",
        "chains": 1,
        "divergences": 0,
    }
    assert result["log_marginal_likelihood"] is None
    samples = result["posterior_samples"]["x"]
    assert samples.shape == (200, 1)
    assert samples.mean() == pytest.approx(1.5, abs=0.25)
    assert samples.var() == pytest.approx(0.49, abs=0.20)
    np.testing.assert_array_equal(point["x"], [1.5])


def test_direct_numpyro_mapping_rejects_incompatible_requests_before_source():
    """No route may execute a density or transform for an invalid backend."""
    params = {"log_density": "unused", "test_point": {"x": [0]}}
    with pytest.raises(ValueError, match="backend must be"):
        integrate_bayeux({}, {**params, "backend": "unknown"})
    with pytest.raises(ValueError, match="transform_fn requires"):
        integrate_bayeux({}, {**params, "backend": "numpyro", "transform_fn": "unused"})
    with pytest.raises(RuntimeError, match="allow_dynamic_code"):
        integrate_bayeux({}, {**params, "backend": "numpyro"})


def test_bayeux_preserves_scalar_and_vector_coordinates_in_one_chain():
    """A chain axis belongs in the results, never in the caller's log density."""
    import jax.numpy as jnp

    point = {"x": np.array(0.0), "offsets": np.array([1.0, -1.0])}
    before = {k: v.copy() for k, v in point.items()}

    def density(x, offsets):
        assert x.shape == ()
        assert offsets.shape == (2,)
        return -0.5 * (x**2 + jnp.sum((offsets - jnp.array([1.0, -1.0])) ** 2))

    model = GenerativeModel("categorical", {"state_dim": 2, "random_seed": 41})
    result = model.integrate_bayeux(
        density, point, backend="bayeux", n_samples=500, warmup=250
    )
    assert result["backend"] == "bayeux"
    for key, expected in before.items():
        samples = result["posterior_samples"][key]
        assert samples.shape == (1, 500, *expected.shape)
        assert np.isfinite(samples).all()
        np.testing.assert_allclose(
            samples.mean(axis=(0, 1)), expected, atol=0.22, rtol=0
        )
        np.testing.assert_allclose(
            samples.var(axis=(0, 1)), np.ones_like(expected), atol=0.3, rtol=0
        )
        np.testing.assert_array_equal(point[key], expected)
