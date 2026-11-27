"""Offline checks of the retired launcher and program stand-ins (run by docker_unittest.py in Linux)."""

import subprocess
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent


class RetiredStandIns(unittest.TestCase):
    def run_cmd(self, *argv: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(list(argv), capture_output=True, text=True, timeout=30, check=False)

    def test_start_venues_starts_nothing_and_exits_zero(self) -> None:
        self.assertEqual(self.run_cmd("sh", "-n", str(HERE / "start-venues.sh")).returncode, 0)
        done = self.run_cmd("sh", str(HERE / "start-venues.sh"))
        self.assertEqual(done.returncode, 0)
        self.assertIn("retired", done.stdout)
        text = (HERE / "start-venues.sh").read_text(encoding="utf-8")
        for word in ("nohup", "setsid", "python", "loop"):
            self.assertNotIn(word, text)

    def test_restart_venues_refuses_with_exit_two(self) -> None:
        self.assertEqual(self.run_cmd("sh", "-n", str(HERE / "restart-venues.sh")).returncode, 0)
        done = self.run_cmd("sh", str(HERE / "restart-venues.sh"))
        self.assertEqual(done.returncode, 2)
        self.assertIn("reload venues", done.stderr)

    def test_program_stand_ins_compile_and_refuse_to_run(self) -> None:
        for name in ("archive-venues.py", "archive-mirror.py"):
            path = HERE / name
            compile(path.read_bytes(), str(path), "exec")
            done = self.run_cmd(sys.executable, "-I", str(path), "loop")
            self.assertNotEqual(done.returncode, 0, name)
            self.assertIn("retired", done.stderr, name)


if __name__ == "__main__":
    unittest.main()
