"""Freeze finite risk-instrument inputs; root executes after source/helper review, never tests."""
from __future__ import annotations
import argparse
import ast
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import subprocess
import uuid

ROOT = Path(__file__).resolve().parents[4]
HERE = Path(__file__).resolve().parent
ADOPTION_NAME = "risk-instrument-root-adoption.json"
ADOPTION_SHA = "d058d801f50e2390bddcdaaa948de92c515e24b89733fa183949ea98ce2a5cbb"
SCOPE_NAME = "risk-instrument-runner-scope-proposal.json"
SCOPE_SHA = "e92e88382ac6fd946a0df979cb549d2913b1f43ec4fb6f0aa3ecc313178d3fa4"
NEW = frozenset(("tests/unit/ctl/test_risk_instrument_source.py",))


def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def regular(path: Path, boundary: Path = ROOT) -> Path:
    # Reject traversal before resolution; then refuse aliases as well as links.
    if any(part in (".", "..") for part in path.parts):
        raise ValueError("literal nontraversing input required")
    lexical = path.absolute()
    resolved = lexical.resolve(strict=True)
    if resolved != lexical or not lexical.is_relative_to(boundary) or not lexical.is_file():
        raise ValueError("explicit regular nonaliased project input required: " + str(path))
    path = lexical
    cursor = path
    while True:
        if cursor.is_symlink() or cursor.is_junction():
            raise ValueError("linked input refused: " + str(cursor))
        if cursor == boundary:
            return path
        cursor = cursor.parent


def pinned(text: str) -> tuple[dict[str, str], dict]:
    name, sep, digest = text.rpartition("=")
    if not sep or re.fullmatch(r"[0-9a-f]{64}", digest) is None:
        raise ValueError("explicit path=sha256 required")
    if any(part in (".", "..") for part in re.split(r"[\\/]", name)):
        raise ValueError("literal artifact path required")
    path = Path(name)
    if not path.is_absolute():
        path = ROOT / path
    path = regular(path, HERE)
    raw = path.read_bytes()
    if sha(raw) != digest:
        raise ValueError("artifact hash differs: " + str(path))
    obj = json.loads(raw)
    if type(obj) is not dict:
        raise ValueError("artifact must be an object")
    return {"path": str(path), "sha256": digest}, obj


def tracked() -> set[str]:
    raw = subprocess.check_output(["git", "-c", "core.fsmonitor=false", "ls-files", "-z"], cwd=ROOT)
    return {x for x in raw.decode("utf-8").split("\0") if x}


def inventory() -> dict[str, str]:
    paths = tracked()
    if len(paths - NEW) != 940:
        raise ValueError("exact940 adopted canonical base required")
    untracked = subprocess.check_output(["git", "-c", "core.fsmonitor=false", "ls-files", "--others", "--exclude-standard", "-z"], cwd=ROOT)
    if {x for x in untracked.decode("utf-8").split("\0") if x} - NEW:
        raise ValueError("unexpected untracked product/test paths")
    result = {n: sha(regular(ROOT / n).read_bytes()) for n in sorted(paths | NEW)}
    if len(result) != 941:
        raise ValueError("exact941 complete canonical inputs required")
    return result


def file_map(obj: dict, wanted: set[str], current: dict[str, str], label: str) -> None:
    """Use explicit existing receipt maps; missing/inconsistent association fails closed."""
    found: set[str] = set()
    if "file" in obj:
        name = obj["file"]
        if type(name) is not str or {name} != wanted:
            raise ValueError(label + " single-file receipt scope differs")
        if obj.get("sha256_before") != current[name] or obj.get("sha256_after") != current[name]:
            raise ValueError(label + " single-file before/after SHA differs")
        found.add(name)
    for key in ("paths", "files", "source_pins", "before", "after", "source_before", "source_after", "source_dependencies"):
        rows = obj.get(key)
        if type(rows) is not dict:
            continue
        for name in wanted & rows.keys():
            value = rows[name]
            digest = value.get("sha256") if type(value) is dict else value
            if type(digest) is not str or digest != current[name]:
                raise ValueError(label + " current pin mismatch: " + name)
            found.add(name)
    if found != wanted:
        raise ValueError(label + " missing explicit file hash association: " + repr(sorted(wanted - found)))
    for flag in ("source_unchanged", "all_watched_unchanged", "files_unchanged"):
        if flag in obj and obj[flag] is not True:
            raise ValueError(label + " changed while checked")


