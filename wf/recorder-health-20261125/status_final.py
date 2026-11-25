"""Read canonical final-train evidence regardless of the caller's working directory."""
import datetime
import json
from pathlib import Path
import subprocess
import sys
import zipfile

CANON = Path("C:/Users/NSDAA/CRYPTO")
prefix = sys.argv[1] if len(sys.argv) == 2 else "QUAL-PUBLIC-8928-"
assert len(sys.argv) <= 2 and prefix.endswith("-")
assert prefix.isascii() and all(character.isupper() or character.isdecimal() or character == "-" for character in prefix)
output = {"observed_utc": datetime.datetime.now(datetime.UTC).isoformat(), "legs": {}}
for target in ("X86", "NATIVE"):
    for leg in ("A", "B"):
        label = prefix + target + "-" + leg
        path = CANON / ".cache/integration/qualifications" / label / "result.json"
        if path.exists():
            data = json.loads(path.read_bytes())
            row = {key: data.get(key) for key in ("status", "head", "identity", "worktree_removed", "archive_sha256")}
            if data.get("archive"):
                with zipfile.ZipFile(data["archive"]) as archive:
                    names = [name for name in archive.namelist() if name.endswith("/run-0001/summary.json")]
                    if len(names) == 1:
                        summary = json.loads(archive.read(names[0]))
                        step = summary.get("steps", {}).get("pytest-" + leg, {})
                        row["seconds"] = step.get("seconds")
                        report = step.get("report")
                        row["outcomes"] = report.get("outcomes") if report is not None else None
                        row["pytest_exit"] = step.get("exit")
                        row["report_written"] = report is not None
            output["legs"][label] = row
        else:
            log = CANON / ".cache/integration/receipts" / (label + ".stdout.txt")
            output["legs"][label] = {"status": "IN_PROGRESS_OR_NOT_STARTED", "tail": log.read_text(encoding="utf-8", errors="replace").splitlines()[-2:] if log.exists() else []}
print(json.dumps(output, indent=2))
