from pathlib import Path
import hashlib
import json
import subprocess

P = Path(__file__).parent.parent
D = Path(__file__).parent
frozen = json.loads((D / "FROZEN.json").read_text(encoding="utf-8"))
helper = P / "DELEGATED_INPUTS.py"
driver = D / "TAIL_ONLY_CURRENT.py"
before = {path.name: path.read_bytes() for path in (helper, driver)}
assert hashlib.sha256(before[helper.name]).hexdigest() == "6f377657426ce8e1e18f8af5522b2de60eb1e384a5e7d51be46f54b08989116d"
assert hashlib.sha256(before[driver.name]).hexdigest() == "c50ce6f2a0d8f14bcf34d35c936177ec710f02ae2a55d2e3ee5e46abe7119f69"
contract = D / "TAIL_CONTRACT.json"
output = D / "INPUT_BEFORE26E.json"
assert not output.exists()
command = ["C:/Python314/python.exe", "-I", "-B", "-X", "utf8", str(driver), "--execute", "--worktree",
           frozen["worktree"], "--output", str(output), "--contract", str(contract),
           "--contract-sha256", hashlib.sha256(contract.read_bytes()).hexdigest()]
run = subprocess.run(command, capture_output=True)
(D / "INPUT_BEFORE26E.stdout").write_bytes(run.stdout)
(D / "INPUT_BEFORE26E.stderr").write_bytes(run.stderr)
result = {"status": "CAPTURE_COMPLETE_REQUIRES_SOURCE_REVIEW" if run.returncode == 0 else "CAPTURE_FAILED_UNQUALIFIED",
          "exit": run.returncode, "source": frozen["source"], "command": command,
          "helper_sha256": hashlib.sha256(before[helper.name]).hexdigest(),
          "driver_sha256": hashlib.sha256(before[driver.name]).hexdigest(),
          "helper_unchanged": helper.read_bytes() == before[helper.name] and driver.read_bytes() == before[driver.name],
          "stdout_sha256": hashlib.sha256(run.stdout).hexdigest(), "stderr_sha256": hashlib.sha256(run.stderr).hexdigest(),
          "output": str(output), "output_sha256": hashlib.sha256(output.read_bytes()).hexdigest() if output.exists() else None}
(D / "INPUT_BEFORE26E_RESULT.json").write_bytes((json.dumps(result, indent=2) + "\n").encode("utf-8"))
print(json.dumps(result))
raise SystemExit(0 if run.returncode == 0 and result["helper_unchanged"] else 1)
