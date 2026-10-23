"""Unit and integration tests for G1Env."""

import unittest

import mujoco
import numpy as np
from gymnasium.utils.env_checker import check_env

from robotics.envs.g1_env import G1Env


class TestG1Env(unittest.TestCase):
    def setUp(self) -> None:
        self.env = G1Env()

    def tearDown(self) -> None:
        self.env.close()

    def test_spaces_and_shapes(self) -> None:
        self.assertEqual(self.env.action_space.shape, (12,))
        self.assertEqual(self.env.observation_space.shape, (45,))
        self.assertEqual(self.env.action_space.low[0], -1.0)
        self.assertEqual(self.env.action_space.high[0], 1.0)

    def test_reset_and_initial_observation(self) -> None:
        obs, info = self.env.reset(seed=42)
        self.assertEqual(obs.shape, (45,))
        self.assertFalse(np.isnan(obs).any())
        self.assertFalse(np.isinf(obs).any())
        self.assertTrue(info["is_upright"])
        self.assertFalse(info["has_fallen"])
        self.assertAlmostEqual(info["pelvis_height"], 0.79, delta=0.05)

    def test_step_pd_hold(self) -> None:
        self.env.reset(seed=42)
        zero_action = np.zeros(12, dtype=np.float32)
        obs, reward, terminated, truncated, info = self.env.step(zero_action)

        self.assertEqual(obs.shape, (45,))
        self.assertIsInstance(reward, float)
        self.assertFalse(terminated)
        self.assertFalse(truncated)
        self.assertIn("reward_components", info)
        self.assertGreater(reward, 0.0)

    def test_seed_determinism(self) -> None:
        env1 = G1Env()
        env2 = G1Env()
        try:
            obs1, _ = env1.reset(seed=123)
            obs2, _ = env2.reset(seed=123)
            np.testing.assert_allclose(obs1, obs2, atol=1e-5)

            action = np.array([0.1, -0.1] * 6, dtype=np.float32)
            next_obs1, r1, _, _, _ = env1.step(action)
            next_obs2, r2, _, _, _ = env2.step(action)
            np.testing.assert_allclose(next_obs1, next_obs2, atol=1e-5)
            self.assertAlmostEqual(r1, r2, places=5)
        finally:
            env1.close()
            env2.close()

    def test_reward_components_logged(self) -> None:
        self.env.reset(seed=42)
        _, _, _, _, info = self.env.step(np.zeros(12))
        components = info["reward_components"]
        expected_keys = [
            "tracking_lin_vel",
            "tracking_ang_vel",
            "upright_orientation",
            "base_height",
            "action_rate",
            "torque_effort",
            "joint_limits",
            "foot_slip",
            "feet_air_time",
            "termination_penalty",
        ]
        for k in expected_keys:
            self.assertIn(k, components)

    def test_action_clipping_logged(self) -> None:
        self.env.reset(seed=42)
        # Action beyond [-1, 1]
        extreme_action = np.ones(12, dtype=np.float32) * 5.0
        _, _, _, _, info = self.env.step(extreme_action)
        self.assertEqual(info["clipped_actions"], 12)

    def test_push_impulse_application(self) -> None:
        self.env.reset(seed=42)
        self.env.apply_push_impulse(delta_v_m_s=1.0, direction_rad=0.0)
        self.assertEqual(self.env._push_force_steps_remaining, 2)
        self.env.step(np.zeros(12))
        self.assertEqual(self.env._push_force_steps_remaining, 1)

    def test_100_step_stability_no_nans(self) -> None:
        self.env.reset(seed=42)
        action = np.zeros(12, dtype=np.float32)
        for _ in range(100):
            obs, reward, terminated, _truncated, _ = self.env.step(action)
            self.assertFalse(np.isnan(obs).any())
            self.assertFalse(np.isinf(obs).any())
            self.assertFalse(np.isnan(reward))
            if terminated:
                break

    def test_termination_on_fall(self) -> None:
        self.env.reset(seed=42)
        # Drop robot by manually lowering pelvis below fall threshold
        self.env.data.qpos[2] = 0.3  # 0.3m < 0.45m threshold
        mujoco.mj_forward(self.env.model, self.env.data)
        _, _, terminated, _, info = self.env.step(np.zeros(12))
        self.assertTrue(terminated)
        self.assertTrue(info["has_fallen"])
        self.assertLess(info["reward_components"]["termination_penalty"], 0.0)

    def test_gymnasium_env_checker(self) -> None:
        # Run standard Gymnasium env validator
        check_env(self.env.unwrapped)


if __name__ == "__main__":
    unittest.main()
