"""Unit tests for SimulationEngine and physics stepping."""

import unittest

import numpy as np

from robotics.simulation.engine import SimulationEngine, SimulationState, quat_to_euler


class TestSimulationEngine(unittest.TestCase):
    def setUp(self) -> None:
        self.sim = SimulationEngine("test_humanoid")

    def test_default_model_is_unitree_g1(self) -> None:
        default_engine = SimulationEngine()
        self.assertTrue("g1" in default_engine.model_info.name.lower() or "unitree_g1" in str(default_engine.model_info.file_path).lower())
        self.assertEqual(default_engine.model.nu, 29)
        self.assertEqual(default_engine.model.nq, 36)

    def test_initial_state_upright(self) -> None:
        state = self.sim.get_state()
        self.assertIsInstance(state, SimulationState)
        self.assertEqual(state.step_count, 0)
        self.assertAlmostEqual(state.sim_time_s, 0.0, places=4)
        self.assertGreater(state.torso_pos[2], 0.8)
        self.assertTrue(state.is_upright)
        self.assertFalse(state.has_fallen)

    def test_step_advances_simulation(self) -> None:
        initial_time = self.sim.get_state().sim_time_s
        new_state = self.sim.step()
        self.assertEqual(new_state.step_count, 1)
        self.assertGreater(new_state.sim_time_s, initial_time)

    def test_step_n_advances_multiple_steps(self) -> None:
        state = self.sim.step_n(20)
        self.assertEqual(state.step_count, 20)
        self.assertAlmostEqual(state.sim_time_s, 20 * self.sim.model.opt.timestep, places=4)

    def test_action_application_and_clamping(self) -> None:
        nu = self.sim.model.nu
        action = np.ones(nu) * 5.0  # Beyond ctrlrange [-1, 1]
        state = self.sim.step(action)
        self.assertEqual(len(state.ctrl), nu)
        # Clamped to range
        for c in state.ctrl:
            self.assertLessEqual(c, 1.0)
            self.assertGreaterEqual(c, -1.0)

    def test_invalid_action_dimension_raises_error(self) -> None:
        with self.assertRaises(ValueError):
            self.sim.step(np.zeros(999))

    def test_reset_restores_initial_state(self) -> None:
        self.sim.step_n(50)
        self.assertGreater(self.sim.step_count, 0)
        state = self.sim.reset()
        self.assertEqual(state.step_count, 0)
        self.assertAlmostEqual(state.sim_time_s, 0.0)

    def test_apply_perturbation(self) -> None:
        # Apply forward force to torso
        self.sim.apply_perturbation(force_vector=[200.0, 0.0, 0.0], duration_steps=5)
        state_after_kick = self.sim.step()
        # Verify torso acquired linear velocity or displacement
        self.assertGreater(abs(state_after_kick.torso_linvel[0]), 0.0)

    def test_fall_detection_under_gravity_without_control(self) -> None:
        # Free-standing humanoid with zero control will eventually fall under gravity
        sim = SimulationEngine("humanoid", fall_height_threshold=0.9, max_tilt_deg=35.0)
        fell = False
        for _ in range(500):
            state = sim.step()
            if state.has_fallen:
                fell = True
                break
        self.assertTrue(fell, "Uncontrolled humanoid should fall under gravity.")

    def test_quat_to_euler_identity(self) -> None:
        quat_identity = np.array([1.0, 0.0, 0.0, 0.0])
        roll, pitch, yaw = quat_to_euler(quat_identity)
        self.assertAlmostEqual(roll, 0.0)
        self.assertAlmostEqual(pitch, 0.0)
        self.assertAlmostEqual(yaw, 0.0)


if __name__ == "__main__":
    unittest.main()
