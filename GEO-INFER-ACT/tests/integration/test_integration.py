import unittest
from geo_infer_act.utils.integration import ModernToolsIntegration


class TestModernToolsIntegration(unittest.TestCase):
    """Tests for ModernToolsIntegration."""

    def setUp(self):
        """Set up test fixtures."""
        self.integration = ModernToolsIntegration()

    def test_check_available_tools(self):
        """Test checking available tools."""
        tools = self.integration._check_available_tools()
        self.assertIsInstance(tools, dict)
        self.assertIn("pymdp", tools)  # Assume at least one is checked

    # Add conditional tests for each integration method
    def test_create_pymdp_agent(self):
        """Test pymdp integration if available."""
        if self.integration.available_tools.get("pymdp", False):
            try:
                from pymdp.agent import Agent  # Correct import

                self.assertIsNotNone(Agent)
            except ImportError as e:
                self.fail(f"pymdp import failed: {e}")
        else:
            self.fail("pymdp is required by the declared ACT test dependencies")

    def test_create_pymc_model_samples_with_pymcs_own_nuts(self):
        """PyMC 6 picks nutpie when installed; the integration keeps PyMC NUTS."""
        import numpy as np

        integration = ModernToolsIntegration(
            {"allow_dynamic_code": True, "random_seed": 5}
        )
        if not integration.available_tools.get("pymc", False):
            self.fail("pymc is required by the declared ACT backends extra")
        source = (
            "with pm.Model() as model:\n"
            "    mu = pm.Normal('mu', 0.0, 10.0)\n"
            "    pm.Normal('y', mu, 1.0, observed=data['y'])\n"
        )
        observed = np.array([0.9, 1.1, 1.0, 0.8, 1.2])
        result = integration.create_pymc_model(source, {"y": observed})

        self.assertEqual(result["status"], "success", result.get("message"))
        posterior = result["trace"].posterior
        self.assertEqual(posterior.attrs["inference_library"], "pymc")
        self.assertEqual(dict(posterior["mu"].sizes), {"chain": 4, "draw": 1000})
        # The N(0, 10) prior is negligible: the conjugate posterior mean is
        # 5 * 1.0 / (5 + 0.01), within 0.002 of the sample mean.
        self.assertAlmostEqual(
            float(result["summary"].loc["mu", "mean"]), observed.mean(), delta=0.1
        )

    # Similar for other tools like rxinfer, bayeux, etc.


if __name__ == "__main__":
    unittest.main()
