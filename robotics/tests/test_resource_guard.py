"""Unit tests for ResourceGuard safety rules."""

import tempfile
import unittest
from pathlib import Path

from robotics.guards.resource_guard import ResourceGuard, ResourceLimits


class TestResourceGuard(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.limits = ResourceLimits(
            min_reserved_cores=2,
            min_free_ram_gb=1.5,
            max_data_dir_gb=0.001,  # 1 MB for testing
            min_free_disk_gb=5.0,
            data_dir=Path(self.temp_dir.name) / "robotics_data",
        )
        self.guard = ResourceGuard(self.limits)

    def tearDown(self) -> None:
        self.temp_dir.cleanup()

    def test_core_reservation(self) -> None:
        max_workers = self.guard.get_max_allowed_workers()
        import os

        total_cores = os.cpu_count() or 4
        self.assertEqual(max_workers, max(1, total_cores - 2))

    def test_onedrive_path_rejection(self) -> None:
        fake_onedrive = Path(r"C:\Users\pc\OneDrive\Desktop\robotics_data")
        limits = ResourceLimits(data_dir=fake_onedrive)
        with self.assertRaises(PermissionError) as ctx:
            ResourceGuard(limits)
        self.assertIn("OneDrive", str(ctx.exception))

    def test_ram_budget_approval(self) -> None:
        # Normal free memory (simulate 5.0 GB)
        ok, safe_count, _reason = self.guard.validate_ram_budget(4, mock_free_ram_gb=5.0)
        self.assertTrue(ok)
        self.assertGreaterEqual(safe_count, 1)
        self.assertLessEqual(safe_count, 4)

    def test_ram_budget_refusal_when_critically_low(self) -> None:
        # Simulate 0.8 GB free memory (< 1.5 GB limit)
        ok, count, reason = self.guard.validate_ram_budget(4, mock_free_ram_gb=0.8)
        self.assertFalse(ok)
        self.assertEqual(count, 0)
        self.assertIn("Refusal", reason)

    def test_worker_priority_demotion(self) -> None:
        success = ResourceGuard.set_worker_priority()
        self.assertTrue(success)

    def test_disk_space_check(self) -> None:
        _ok, free_gb, _msg = self.guard.check_disk_space()
        self.assertGreater(free_gb, 0.0)

    def test_enforce_data_retention_pruning(self) -> None:
        # Create dummy checkpoint files
        data_dir = self.limits.data_dir
        (data_dir / "ckpt_old_1.zip").write_bytes(b"0" * 600_000)
        (data_dir / "ckpt_old_2.zip").write_bytes(b"0" * 600_000)
        (data_dir / "ckpt_best.zip").write_bytes(b"0" * 300_000)

        # Total size is ~1.5 MB (> 1 MB cap)
        res = self.guard.enforce_data_retention(max_checkpoints_to_keep=2)
        self.assertGreater(res["deleted_count"], 0)
        # Verify 'best' was preserved
        self.assertTrue((data_dir / "ckpt_best.zip").exists())


if __name__ == "__main__":
    unittest.main()
