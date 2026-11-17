from pathlib import Path
import argparse
import hashlib
import json
import subprocess

P = Path(__file__).parent
D = P / "source-cut-v1"
parser = argparse.ArgumentParser()
parser.add_argument("label", choices=("INPUT_BEFORE2", "INPUT_AFTER2"))
args = parser.parse_args()
frozen = json.loads((D / "FROZEN.json").read_text(encoding="utf-8"))
helper = P / "DELEGATED_INPUTS.py"
before = helper.read_bytes()
output = D / (args.label + ".json")
assert not output.exists()
command = ["C:/Python314/python.exe", "-I", "-B", "-X", "utf8", str(helper), "--execute",
           "--worktree", frozen["worktree"], "--output", str(output)]
run = subprocess.run(command, capture_output=True)
(D / (args.label + ".stdout")).write_bytes(run.stdout)
(D / (args.label + ".stderr")).write_bytes(run.stderr)
result = {"status": "CAPTURE_COMPLETE_REQUIRES_SOURCE_REVIEW" if run.returncode == 0 else "CAPTURE_FAILED_UNQUALIFIED",
          "exit": run.returncode, "source": frozen["source"], "command": command,
          "helper_sha256": hashlib.sha256(before).hexdigest(),
          "helper_unchanged": helper.read_bytes() == before,
          "stdout_sha256": hashlib.sha256(run.stdout).hexdigest(),
          "stderr_sha256": hashlib.sha256(run.stderr).hexdigest(),
          "output": str(output), "output_sha256": hashlib.sha256(output.read_bytes()).hexdigest() if output.exists() else None}
(D / (args.label + "_RESULT.json")).write_bytes((json.dumps(result, indent=2) + "\n").encode("utf-8"))
print(json.dumps(result))
raise SystemExit(0 if run.returncode == 0 and result["helper_unchanged"] else 1)