def root_preservation(obj: dict, root_source: set[str], current: dict[str, str], baseline: dict[str, str]) -> None:
    rows = obj.get("paths")
    expected_counts = {"src/trader_domain/market_source.py": 34, "src/trader/risk/market_source.py": 14}
    if type(rows) is not dict or set(rows) != root_source or set(expected_counts) != root_source:
        raise ValueError("exact two-root-file preservation map required")
    for name, count in expected_counts.items():
        row = rows[name]
        if type(row) is not dict or row.get("baseline_sha256") != baseline[name] or row.get("current_sha256") != current[name]:
            raise ValueError("preservation baseline/current source association differs")
        functions = row.get("unchanged_old_function_bytes")
        if row.get("entire_old_module_AST_exact_after_declared_reversal") is not True or row.get("unchanged_old_function_count") != count or type(functions) is not list or len(functions) != count or len(set(functions)) != count or not all(type(x) is str for x in functions):
            raise ValueError("required exact old AST and34/14 function-byte proof missing")


def statics(obj: dict, wanted: set[str], current: dict[str, str], label: str) -> None:
    if "all_passed" in obj and obj["all_passed"] is not True:
        raise ValueError(label + " actual all_passed is not true")
    checks = obj.get("checks")
    if type(checks) is not list:
        checks = obj.get("results")
    if type(checks) is not list:
        commands = obj.get("commands")
        if type(commands) is not dict:
            raise ValueError(label + " missing actual command records")
        checks = list(commands.values())
    if len(checks) != 3:
        raise ValueError(label + " requires exactly Ruff/check, format/check and strict mypy records")
    kinds = set()
    for check in checks:
        if type(check) is not dict:
            raise ValueError("invalid command record")
        code = check.get("exit", check.get("exit_code"))
        command = check.get("command", check.get("argv"))
        if type(code) is not int or code != 0 or type(command) is not list or not all(type(x) is str for x in command):
            raise ValueError(label + " nonzero/missing actual command")
        if "-I" not in command:
            raise ValueError(label + " final actual isolated command required")
        normalized = {x.replace("\\", "/").removeprefix(ROOT.as_posix() + "/") for x in command}
        if not wanted <= normalized:
            raise ValueError(label + " command did not check every owned file")
        if "ruff" in command and "format" in command and "--check" in command:
            kinds.add("format")
        elif "ruff" in command and "check" in command:
            kinds.add("ruff")
        elif "mypy" in command and "--strict" in command and "--no-incremental" in command:
            if any(x.startswith("--follow-imports") for x in command):
                raise ValueError(label + " requires ordinary strict import scope; any exception needs an explicit reviewed helper amendment")
            kinds.add("mypy")
        else:
            raise ValueError(label + " unexpected command kind")
    if kinds != {"ruff", "format", "mypy"}:
        raise ValueError(label + " missing distinct required checks")
    file_map(obj, wanted, current, label)


def internal_reference(row: dict) -> tuple[dict[str, str], dict]:
    if type(row) is not dict or type(row.get("path")) is not str or type(row.get("sha256")) is not str:
        raise ValueError("explicit readiness path/sha256 association required")
    name = row["path"]
    path = Path(name)
    if not path.is_absolute():
        path = ROOT / path if name.replace("\\", "/").startswith(".cache/") else HERE / path
    return pinned(str(path) + "=" + row["sha256"])


