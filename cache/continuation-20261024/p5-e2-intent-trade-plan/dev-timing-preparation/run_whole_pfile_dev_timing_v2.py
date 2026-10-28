"""One future official leg-B whole-P-file dev timing run. CACHE helper, never a gate waiver.

Usage: C:/Python314/python.exe -I <this-file> <final-archive> <unique-label>
ROOT must review and release this helper after current-source thorough trials.
"""

import ast
import hashlib
import json
import re
import subprocess
import sys
import zipfile
from decimal import Decimal
from pathlib import Path

ROOT = Path("C:/Users/NSDAA/CRYPTO")
ARCHIVES = ROOT / ".cache/continuation-20261024/linux-archives"
PFILE = "tests/unit/execution/test_oms_properties.py"
PLAN = ROOT / ".cache/p5-design/PLAN.md"
PRIMARY_QUOTE = "Acceptance: P5-E2 GREEN; P-file 1 under 3 s at dev."
THRESHOLD = Decimal("3")
IMAGE_ALGORITHM_AST = "8c4c609406d660ca0da386293ebb00641c6a55abdf65e5ce62f7ec6b0b6b77e3"
SUMMARY_RE = re.compile(
    r"(?m)^(?P<literal>(?P<passed>\d+) passed(?:, \d+ warnings?)? in "
    r"(?P<seconds>\d+(?:\.\d+)?)s(?: \([^\r\n]*\))?)\s*$"
)


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write_new(path, value):
    with path.open("x", encoding="utf-8", newline="\n") as handle:
        json.dump(value, handle, indent=2)
        handle.write("\n")


def constants(path):
    values = {}
    for node in ast.parse(path.read_bytes()).body:
        if isinstance(node, ast.Assign) and len(node.targets) == 1:
            target = node.targets[0]
        elif isinstance(node, ast.AnnAssign):
            target = node.target
        else:
            continue
        if isinstance(target, ast.Name):
            try:
                values[target.id] = ast.literal_eval(node.value)
            except (ValueError, TypeError):
                pass
    return values


def image_identity(source):
    gate = source / "scripts/linux_gate.py"
    tree = ast.parse(gate.read_bytes())
    names = ("image_key", "image_tag", "runner_tag")
    functions = {
        n.name: ast.dump(n, include_attributes=False)
        for n in tree.body
        if isinstance(n, ast.FunctionDef) and n.name in names
    }
    digest = hashlib.sha256("\n".join(functions[n] for n in names).encode()).hexdigest()
    if digest != IMAGE_ALGORITHM_AST:
        raise ValueError("official image derivation changed; ROOT must re-review helper")
    values = constants(gate)
    locks = values["IMAGE_LOCKS"]
    if locks != ("requirements.lock", "requirements-dev.lock"):
        raise ValueError("official lock inputs changed; re-review helper")
    base = values["BASE_DIGESTS"]["amd64"]
    combined = hashlib.sha256()
    for data in (
        (source / "scripts/linux-runner.Dockerfile").read_bytes(),
        *((source / name).read_bytes() for name in locks),
        base.encode("ascii"),
    ):
        combined.update(hashlib.sha256(data).digest())
    key = combined.hexdigest()[:values["KEY_LENGTH"]]
    return {
        "tag": f"{values['IMAGE_REPOSITORIES']['amd64']}:{key}",
        "key": key,
        "amd64_base_digest": base,
        "image_derivation_AST_sha256": digest,
    }


def image_state(identity):
    fmt = '{{.Id}}\n{{.Architecture}}\n{{.Os}}\n{{index .Config.Labels "trader.linux-gate.key"}}'
    argv = ["docker", "image", "inspect", "--format", fmt, identity["tag"]]
    try:
        done = subprocess.run(argv, capture_output=True, text=True, timeout=30, check=False)
        lines = done.stdout.strip().splitlines()
        if done.returncode != 0:
            return {"exists": False, "inspect_exit": done.returncode}
        if len(lines) != 4:
            return {"exists": False, "error": "unexpected minimal image metadata"}
        return dict(zip(("id", "architecture", "os", "gate_key"), lines)) | {"exists": True}
    except (OSError, subprocess.TimeoutExpired) as exc:
        return {"exists": False, "error": type(exc).__name__}


