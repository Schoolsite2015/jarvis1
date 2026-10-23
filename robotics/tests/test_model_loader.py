"""Unit tests for ModelLoader and model discovery."""

import unittest

import mujoco

from robotics.models.loader import (
    ModelLoader,
    ModelNotFoundError,
    ModelParseError,
)


class TestModelLoader(unittest.TestCase):
    def setUp(self) -> None:
        self.loader = ModelLoader()

    def test_list_presets(self) -> None:
        presets = self.loader.list_presets()
        names = [p.name for p in presets]
        self.assertIn("humanoid", names)
        self.assertIn("test_humanoid", names)

    def test_load_preset_humanoid(self) -> None:
        model, info = self.loader.load("humanoid")
        self.assertIsInstance(model, mujoco.MjModel)
        self.assertEqual(info.name, "humanoid")
        self.assertEqual(model.nu, 17)
        self.assertEqual(model.nbody, 14)
        self.assertEqual(model.njnt, 18)
        self.assertGreater(model.opt.timestep, 0.0)

    def test_load_preset_test_humanoid(self) -> None:
        model, info = self.loader.load("test_humanoid")
        self.assertIsInstance(model, mujoco.MjModel)
        self.assertEqual(info.name, "test_humanoid")
        self.assertEqual(model.nu, 6)
        self.assertGreater(model.nbody, 5)

    def test_load_nonexistent_model_raises_not_found(self) -> None:
        with self.assertRaises(ModelNotFoundError) as ctx:
            self.loader.load("definitely_non_existent_robot_xyz")
        self.assertIn("not found", str(ctx.exception))

    def test_load_malformed_xml_raises_parse_error(self) -> None:
        malformed_xml = "<mujoco><worldbody><body name='broken'><joint"
        with self.assertRaises(ModelParseError):
            self.loader.load_from_xml_string(malformed_xml)

    def test_load_from_xml_string_valid(self) -> None:
        valid_xml = """
        <mujoco model="minimal">
          <worldbody>
            <geom name="floor" type="plane" size="1 1 0.1"/>
            <body name="ball" pos="0 0 1">
              <joint type="free"/>
              <geom type="sphere" size="0.1" mass="1"/>
            </body>
          </worldbody>
        </mujoco>
        """
        model, info = self.loader.load_from_xml_string(valid_xml, name="minimal_test")
        self.assertEqual(info.name, "minimal_test")
        self.assertEqual(model.nbody, 2)
        self.assertEqual(model.njnt, 1)


if __name__ == "__main__":
    unittest.main()
