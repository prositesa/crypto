"""Read-only exact-label Docker log observation; no exec, test, signal or source effect."""
from pathlib import Path
from datetime import UTC, datetime
import hashlib
import json
import subprocess

R = Path("C:/Users/NSDAA/CRYPTO")
E = R / ".cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1/root-remaining243-v1/live-observation-v1"
assert not E.exists()
E.mkdir()
sha = lambda raw: hashlib.sha256(raw).hexdigest()
census = subprocess.run(["docker", "ps", "--filter", "label=trader.linux-gate.label=DIAG-P6-STARTUP-REMAINING243-A", "--format", "{{.ID}} {{.Names}}"], capture_output=True, check=True)
(E / "container.stdout.log").write_bytes(census.stdout)
(E / "container.stderr.log").write_bytes(census.stderr)
assert census.stdout.decode("utf-8").strip() == "7833ea38fa12 trader-linux-slot-0"
run = subprocess.run(["docker", "logs", "--tail", "160", "7833ea38fa12"], capture_output=True)
(E / "docker.stdout.log").write_bytes(run.stdout)
(E / "docker.stderr.log").write_bytes(run.stderr)
combined = run.stdout + run.stderr
result = {"utc": datetime.now(UTC).isoformat(), "command": ["docker", "logs", "--tail", "160", "7833ea38fa12"],
          "exit": run.returncode, "stdout_sha256": sha(run.stdout), "stderr_sha256": sha(run.stderr),
          "source_head": "6022deb708bd66cd6e354048e1de45047edcab47", "container": "7833ea38fa12",
          "observed_read_input631_stack": b"line 631 in read_input" in combined,
          "observed_unconfirmed_cleanup_test_stack": b"line 1014 in test_actual_core_denial_never_substitutes_for_unconfirmed_native_cleanup" in combined,
          "status": "LIVE_READ_ONLY_NOT_TERMINAL_NO_CAUSE_OR_PASS_INFERENCE",
          "effect": "No source/Git/HF edits, no test rerun, no container exec/signal/stop/deletion or timeout change"}
(E / "OBSERVATION.json").write_bytes((json.dumps(result, indent=2) + "\n").encode("utf-8"))
print(json.dumps({"exit": run.returncode, "observation_sha256": sha((E / "OBSERVATION.json").read_bytes()),
                  "stdout_sha256": sha(run.stdout), "stderr_sha256": sha(run.stderr)}))
raise SystemExit(run.returncode)
