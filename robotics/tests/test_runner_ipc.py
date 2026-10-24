"""Regression tests for robotics runner IPC: stdin buffering and stderr draining."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import threading
import time
import unittest
from pathlib import Path


class TestRunnerIPC(unittest.TestCase):
    """Test suite ensuring runner IPC does not deadlock on read-ahead or stderr buffers."""

    def setUp(self) -> None:
        self.python_exe = Path(sys.executable)
        self.repo_root = Path(__file__).resolve().parent.parent.parent
        self.tracked_procs: list[subprocess.Popen[str]] = []

    def tearDown(self) -> None:
        for p in self.tracked_procs:
            if p.stdin and not p.stdin.closed:
                p.stdin.close()
            if p.stdout and not p.stdout.closed:
                p.stdout.close()
            if p.stderr and not p.stderr.closed:
                p.stderr.close()
            if p.poll() is None:
                p.terminate()
                try:
                    p.wait(timeout=2.0)
                except subprocess.TimeoutExpired:
                    p.kill()

    def test_single_short_command_replies_immediately(self) -> None:
        """Verify a single ~18-byte command gets an immediate reply without 8KB read-ahead buffering."""
        env = os.environ.copy()
        env["PYTHONPATH"] = str(self.repo_root)

        p: subprocess.Popen[str] = subprocess.Popen(
            [str(self.python_exe), "-u", "-m", "robotics.runner"],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            bufsize=1,
            cwd=str(self.repo_root),
            env=env,
        )
        self.tracked_procs.append(p)

        # Drain stderr in background to ensure clean test environment
        def _drain_stderr() -> None:
            if p.stderr:
                for _ in p.stderr:
                    pass

        t = threading.Thread(target=_drain_stderr, daemon=True)
        t.start()

        # Send a tiny command (only 17 bytes). If read-ahead buffering exists, this will hang.
        cmd = json.dumps({"cmd": "status"}) + "\n"
        assert p.stdin is not None
        assert p.stdout is not None

        start_time = time.perf_counter()
        p.stdin.write(cmd)
        p.stdin.flush()

        # Readline must complete in under 10.0 seconds (allowing for cold Python interpreter launch on Windows)
        reply_line = p.stdout.readline()
        elapsed = time.perf_counter() - start_time

        self.assertLess(elapsed, 10.0, f"Command took too long to return ({elapsed:.2f}s), possible read-ahead block.")
        self.assertTrue(reply_line, "Received empty response from worker.")

        data = json.loads(reply_line)
        self.assertEqual(data.get("status"), "ok")
        self.assertIn("mujoco_version", data)

    def test_sequential_commands_over_open_stdin(self) -> None:
        """Verify multiple commands can be issued sequentially without closing stdin."""
        env = os.environ.copy()
        env["PYTHONPATH"] = str(self.repo_root)

        p: subprocess.Popen[str] = subprocess.Popen(
            [str(self.python_exe), "-u", "-m", "robotics.runner"],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            bufsize=1,
            cwd=str(self.repo_root),
            env=env,
        )
        self.tracked_procs.append(p)

        def _drain_stderr() -> None:
            if p.stderr:
                for _ in p.stderr:
                    pass

        threading.Thread(target=_drain_stderr, daemon=True).start()

        assert p.stdin is not None
        assert p.stdout is not None

        commands = [
            {"cmd": "status"},
            {"cmd": "reset", "model_name": "humanoid"},
            {"cmd": "state"},
        ]

        for req in commands:
            p.stdin.write(json.dumps(req) + "\n")
            p.stdin.flush()
            line = p.stdout.readline()
            self.assertTrue(line, f"No reply for command: {req}")
            data = json.loads(line)
            self.assertEqual(data.get("status"), "ok")

    def test_stderr_pipe_draining_no_deadlock(self) -> None:
        """Verify that worker stderr output does not saturate pipe buffers and cause deadlocks."""
        env = os.environ.copy()
        env["PYTHONPATH"] = str(self.repo_root)

        p: subprocess.Popen[str] = subprocess.Popen(
            [str(self.python_exe), "-u", "-m", "robotics.runner"],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            bufsize=1,
            cwd=str(self.repo_root),
            env=env,
        )
        self.tracked_procs.append(p)

        stderr_lines: list[str] = []

        def _drain() -> None:
            if p.stderr:
                stderr_lines.extend(p.stderr)

        drain_thread = threading.Thread(target=_drain, daemon=True)
        drain_thread.start()

        assert p.stdin is not None
        assert p.stdout is not None

        # Issue command and verify response arrives safely
        p.stdin.write(json.dumps({"cmd": "list_models"}) + "\n")
        p.stdin.flush()
        line = p.stdout.readline()
        self.assertTrue(line)
        data = json.loads(line)
        self.assertEqual(data.get("status"), "ok")
        self.assertGreaterEqual(len(data.get("models", [])), 1)


if __name__ == "__main__":
    unittest.main()
