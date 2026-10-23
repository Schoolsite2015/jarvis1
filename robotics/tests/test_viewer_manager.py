"""Unit tests for ViewerManager state controls."""

import unittest

from robotics.simulation.viewer_manager import ViewerManager


class TestViewerManager(unittest.TestCase):
    def setUp(self) -> None:
        self.mgr = ViewerManager()

    def tearDown(self) -> None:
        self.mgr.close()

    def test_initial_state_not_running(self) -> None:
        self.assertFalse(self.mgr.is_running)
        self.assertFalse(self.mgr.is_paused)

    def test_pause_toggle(self) -> None:
        self.assertFalse(self.mgr.is_paused)
        self.assertTrue(self.mgr.toggle_pause())
        self.assertTrue(self.mgr.is_paused)
        self.assertFalse(self.mgr.toggle_pause())
        self.assertFalse(self.mgr.is_paused)

    def test_set_paused(self) -> None:
        self.mgr.set_paused(True)
        self.assertTrue(self.mgr.is_paused)
        self.mgr.set_paused(False)
        self.assertFalse(self.mgr.is_paused)

    def test_close_when_not_running_is_safe(self) -> None:
        # Should not raise exception
        self.mgr.close()
        self.assertFalse(self.mgr.is_running)


if __name__ == "__main__":
    unittest.main()
