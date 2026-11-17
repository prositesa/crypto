from pathlib import Path
import hashlib
import json
import subprocess

P = Path(__file__).parent
D = P / "source-cut-v1"
frozen = json.loads((D / "FROZEN.json").read_text(encoding="utf-8"))
helper = P / "DELEGATED_INPUTS.py"
driver = P / "delegated-inputs-orphan-rsrc-v1/TAIL_ONLY_v5.py"
before = {path.name: path.read_bytes() for path in (helper, driver)}
assert hashlib.sha256(before[helper.name]).hexdigest() == "6f377657426ce8e1e18f8af5522b2de60eb1e384a5e7d51be46f54b08989116d"
assert hashlib.sha256(before[driver.name]).hexdigest() == "914464f1110abd0df389aab21dabd7ea216d0ae7e473032c5a27f7d45cb8428c"
contract = D / "ORPHAN_TAIL_CONTRACT.json"
output = D / "INPUT_BEFORE5.json"
assert not output.exists()
command = ["C:/Python314/python.exe", "-I", "-B", "-X", "utf8", str(driver), "--execute", "--worktree",
           frozen["worktree"], "--output", str(output), "--contract", str(contract),
           "--contract-sha256", hashlib.sha256(contract.read_bytes()).hexdigest()]
run = subprocess.run(command, capture_output=True)
(D / "INPUT_BEFORE5.stdout").write_bytes(run.stdout)
(D / "INPUT_BEFORE5.stderr").write_bytes(run.stderr)
result = {"status": "CAPTURE_COMPLETE_REQUIRES_SOURCE_REVIEW" if run.returncode == 0 else "CAPTURE_FAILED_UNQUALIFIED",
          "exit": run.returncode, "source": frozen["source"], "command": command,
          "helper_sha256": hashlib.sha256(before[helper.name]).hexdigest(),
          "driver_sha256": hashlib.sha256(before[driver.name]).hexdigest(),
          "helper_unchanged": helper.read_bytes() == before[helper.name] and driver.read_bytes() == before[driver.name],
          "stdout_sha256": hashlib.sha256(run.stdout).hexdigest(), "stderr_sha256": hashlib.sha256(run.stderr).hexdigest(),
          "output": str(output), "output_sha256": hashlib.sha256(output.read_bytes()).hexdigest() if output.exists() else None}
(D / "INPUT_BEFORE5_RESULT.json").write_bytes((json.dumps(result, indent=2) + "\n").encode("utf-8"))
print(json.dumps(result))
raise SystemExit(0 if run.returncode == 0 and result["helper_unchanged"] else 1)
