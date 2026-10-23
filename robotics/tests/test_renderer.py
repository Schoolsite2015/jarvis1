"""Unit tests for OffscreenRenderer and PNG encoding."""

import unittest

import numpy as np

from robotics.simulation.engine import SimulationEngine
from robotics.simulation.renderer import OffscreenRenderer, encode_rgb_to_png


class TestRenderer(unittest.TestCase):
    def setUp(self) -> None:
        self.sim = SimulationEngine("test_humanoid")
        self.renderer = OffscreenRenderer(self.sim.model, width=320, height=240)

    def tearDown(self) -> None:
        self.renderer.close()

    def test_render_rgb_shape_and_dtype(self) -> None:
        rgb = self.renderer.render_rgb(self.sim.data)
        self.assertIsInstance(rgb, np.ndarray)
        self.assertEqual(rgb.shape, (240, 320, 3))
        self.assertEqual(rgb.dtype, np.uint8)

    def test_render_png_bytes(self) -> None:
        png_bytes = self.renderer.render_png_bytes(self.sim.data)
        self.assertIsInstance(png_bytes, bytes)
        self.assertGreater(len(png_bytes), 100)
        # Check standard PNG magic signature: \x89PNG\r\n\x1a\n
        self.assertTrue(png_bytes.startswith(b"\x89PNG\r\n\x1a\n"))

    def test_render_base64_data_url(self) -> None:
        data_url = self.renderer.render_base64_data_url(self.sim.data)
        self.assertIsInstance(data_url, str)
        self.assertTrue(data_url.startswith("data:image/png;base64,"))
        self.assertGreater(len(data_url), 100)

    def test_encode_rgb_to_png_standalone(self) -> None:
        dummy_rgb = bytes([128, 64, 32] * (50 * 50))
        png = encode_rgb_to_png(50, 50, dummy_rgb)
        self.assertTrue(png.startswith(b"\x89PNG\r\n\x1a\n"))


if __name__ == "__main__":
    unittest.main()
