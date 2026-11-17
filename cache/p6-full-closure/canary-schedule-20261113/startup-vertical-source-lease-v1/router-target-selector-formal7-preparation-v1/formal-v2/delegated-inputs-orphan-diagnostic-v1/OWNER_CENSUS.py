"""Read installed RECORD names only; no listed file content or hash is read."""
from pathlib import Path
import csv
import importlib.util
import io
import json
import re

P = Path(__file__).parent
spec = importlib.util.spec_from_file_location("delegated_owner_metadata", P.parent / "DELEGATED_INPUTS.py")
assert spec is not None and spec.loader is not None
subject = importlib.util.module_from_spec(spec)
spec.loader.exec_module(subject)
diagnosis = json.loads((P / "RESULT_REMAINDER.json").read_text(encoding="utf-8"))
wanted = set()
for row in diagnosis["orphans"]:
    path = subject.V / row["pyc"]
    if "source" in row:
        wanted.add(subject.V / row["source"])
    else:
        match = re.fullmatch(r"(.+)\.cpython-314-pytest-[A-Za-z0-9_.-]+\.pyc", path.name)
        assert match is not None
        wanted.add(path.parent.parent / (match.group(1) + ".py"))
owners = {path.relative_to(subject.V).as_posix(): [] for path in wanted}
count = 0
for info, st in subject.entries(subject.SITE, subject.V):
    if not subject.stat.S_ISDIR(st.st_mode) or not info.name.endswith(".dist-info"):
        continue
    record = info / "RECORD"
    raw = subject.safe_file(record, subject.V)
    count += 1
    for named, encoded, size in csv.reader(io.StringIO(raw.decode("utf-8"))):
        path = subject.record_path(named)
        if path in wanted:
            owners[path.relative_to(subject.V).as_posix()].append({"distribution": info.name, "record_hash_present": bool(encoded), "size": size})
result = {"status": "ALL_INSTALLED_RECORD_NAMES_ONLY", "records_read": count, "owners": owners,
          "package_body_reads": 0, "package_hashes": 0, "actual_capture": False, "actual_project_git": False}
with (P / "OWNERS.json").open("x", encoding="utf-8") as stream:
    json.dump(result, stream, indent=2)
    stream.write("\n")
print(json.dumps(result))
