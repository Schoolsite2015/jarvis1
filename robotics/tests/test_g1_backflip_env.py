"""Unit tests for G1BackflipEnv acrobatic environment."""

from __future__ import annotations

import unittest
import numpy as np

from robotics.envs.g1_backflip_env import G1BackflipEnv, G1BackflipConfig


class TestG1BackflipEnv(unittest.TestCase):
    """Test suite for G1 Backflip Gymnasium environment."""

    def setUp(self) -> None:
        self.config = G1BackflipConfig()
        self.env = G1BackflipEnv(config=self.config)

    def test_spaces(self) -> None:
        """Verify action and observation dimensions."""
        self.assertEqual(self.env.action_space.shape, (14,))
        self.assertEqual(self.env.observation_space.shape, (55,))

    def test_reset(self) -> None:
        """Verify reset returns valid observation and info dict."""
        obs, info = self.env.reset(seed=42)
        self.assertEqual(obs.shape, (55,))
        self.assertFalse(np.isnan(obs).any())
        self.assertFalse(np.isinf(obs).any())
        self.assertEqual(info["phase"], "STAND")
        self.assertAlmostEqual(info["total_pitch_deg"], 0.0, places=1)

    def test_trajectory_progression(self) -> None:
        """Verify phase progression over full episode rollout."""
        obs, _ = self.env.reset(seed=123)
        phases_visited = set()

        for _ in range(self.env.max_steps):
            action = np.zeros(14, dtype=np.float32)
            obs, reward, terminated, truncated, info = self.env.step(action)
            phases_visited.add(info["phase"])

            self.assertFalse(np.isnan(obs).any(), "Observation contained NaNs")
            self.assertFalse(np.isnan(reward), "Reward was NaN")

            if terminated or truncated:
                break

        # Confirm all 4 backflip phases were engaged
        self.assertIn("STAND", phases_visited)
        self.assertIn("CROUCH", phases_visited)
        self.assertIn("EXPLOSIVE_JUMP", phases_visited)
        self.assertIn("AERIAL_TUCK", phases_visited)
        self.assertIn("LANDING", phases_visited)

    def test_action_bounds_clipping(self) -> None:
        """Verify out-of-bounds actions do not crash or produce invalid joint angles."""
        self.env.reset(seed=99)
        extreme_action = np.ones(14, dtype=np.float32) * 5.0
        obs, reward, _, _, _ = self.env.step(extreme_action)
        self.assertEqual(obs.shape, (55,))
        self.assertFalse(np.isnan(reward))


if __name__ == "__main__":
    unittest.main()
