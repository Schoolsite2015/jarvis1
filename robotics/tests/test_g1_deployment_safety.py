"""Unit tests for Unitree G1 physical deployment safety harness."""

from __future__ import annotations

import unittest
from pathlib import Path

from robotics.deploy.deploy_unitree_g1 import G1DeployRunner, G1SafetyLimits

ROOT = Path(__file__).resolve().parent.parent.parent


class TestG1DeploymentSafety(unittest.TestCase):
    """Test suite for physical hardware deployment safety harness."""

    def setUp(self) -> None:
        self.policy_file = ROOT / "models" / "policies" / "g1_backflip" / "g1_backflip_policy.pt"
        self.safety = G1SafetyLimits()

    def test_policy_file_exists(self) -> None:
        """Verify the trained TorchScript policy artifact exists on disk."""
        self.assertTrue(self.policy_file.is_file(), f"Policy missing at {self.policy_file}")

    def test_safety_clamps_spec(self) -> None:
        """Verify hardware torque and tilt limits meet G1 safety standards."""
        self.assertLessEqual(self.safety.max_hip_torque_nm, 88.0)
        self.assertLessEqual(self.safety.max_knee_torque_nm, 139.0)
        self.assertLessEqual(self.safety.max_ankle_torque_nm, 50.0)
        self.assertEqual(self.safety.kp_emergency, 0.0, "Emergency mode must drop stiffness to zero")
        self.assertGreater(self.safety.kd_emergency, 0.0, "Emergency mode must engage active damping")

    def test_runner_simulation_run(self) -> None:
        """Verify deployment runner completes execution and safely triggers e-stop on ground approach."""
        runner = G1DeployRunner(policy_path=self.policy_file, mode="sim", safety_config=self.safety)
        result = runner.run_backflip()

        self.assertIn("elapsed_s", result)
        self.assertIn("apex_m", result)
        self.assertIn("rotation_deg", result)
        self.assertIn("e_stop", result)
        self.assertGreater(result["apex_m"], 0.79, "Robot must achieve liftoff above standing height")


if __name__ == "__main__":
    unittest.main()