def readiness_links(artifacts: dict, adoption: dict, source: set[str], author_source: set[str], current: dict[str, str]) -> None:
    test = artifacts["test_readiness"]["object"]
    linked_test, _ = internal_reference(test["statics_receipt"])
    if linked_test != artifacts["test_static"]["reference"] or set(test["source_dependencies"]) != source:
        raise ValueError("actual test static/source dependency association differs")
    if any(test["source_dependencies"][name] != current[name] for name in source):
        raise ValueError("test readiness was made against different final source4")
    author = artifacts["author_readiness"]["object"]
    if author.get("adoption_sha256") != ADOPTION_SHA:
        raise ValueError("native readiness adoption association differs")
    evidence = author["evidence"]
    for row in evidence.values():
        internal_reference(row)
    linked_author, _ = internal_reference(evidence["isolated_static_GREEN_final"])
    if linked_author != artifacts["author_static"]["reference"]:
        raise ValueError("native readiness does not associate actual isolated final static")
    _, proof = internal_reference(evidence["preservation"])
    rows = proof["files"]
    if set(rows) != author_source:
        raise ValueError("native preservation exact2files required")
    count = 0
    for name in author_source:
        row = rows[name]
        if row.get("baseline_sha256") != adoption["before_hashes"][name] or row.get("current_sha256") != current[name] or row.get("whole_old_module_AST_exact_after_declared_reversal") is not True:
            raise ValueError("native oldAST baseline/current association differs")
        functions = row["other_old_function_bytes_exact"]
        if type(functions) is not dict or not functions or any(value is not True for value in functions.values()):
            raise ValueError("native oldfunction byte proof incomplete")
        count += len(functions)
    if count != 66 or any(value is not True for value in proof["genesis_nine_exact"].values()) or set(proof["genesis_nine_exact"]) != set(adoption["genesis_nine_exact"]):
        raise ValueError("native66oldfunctions/genesis9 preservation proof differs")


def constants(path: Path) -> dict:
    result = {}
    for n in ast.parse(path.read_text(encoding="utf-8")).body:
        if isinstance(n, ast.Assign):
            for target in n.targets:
                if isinstance(target, ast.Name):
                    if isinstance(n.value, ast.Call) and isinstance(n.value.func, ast.Name) and n.value.func.id == "frozenset" and len(n.value.args) == 1:
                        result[target.id] = frozenset(ast.literal_eval(n.value.args[0]))
                    else:
                        try:
                            result[target.id] = ast.literal_eval(n.value)
                        except (ValueError, TypeError):
                            pass
    return result


