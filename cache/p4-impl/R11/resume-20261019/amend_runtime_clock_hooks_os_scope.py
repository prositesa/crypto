"""Preserve failed-attempt helpers and select finite platform-supported scopes only."""
import ast
from datetime import UTC, datetime
import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read(name):
    return json.loads((HERE / name).read_bytes())


def save(name, value):
    with (HERE / name).open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(value, stream, indent=2)
        stream.write("\n")


def replace_assignments(raw, values):
    lines = raw.splitlines(keepends=True)
    changes = []
    for node in ast.parse(raw).body:
        if isinstance(node, ast.Assign) and len(node.targets) == 1:
            name = getattr(node.targets[0], "id", None)
            if name in values:
                changes.append((node.lineno - 1, node.end_lineno, name + " = " + repr(values.pop(name)) + "\n"))
    assert not values
    for start, end, replacement in reversed(changes):
        lines[start:end] = [replacement]
    result = "".join(lines)
    ast.parse(result)
    return result


diagnosis_name = "runtime-clock-hooks-os-scope-diagnosis.json"
assert sha(HERE / diagnosis_name) == "f0e22995e994a1041b7ca3c79679b44794b0d50c2c9f3488e816e1089d2fc253"
diagnosis = read(diagnosis_name)
canonical = read("runtime-clock-hooks-canonical-freeze.json")
assert len(canonical) == 926
assert all(sha(ROOT / name) == digest for name, digest in canonical.items())
for artifact, digest, count in (
    ("runtime-clock-hooks-source-freeze.json", "c1fec30555251b5ce5a6beaefb3b5fe2797d65e5566fe8d1355f86b1c2346f77", 11),
    ("runtime-clock-hooks-test-freeze-v2.json", "e45ddc345552ffffa22e8f1cdfd5befb9df1305dc83bdc5ebea92ee88c0b62f9", 16),
):
    assert sha(HERE / artifact) == digest
    rows = read(artifact)["files"]
    assert len(rows) == count
    assert all(canonical[name] == row["sha256"] for name, row in rows.items())
archive = HERE / "runtime-clock-hooks-runner-history/pre-actual-os-split"
archive.mkdir(parents=True, exist_ok=True)
preserved = {}
for name in (
    "check_runtime_clock_hooks_windows.py", "check_runtime_clock_hooks_linux.py",
    "runtime-clock-hooks-runner-scope.json", "runtime-clock-hooks-linux-pins.json",
    "runtime-clock-hooks-canonical-freeze.json", "runtime-clock-hooks-root-test-review.json",
    "freeze_runtime_clock_hooks.py",
):
    source, target = HERE / name, archive / name
    if target.exists():
        assert target.read_bytes() == source.read_bytes(), name
    else:
        with target.open("xb") as stream:
            stream.write(source.read_bytes())
    preserved[name] = sha(target)
assert preserved["check_runtime_clock_hooks_windows.py"] == "35541e497ea58b598ba6b73c6fa15d8beeb426dc4fa7bccabbc619736935d2ba"
assert preserved["check_runtime_clock_hooks_linux.py"] == "4c04fd49d8e280de262044f0ea3a3eb0966250ddd38d6e7d2b803d6c6d8f9211"
scope = read("runtime-clock-hooks-runner-scope.json")
win, lin = diagnosis["exact_proposed_windows"], diagnosis["exact_proposed_linux"]
assert set(scope["test_modules"]) - set(lin["test_modules"]) == {"tests/unit/ctl/test_market_entry.py"}
assert len(win["test_modules"]) == 48 and len(lin["test_modules"]) == 67
assert scope["production"] == lin["production"] and scope["auxiliary"] == win["auxiliary"] == lin["auxiliary"]
assert scope["linux_architecture"] == lin["architecture_selectors"]
for platform, spec in (("windows", win), ("linux", lin)):
    name = "check_runtime_clock_hooks_" + platform + ".py"
    raw = (HERE / name).read_text(encoding="utf-8")
    values = {"PRODUCTION": spec["production"]}
    if platform == "windows":
        values["TESTS"] = tuple(spec["test_modules"])
        raw = raw.replace("set(FILES) <= set(reviewed)", "set(FILES) == set(reviewed)")
    else:
        values["TESTS"] = tuple(spec["test_modules"] + spec["architecture_selectors"])
        values["TEST_MODULES"] = tuple(spec["test_modules"] + sorted({node.split("::")[0] for node in spec["architecture_selectors"]}))
    new = replace_assignments(raw, values)
    (HERE / name).write_text(new, encoding="utf-8", newline="\n")
    modules = spec["test_modules"] + (sorted({node.split("::")[0] for node in spec["architecture_selectors"]}) if platform == "linux" else [])
    pins = {name: canonical[name] for name in (*spec["production"].values(), *spec["auxiliary"].values(), *modules)}
    assert len(pins) == spec["external_pins"]
    save("runtime-clock-hooks-" + platform + "-pins-v2.json", pins)
scope["test_modules"] = lin["test_modules"]
scope["windows_test_modules"] = win["test_modules"]
scope["windows_production"] = win["production"]
scope["windows_pins_file"] = "runtime-clock-hooks-windows-pins-v2.json"
scope["linux_pins_file"] = "runtime-clock-hooks-linux-pins-v2.json"
scope["selection"] += " Actual first OS import failures retained; supported Windows48/Linux67 scopes from literal diagnosis, entry module and native Vault node remain unverified debt. No product changes or PASS inferred."
scope["explicit_unverified_debt"] = diagnosis["explicit_unverified_debt"]
scope["os_diagnosis_sha256"] = sha(HERE / diagnosis_name)
scope["outputs"] = {name: {"sha256": sha(HERE / name), "bytes": (HERE / name).stat().st_size} for name in ("check_runtime_clock_hooks_windows.py", "check_runtime_clock_hooks_linux.py")}
(HERE / "runtime-clock-hooks-runner-scope.json").write_text(json.dumps(scope, indent=2) + "\n", encoding="utf-8", newline="\n")
receipt = {"utc": datetime.now(UTC).isoformat(), "preserved": preserved,
    "diagnosis_sha256": sha(HERE / diagnosis_name), "outputs": scope["outputs"],
    "scope_sha256": sha(HERE / "runtime-clock-hooks-runner-scope.json"),
    "all926_canonical_unchanged": True, "all27_code_unchanged": True,
    "windows_pins": 68, "linux_pins": 91, "runtime_verdict": None,
    "first_failed_attempts": diagnosis["actual_failed_attempts"],
    "explicit_unverified_debt": diagnosis["explicit_unverified_debt"]}
save("runtime-clock-hooks-os-scope-amendment.json", receipt)
print(json.dumps({"receipt_sha256": sha(HERE / "runtime-clock-hooks-os-scope-amendment.json"), "outputs": scope["outputs"]}))
