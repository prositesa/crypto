"""Three additional real runner controls, separate from the frozen 36-case suite."""

import hashlib
import importlib.util
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest

SOURCE = (
    Path(__file__).resolve().parent / "candidates-v6-startup/install_verified_dsh.py"
)
assert (
    hashlib.sha256(SOURCE.read_bytes()).hexdigest()
    == "c9e0322a28c4827987d5a4792cb5f749445eb03b02db4acc8de137dc35c6c7cd"
)
spec = importlib.util.spec_from_file_location("v6_extra_runner_controls", SOURCE)
m = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = m
spec.loader.exec_module(m)


@unittest.skipUnless(os.name == "posix", "real POSIX runner control")
class RunnerControls(unittest.TestCase):
    def invoke(self, code, timeout, rows):
        with tempfile.TemporaryDirectory() as tmp:
            return m.diagnostic_child_run(
                [sys.executable, "-I", "-S", "-c", code],
                cwd=Path(tmp),
                env={"PATH": "/usr/bin:/bin"},
                timeout=timeout,
                observations=rows,
            )

    def test_real_closed_pipes_wait_timeout_retains_wait_stage_and_reaps(self):
        with m.hard_deadline(3), self.assertRaises(subprocess.TimeoutExpired) as caught:
            self.invoke(
                "import os,time; os.close(1); os.close(2); time.sleep(10)", 0.8, []
            )
        data = caught.exception._dsh_child_diagnostic
        self.assertEqual(data["stage"], "wait")
        self.assertEqual(data["primary_error"], "TimeoutExpired")
        self.assertTrue(data["reaped"])
        self.assertEqual(data["stdout_bytes"], 0)
        self.assertEqual(data["stderr_bytes"], 0)

    def test_actual_outer_alarm_precedes_longer_child_deadline_and_reaps(self):
        started = time.monotonic()
        with self.assertRaises(m.DeadlineExpired) as caught:
            with m.hard_deadline(0.2):
                self.invoke("import time; time.sleep(10)", 1, [])
        data = caught.exception._dsh_child_diagnostic
        self.assertEqual(data["primary_error"], "DeadlineExpired")
        self.assertTrue(data["reaped"])
        self.assertLess(time.monotonic() - started, 1)

    def test_returning_leader_cleans_its_own_pipe_holding_descendant(self):
        code = "import os,time; pid=os.fork(); time.sleep(10) if pid==0 else os.write(1,str(pid).encode())"
        with m.hard_deadline(3):
            result = self.invoke(code, 1, [])
        self.assertEqual(result[0], 0)
        self.assertEqual(result[2], b"")
        pid = int(result[1])
        # This is the PID returned by our own fork, never discovery of other processes.
        path = Path("/proc") / str(pid) / "task" / str(pid) / "stat"
        try:
            raw = path.read_bytes()
        except FileNotFoundError:
            pass
        else:
            self.assertIn(raw.rsplit(b")", 1)[1].split()[0], (b"Z", b"X"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
