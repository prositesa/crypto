"""Run the reviewed no-network/no-file-write executor diagnostic from SSH stdin."""
import hashlib
import json
from pathlib import Path
import shlex
import subprocess
import sys

HERE = Path(__file__).resolve().parent


def main():
    source = HERE / "split-replay-work/profile_executor_setup.py"
    label = sys.argv[1] if len(sys.argv) > 1 else "native-executor"
    assert label.replace("-", "").isalnum()
    folder = HERE / "diagnostics" / label
    folder.mkdir(exist_ok=False)
    command = shlex.join(["/data/recorder/venv/bin/python", "-I", "-B", "-", "--production", "/data/recorder/xv_tops.py"])
    argv = ["ssh", "-T", "-i", str(Path.home() / ".ssh/trader_vps_ed25519"), "-o", "BatchMode=yes",
            "-o", "ConnectTimeout=10", "-o", "StrictHostKeyChecking=yes", "--", "trader@172.31.0.2", command]
    done = subprocess.run(argv, input=source.read_bytes(), capture_output=True, timeout=30)
    (folder / "stdout.json").write_bytes(done.stdout)
    (folder / "stderr.log").write_bytes(done.stderr)
    (folder / "command.json").write_text(json.dumps({"argv": argv, "exit": done.returncode,
        "stdin_source_sha256": hashlib.sha256(source.read_bytes()).hexdigest()}, indent=2) + "\n", encoding="utf-8")
    if done.returncode == 0:
        print(json.dumps(json.loads(done.stdout), indent=2))
    return done.returncode


if __name__ == "__main__":
    raise SystemExit(main())
