"""Names and RECORD entries only. Never hashes or reads package/bytecode bodies."""
from pathlib import Path
import csv
import importlib.util
import io
import json

P = Path(__file__).parent
original = P.parent / "DELEGATED_INPUTS.py"
spec = importlib.util.spec_from_file_location("delegated_metadata_only", original)
assert spec is not None and spec.loader is not None
subject = importlib.util.module_from_spec(spec)
spec.loader.exec_module(subject)

result = {"status": "METADATA_DIAGNOSIS_STARTED", "package_records": {}, "orphans": [],
          "primary_error": None, "package_body_reads": 0, "package_hashes": 0,
          "actual_capture": False, "actual_project_git": False}
try:
    candidates = subject.entries(subject.SITE, subject.V)
    encoded, record_members, deferred, roots = set(), {}, set(), set()
    for prefix in subject.PACKAGES:
        matches = [path for path, info in candidates if path.name.startswith(prefix + "-") and path.name.endswith(".dist-info")]
        subject.require(len(matches) == 1, "ambiguous distribution")
        info = matches[0]
        # RECORD is the only content read, explicitly permitted for diagnosis.
        raw = subject.safe_file(info / "RECORD", subject.V)
        count = 0
        for values in csv.reader(io.StringIO(raw.decode("utf-8"))):
            subject.require(len(values) == 3, "malformed RECORD")
            named, checksum, size = values
            path = subject.record_path(named)
            record_members.setdefault(path, []).append({"distribution": info.name, "hashed": bool(checksum)})
            if checksum:
                encoded.add(path)
            if path.suffix == ".pyc":
                deferred.add(path)
            if path.is_relative_to(subject.SITE):
                roots.add(subject.SITE / path.relative_to(subject.SITE).parts[0])
            count += 1
        result["package_records"][info.name] = {"rows": count}
    stack, observed_files = list(roots), set()
    while stack:
        path = stack.pop()
        info = subject.metadata(path, subject.V)
        if subject.stat.S_ISDIR(info.st_mode):
            stack.extend(child for child, _ in subject.entries(path, subject.V))
        else:
            observed_files.add(path)
            if path.suffix == ".pyc":
                deferred.add(path)
    for path in sorted(deferred):
        source, optimization = subject.source_of_pyc(path)
        if source in encoded:
            continue
        try:
            info = subject.metadata(source, subject.V)
            exists = True
            regular = subject.stat.S_ISREG(info.st_mode)
        except FileNotFoundError:
            exists, regular = False, False
        result["orphans"].append({
            "pyc": path.relative_to(subject.V).as_posix(),
            "source": source.relative_to(subject.V).as_posix(),
            "source_exists": exists,
            "source_regular": regular,
            "optimization": optimization,
            "record_owners": record_members.get(path, []),
            "source_record_owners": record_members.get(source, []),
            "cache_directory": path.parent.name == "__pycache__",
        })
    result["deferred_pyc_count"] = len(deferred)
    result["metadata_files"] = len(observed_files)
    result["status"] = "METADATA_DIAGNOSIS_COMPLETE_NO_PACKAGE_BODIES"
except BaseException as error:
    result["primary_error"] = {"type": type(error).__name__, "message": str(error)}
finally:
    output = P / "RESULT.json"
    with output.open("xb") as stream:
        stream.write((json.dumps(result, indent=2) + "\n").encode("utf-8"))
    print(json.dumps(result))
