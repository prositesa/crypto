"""Read-only provenance of the already-running first gate before containers disappear."""
from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import subprocess

HERE = Path(__file__).resolve().parent
ROOT = Path.cwd()
REFERENCE = HERE / "r10-components-linux-141.json"


def main() -> None:
    raw = REFERENCE.read_bytes()
    reference = json.loads(raw)["hashes_before"]
    command = ["docker", "ps", "--filter", "label=trader.linux-gate.label=P4-R10", "--format", "{{.Names}}"]
    found = subprocess.run(command, capture_output=True, text=True, timeout=30, check=True)
    names = found.stdout.splitlines()
    assert len(names) == len(set(names)) == 2, names
    code = (
        "from pathlib import Path;import hashlib,json,sys;"
        "root=Path('/work');names=json.loads(sys.argv[1]);"
        "print(json.dumps({'hashes':{name:hashlib.sha256((root/name).read_bytes()).hexdigest() for name in names},"
        "'annex_present':(root/'docs/spec/decision-quality-requirements-2026-10-19.md').exists()},sort_keys=True))"
    )
    rows = []
    for name in names:
        assert name in {"trader-linux-slot-0", "trader-linux-slot-1", "trader-linux-slot-2"}
        argv = ["docker", "exec", name, "/opt/venv/bin/python", "-I", "-B", "-c", code, json.dumps(sorted(reference))]
        proc = subprocess.run(argv, capture_output=True, text=True, timeout=30)
        item = {"container": name, "exit": proc.returncode, "stderr": proc.stderr}
        if proc.returncode == 0:
            item["actual"] = json.loads(proc.stdout)
            item["exact_reference_hashes"] = item["actual"]["hashes"] == reference
            item["mismatches"] = [p for p in reference if item["actual"]["hashes"].get(p) != reference[p]]
        else:
            item["stdout"] = proc.stdout
        rows.append(item)
    result = {
        "scope": "Read-only actual existing gate-container input bytes, no test or source mutation",
        "at_utc": datetime.now(timezone.utc).isoformat(),
        "reference_receipt_sha256": hashlib.sha256(raw).hexdigest(),
        "reference_files": len(reference), "rows": rows,
        "host_current_head": subprocess.check_output(["git", "-c", "core.fsmonitor=false", "rev-parse", "HEAD"], text=True).strip(),
        "warning": "gate summary reads host HEAD at finish; first run started before the formatting/request-document commits, so finish HEAD is not its copied input identity",
    }
    path = HERE / "gate-run0001-actual-snapshot-provenance.json"
    with path.open("x", encoding="utf-8") as stream:
        json.dump(result, stream, indent=2)
        stream.write("\n")
    print(json.dumps({"path": str(path), "reference_files": len(reference), "rows": [{k: v for k, v in row.items() if k not in {"actual", "stdout"}} for row in rows]}))


if __name__ == "__main__":
    main()
