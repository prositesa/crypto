import datetime
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[5]
OUT = Path(__file__).resolve().parent
IMAGE = "python:3.14-slim-trixie@sha256:a2b82f3c48559aa0a8446d9af49826b6e2b2016f4cd2afabfe6013ec53729170"

def main():
    env = dict(os.environ, MSYS_NO_PATHCONV="1")
    inputs = [ROOT / ".cache/sync-router/docker_unittest.py"]
    for name in ("venues", "recorder"):
        inputs.extend(p for p in (ROOT / ".cache" / name).rglob("*") if p.is_file() and "__pycache__" not in p.parts)
    hashes = {str(p.relative_to(ROOT)).replace("\\", "/"): hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(inputs)}
    (OUT / "all-test-input-hashes.json").write_text(json.dumps(hashes, indent=2) + "\n", encoding="utf-8")
    identity = subprocess.run(["docker", "image", "inspect", IMAGE], env=env, capture_output=True, text=True)
    (OUT / "pinned-image-inspect.json").write_text(identity.stdout or identity.stderr, encoding="utf-8")
    if identity.returncode:
        print(identity.stderr, file=sys.stderr)
        return identity.returncode
    results = []
    for name in ("venues", "recorder"):
        argv = ["docker", "run", "--rm", "--network", "none", "--pull=never", "--tmpfs", "/tmp", "--tmpfs", "/data", "-e", "START_SCRIPT_TEST=1", "-v", f"{ROOT / '.cache' / name}:/src:ro", IMAGE, "sh", "-c", "cp -r /src /tmp/w && cd /tmp/w && python -I -B -m unittest discover -v -s tests -t ."]
        item = {"name": name, "argv": argv, "started_utc": datetime.datetime.now(datetime.UTC).isoformat()}
        (OUT / f"{name}-command.json").write_text(json.dumps(item, indent=2) + "\n", encoding="utf-8")
        print(f"START {name}", flush=True)
        try:
            run = subprocess.run(argv, env=env, capture_output=True, text=True, timeout=1800)
            item["returncode"] = run.returncode
            (OUT / f"{name}.log").write_text(run.stdout + run.stderr, encoding="utf-8")
        except subprocess.TimeoutExpired as exc:
            item["returncode"] = 124
            (OUT / f"{name}.log").write_bytes((exc.stdout or b"") + (exc.stderr or b"") + b"\nTimed out after 1800 seconds.\n")
        item["finished_utc"] = datetime.datetime.now(datetime.UTC).isoformat()
        results.append(item)
        (OUT / "results.json").write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")
        print(f"END {name} exit={item['returncode']}", flush=True)
    return int(any(x["returncode"] for x in results))

if __name__ == "__main__":
    sys.exit(main())
