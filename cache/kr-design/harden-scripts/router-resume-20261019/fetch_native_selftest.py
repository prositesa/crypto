"""Read ONLY the two public /tmp diagnostics created by the deploy after-check."""
import json
from pathlib import Path
import shlex
import subprocess
import sys

HERE = Path(__file__).resolve().parent


def main():
    label = sys.argv[1]
    assert label.replace("-", "").isalnum()
    dest = HERE / "native-selftest" / label
    dest.mkdir(parents=True, exist_ok=False)
    code = "import json,pathlib; print(json.dumps({n:pathlib.Path('/tmp/crypto-xv-split-selftest.'+n).read_text() for n in ('stdout','stderr')}))"
    command = shlex.join(["/data/recorder/venv/bin/python", "-I", "-c", code])
    argv = ["ssh", "-T", "-i", str(Path.home() / ".ssh/trader_vps_ed25519"), "-o", "BatchMode=yes",
            "-o", "ConnectTimeout=10", "-o", "StrictHostKeyChecking=yes", "--", "trader@172.31.0.2", command]
    raw = subprocess.run(argv, capture_output=True, check=True, timeout=30)
    data = json.loads(raw.stdout)
    for name in ("stdout", "stderr"):
        (dest / (name + ".txt")).write_text(data[name], encoding="utf-8")
    result = json.loads(next(line for line in data["stdout"].splitlines() if line.startswith("{")))
    (dest / "result.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"problems": result["problems"], "errors": result["errors"], "workers": {
        worker: {key: row.get(key) for key in ("problems", "cpu_cores", "loop_p99_ms", "received", "frames_required", "lag_windows", "lag_rows", "elapsed_s")}
        for worker, row in result["workers"].items()}}, indent=2))


if __name__ == "__main__":
    main()