def source_state(archive, manifest):
    source = archive / "source"
    mismatches = [
        name for name, pin in manifest["files"].items()
        if not (source / name).is_file() or sha(source / name) != pin
    ]
    return {
        "manifest_sha256": sha(archive / "manifest.json"),
        "source_pin_count": len(manifest["files"]),
        "all_source_files_match": not mismatches,
        "mismatches": mismatches,
        "zip_sha256": sha(archive / "source.zip"),
        "zip_matches_manifest": sha(archive / "source.zip") == manifest["archive_sha256"],
    }


def zip_members_match(archive, manifest):
    with zipfile.ZipFile(archive / "source.zip") as handle:
        infos = [i for i in handle.infolist() if not i.is_dir()]
        names = [i.filename for i in infos]
        if len(names) != len(set(names)) or set(names) != set(manifest["files"]):
            return False
        return all(
            hashlib.sha256(handle.read(name)).hexdigest() == pin
            for name, pin in manifest["files"].items()
        )


def parse_literal_summary(raw):
    matches = list(SUMMARY_RE.finditer(raw))
    if len(matches) != 1:
        return None
    match = matches[0]
    return {
        "literal": match["literal"],
        "passed": int(match["passed"]),
        "seconds_decimal": match["seconds"],
        "strictly_under_3_seconds": Decimal(match["seconds"]) < THRESHOLD,
    }


