"""Unit tests for ModelInspector."""

import unittest

from robotics.models.inspector import ModelInspectionReport, ModelInspector
from robotics.models.loader import ModelLoader


class TestModelInspector(unittest.TestCase):
    def setUp(self) -> None:
        self.loader = ModelLoader()

    def test_inspect_humanoid(self) -> None:
        model, info = self.loader.load("humanoid")
        report = ModelInspector.inspect(model, source_path=str(info.file_path))

        self.assertIsInstance(report, ModelInspectionReport)
        self.assertEqual(report.nu_actuators, 17)
        self.assertEqual(report.body_count, 14)
        self.assertEqual(report.joint_count, 18)
        self.assertGreater(report.total_mass_kg, 10.0)
        self.assertAlmostEqual(report.timestep_s, 0.003, places=4)
        self.assertEqual(len(report.gravity), 3)

        # Check joints
        joint_names = [j.name for j in report.joints]
        self.assertIn("root", joint_names)
        self.assertIn("abdomen_z", joint_names)
        self.assertIn("right_knee", joint_names)
        self.assertIn("left_knee", joint_names)

        # Check humanoid validation
        self.assertTrue(report.is_valid_humanoid)

        # Check dictionary conversion
        d = report.to_dict()
        self.assertEqual(d["nu_actuators"], 17)
        self.assertEqual(len(d["bodies"]), 14)

        # Check summary text
        summary = report.summary_text()
        self.assertIn("Model Inspection", summary)
        self.assertIn("17 actuators", summary)

    def test_inspect_test_humanoid(self) -> None:
        model, info = self.loader.load("test_humanoid")
        report = ModelInspector.inspect(model, source_path=str(info.file_path))

        self.assertEqual(report.nu_actuators, 6)
        self.assertTrue(report.is_valid_humanoid)
        self.assertAlmostEqual(report.gravity[2], -9.81, places=2)

    def test_inspect_anchored_model_generates_warning(self) -> None:
        xml = """
        <mujoco model="pendulum">
          <worldbody>
            <body name="arm" pos="0 0 1">
              <joint name="hinge" type="hinge" axis="1 0 0"/>
              <geom type="capsule" fromto="0 0 0 0 0 -0.5" size="0.05" mass="1"/>
            </body>
          </worldbody>
        </mujoco>
        """
        model, _ = self.loader.load_from_xml_string(xml)
        report = ModelInspector.inspect(model)
        self.assertFalse(report.is_valid_humanoid)
        self.assertTrue(any("root freejoint" in w for w in report.compatibility_warnings))


if __name__ == "__main__":
    unittest.main()