def write(path: Path, value: object) -> None:
    with path.open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(value, stream, indent=2)
        stream.write("\n")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("root-static", "root-preservation", "author-static", "author-readiness", "test-readiness", "test-static"):
        parser.add_argument("--" + name, required=True, help="explicit existing cache path=sha256")
    parser.add_argument("--review", action="append", required=True)
    parser.add_argument("--source-proof", action="append", default=[])
    parser.add_argument("--wrapper-sha", action="append", required=True, help="windows=sha256 or linux=sha256")
    args = parser.parse_args()
    adoption_ref, adoption = pinned(str(HERE / ADOPTION_NAME) + "=" + ADOPTION_SHA)
    scope_ref, scope = pinned(str(HERE / SCOPE_NAME) + "=" + SCOPE_SHA)
    expected_source = set(adoption["scope"]["source_paths"])
    expected_test = set(adoption["scope"]["test_paths"])
    if len(expected_source) != 4 or expected_test != set(NEW) or set(adoption["scope"]["new_paths"]) != set(NEW):
        raise ValueError("exact adopted4existing-source/newtest1 scope required")
    baseline = adoption["before_hashes"]
    if type(baseline) is not dict or len(baseline) != 940:
        raise ValueError("actual complete940 adoption baseline required")
    before = inventory()
    allowed = expected_source | {"docs/HANDOFF.md"}
    changed = {n for n in baseline if baseline[n] != before[n]}
    if changed - allowed:
        raise ValueError("unexpected changes outside actual claim: " + repr(sorted(changed - allowed)))
    for name, digest in adoption["genesis_nine_exact"].items():
        if before[name] != digest:
            raise ValueError("unchanged genesis9 differs: " + name)
    artifacts = {}
    for key in ("root_static", "root_preservation", "author_static", "author_readiness", "test_readiness", "test_static"):
        ref, obj = pinned(getattr(args, key))
        artifacts[key] = {"reference": ref, "object": obj}
    root_source = set(adoption["scope"]["source_owners"]["root"])
    author_source = set(adoption["scope"]["source_owners"]["router_tests"])
    if root_source | author_source != expected_source or root_source & author_source:
        raise ValueError("exact nonoverlapping2+2 source ownership required")
    root_preservation(artifacts["root_preservation"]["object"], root_source, before, baseline)
    statics(artifacts["root_static"]["object"], root_source, before, "root static")
    statics(artifacts["author_static"]["object"], author_source, before, "author static")
    file_map(artifacts["author_readiness"]["object"], author_source, before, "author readiness")
    file_map(artifacts["test_readiness"]["object"], expected_test, before, "test readiness")
    statics(artifacts["test_static"]["object"], expected_test, before, "test static")
    readiness_links(artifacts, adoption, expected_source, author_source, before)
    reviews = [pinned(value)[0] for value in args.review]
    if len(reviews) < 2 or len({r["path"] for r in reviews}) != len(reviews):
        raise ValueError("at least two distinct explicit pinned source/helper reviews required")
    proofs = [pinned(value)[0] for value in args.source_proof]
    wrapper_hashes = {}
    for text in args.wrapper_sha:
        key, sep, digest = text.partition("=")
        if not sep or key not in ("windows", "linux") or key in wrapper_hashes or re.fullmatch(r"[0-9a-f]{64}", digest) is None:
            raise ValueError("exact two distinct wrapper hashes required")
        wrapper_hashes[key] = digest
    if set(wrapper_hashes) != {"windows", "linux"}:
        raise ValueError("both actual wrapper hashes required")
    os_pins = {}
    for osname in ("windows", "linux"):
        path = regular(HERE / ("check_risk_instrument_" + osname + ".py"), HERE)
        if sha(path.read_bytes()) != wrapper_hashes[osname]:
            raise ValueError("actual wrapper changed")
        values = constants(path)
        production = scope["actual_production_origin_proposal"]
        auxiliary = {k: v["path"] for k, v in scope["auxiliary_post_collection_origin_proposal"].items()}
        selectors = tuple(scope["selectors"][osname])
        modules = tuple(dict.fromkeys(x.split("::", 1)[0] for x in selectors))
        files = tuple(dict.fromkeys((*production.values(), *auxiliary.values(), *modules, *adoption["genesis_nine_exact"])))
        if values["PRODUCTION"] != production or values["AUXILIARY"] != auxiliary or values["TESTS"] != selectors or values["TEST_MODULES"] != modules or values["NEW_FILES"] != NEW or values["EXPECTED_DESELECTION"] != () or values["FILES" if osname == "windows" else "PINNED_FILES"] != files:
            raise ValueError("wrapper scope differs from actual reviewed proposal")
        os_pins[osname] = {n: before[n] for n in files}
    folder = HERE / ("risk-instrument-runtime-freeze-" + uuid.uuid4().hex)
    folder.mkdir(exist_ok=False)
    for name in sorted(expected_source | expected_test):
        target = folder / "reviewed" / name
        target.parent.mkdir(parents=True, exist_ok=True)
        with target.open("xb") as stream:
            stream.write(regular(ROOT / name).read_bytes())
        if sha(target.read_bytes()) != before[name]:
            raise ValueError("archive source changed during copy")
    write(folder / "canonical-inputs.json", before)
    for osname, pins in os_pins.items():
        write(folder / (osname + "-pins.json"), pins)
    after = inventory()
    if before != after:
        raise ValueError("canonical941 changed while freezing")
    receipt = {"schema": "risk-instrument-runtime-freeze-v1", "utc": datetime.now(timezone.utc).isoformat(),
        "status": "EXPLICIT_REVIEWED941_FROZEN_NO_RUNTIME_EXECUTED", "helper_sha256": sha(Path(__file__).read_bytes()),
        "adoption": adoption_ref, "scope_proposal": scope_ref,
        "source_artifacts": {k: v["reference"] for k, v in artifacts.items()}, "reviews": reviews, "source_proofs": proofs,
        "source_pins": {n: before[n] for n in sorted(expected_source)}, "test_pins": {n: before[n] for n in sorted(expected_test)},
        "genesis_nine_exact": adoption["genesis_nine_exact"], "canonical_count": 941, "canonical_hashes_before": before,
        "canonical_hashes_after": after, "protected_base_count": 935, "changed_baseline_paths": sorted(changed),
        "wrapper_pins": wrapper_hashes, "selected_external_counts": {k: len(v) for k, v in os_pins.items()},
        "runtime_tests": False, "phase_acceptance": False, "router_deploy": False,
        "limits": "Historical HOST_UTC_UNMAPPED risk-listing custody; no current InstrumentSource/full69/guard/ENTRY/durability/fullR11."}
    write(folder / "receipt.json", receipt)
    print(json.dumps({"receipt": str(folder / "receipt.json"), "sha256": sha((folder / "receipt.json").read_bytes()),
                      "canonical": 941, "external": receipt["selected_external_counts"]}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