def main():
    if len(sys.argv) != 3:
        raise SystemExit("usage: helper <final-archive> <unique-label>")
    archive = Path(sys.argv[1]).resolve(strict=True)
    label = sys.argv[2]
    if archive == ARCHIVES.resolve() or not archive.is_relative_to(ARCHIVES.resolve()):
        raise ValueError("use an existing canonical linux-archives child only")
    if re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}", label) is None:
        raise ValueError("invalid official gate label")
    manifest = json.loads((archive / "manifest.json").read_text(encoding="utf-8"))
    source = archive / "source"
    before = source_state(archive, manifest)
    if not before["all_source_files_match"] or not before["zip_matches_manifest"]:
        raise ValueError("pre-run source/ZIP mismatch; no timing run released")
    if not zip_members_match(archive, manifest):
        raise ValueError("pre-run ZIP members mismatch; no timing run released")
    if PRIMARY_QUOTE not in PLAN.read_text(encoding="utf-8"):
        raise ValueError("primary timing rule changed; ROOT must review")
    conf = constants(source / "tests/conftest.py")
    if conf["EXAMPLES_BY_PROFILE"]["dev"] != 100 or conf["DEFAULT_PROFILE"] != "dev":
        raise ValueError("native dev profile changed; never override settings here")
    gate_values = constants(source / "scripts/linux_gate.py")
    if gate_values["LEG_ENVIRONMENTS"]["B"] != {"PYTHONUTF8": "1", "LANG": "C.UTF-8", "TZ": "UTC"}:
        raise ValueError("official leg-B environment changed; ROOT must review")
    tests = [
        n for n in ast.parse((source / PFILE).read_bytes()).body
        if isinstance(n, ast.FunctionDef) and n.name.startswith("test_")
    ]
    if not tests:
        raise ValueError("whole P-file has no test functions; no run released")
    for test in tests:
        if any(isinstance(d, ast.Call) and isinstance(d.func, ast.Attribute)
               and d.func.attr == "parametrize" for d in test.decorator_list):
            raise ValueError("P-file parametrization changed; re-review collection count")
    identity = image_identity(source)
    out = archive / label
    gate_dir = source / ".cache/linux-gate" / label
    if out.exists() or gate_dir.exists():
        raise FileExistsError("never overwrite evidence or append a timing rerun")
    reservation = archive / "E2-whole-P-file-dev-timing-v2-reservation.json"
    argv = [sys.executable, "-I", str(source / "scripts/linux_gate.py"), "pytest",
            "--leg", "B", "--label", label, "--", "--hypothesis-profile=dev", "--durations=0", PFILE]
    selection = {
        "source": manifest["head"], "manifest_pins": len(manifest["files"]),
        "manifest_sha256": before["manifest_sha256"], "zip_sha256": manifest["archive_sha256"],
        "whole_file": PFILE, "expected_pytest_cases": len(tests),
        "test_functions": [t.name for t in tests], "argv": argv, "leg": "B", "profile": "dev",
        "native_dev_examples": 100, "database": "unchanged native dev database/profile",
        "gate_sha256": sha(source / "scripts/linux_gate.py"),
        "conftest_sha256": sha(source / "tests/conftest.py"), "P_file_sha256": sha(source / PFILE),
        "lock_sha256": {n: sha(source / n) for n in gate_values["IMAGE_LOCKS"]},
        "Dockerfile_sha256": sha(source / "scripts/linux-runner.Dockerfile"),
        "official_image": identity, "primary_quote": PRIMARY_QUOTE, "primary_sha256": sha(PLAN),
        "criterion": "literal pytest whole-file summary seconds strictly <3, all native cases pass",
        "call_durations_role": "diagnostic only, never acceptance metric",
        "autoretry": False, "warmup_runs": 0, "extra_settings_or_seeds": None,
        "execution_release": "ROOT runs once on final archive after required thorough trials",
        "old_OP4_thorough_replay": False, "whole_E2_or_phase_acceptance": False,
    }
    write_new(reservation, selection)
    out.mkdir()
    before["official_image"] = image_state(identity)
    write_new(out / "selection.json", selection)
    write_new(out / "before.json", before)
    raw_path = out / "run.log"
    process_exit = None
    exception = None
    try:
        with raw_path.open("xb") as log:
            done = subprocess.run(argv, cwd=source, stdout=log, stderr=subprocess.STDOUT, check=False)
        process_exit = done.returncode
    except BaseException as exc:
        exception = type(exc).__name__
    after = source_state(archive, manifest)
    after["official_image"] = image_state(identity)
    write_new(out / "after.json", after)
    raw = raw_path.read_text(encoding="utf-8", errors="replace") if raw_path.exists() else ""
    marker_lines = [l.removeprefix("LINUX-GATE-RESULT ") for l in raw.splitlines()
                    if l.startswith("LINUX-GATE-RESULT ")]
    native = json.loads(marker_lines[0]) if len(marker_lines) == 1 else None
    summary_path = gate_dir / "run-0001/summary.json"
    gate_summary = json.loads(summary_path.read_text(encoding="utf-8")) if summary_path.is_file() else None
    report = None if native is None else native.get("steps", {}).get("pytest-B", {}).get("report")
    literal = parse_literal_summary(raw)
    expected = len(tests)
    report_ok = bool(report and report.get("exit_status") == 0
                     and report.get("outcomes") == {"passed": expected}
                     and report.get("deselected") == 0 and report.get("failures") == []
                     and report.get("skips") == {})
    gate_ok = bool(gate_summary and gate_summary.get("verdict") == "GREEN"
                   and gate_summary.get("findings") == [] and native
                   and gate_summary.get("steps") == native.get("steps")
                   and all(v.get("exit") == 0 for v in native["steps"].values())
                   and native["steps"].get("snapshot", {}).get("files") == len(manifest["files"]))
    before_image, after_image = before["official_image"], after["official_image"]
    image_ok = bool(after_image.get("exists") and re.fullmatch(r"sha256:[0-9a-f]{64}", after_image.get("id", ""))
                    and after_image.get("gate_key") == identity["key"]
                    and after_image.get("architecture") == "amd64" and after_image.get("os") == "linux"
                    and (not before_image.get("exists") or before_image["id"] == after_image["id"]))
    integrity = (after["all_source_files_match"] and after["zip_matches_manifest"]
                 and before["zip_sha256"] == after["zip_sha256"]
                 and before["manifest_sha256"] == after["manifest_sha256"])
    timing_ok = bool(literal and literal["passed"] == expected and literal["strictly_under_3_seconds"])
    accepted = bool(process_exit == 0 and exception is None and report_ok and gate_ok
                    and image_ok and integrity and timing_ok)
    result = {
        **selection, "process_exit": process_exit, "exception": exception,
        "raw_sha256": sha(raw_path) if raw_path.is_file() else None,
        "before_sha256": sha(out / "before.json"), "after_sha256": sha(out / "after.json"),
        "actual_native_result": native, "actual_pytest_report": report,
        "gate_summary_path": str(summary_path),
        "gate_summary_sha256": sha(summary_path) if summary_path.is_file() else None,
        "literal_pytest_summary": literal, "report_GREEN": report_ok and gate_ok,
        "source_and_ZIP_unchanged": integrity, "official_image_identity_stable": image_ok,
        "strict_whole_file_timing_met": timing_ok, "bounded_dev_timing_accepted": accepted,
        "whole_E2_or_phase_acceptance": False,
    }
    write_new(out / "result.json", result)
    print(json.dumps(result), flush=True)
    return (process_exit if process_exit else (0 if accepted else 1)) if exception is None else 3


if __name__ == "__main__":
    raise SystemExit(main())

