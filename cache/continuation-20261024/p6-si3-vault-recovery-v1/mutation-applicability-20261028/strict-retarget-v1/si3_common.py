"""Shared deterministic controls; no project imports, Docker or pytest execution."""
import ast
import base64
import hashlib
import importlib.util
import json
import os
import re
import stat
import sys
from pathlib import Path, PurePosixPath

PAYLOAD_SHA = '58d953a56053f7e0092df1f304453c5674e6cab279ef9e8c452f0327ddaf85f6'
TARGETS = {'src/trader_safebox/vault/vaultkey.py': '22f2c4e0937f440a5e20e496b0866a60ebc7495a1245193552618b1d2b858102', 'src/trader_safebox/vault/envelope.py': '31cb5da28df4a962281dccd72500adada346a8d7ea985ff74f48eed288b9a0ff', 'src/trader_safebox/vault/filevault.py': 'eee0865872bae1cbd0674b6c0126ce6b13d3e030ed02b5c74bf6b156ca551aef'}
BUNDLE = ("controller.py", "inner.py", "strict_plugin.py", "si3_common.py", "payload.json", "proofs.json", "provenance.json")

def require(condition, message):
    if not condition:
        raise ValueError(message)

def sha(data):
    return hashlib.sha256(data).hexdigest()

def write_json(path, value):
    path.write_text(json.dumps(value, indent=2, ensure_ascii=True) + "\n", encoding="utf-8")

def load(path):
    return json.loads(path.read_text(encoding="utf-8"))

def gate_module(source):
    name = "si3_frozen_linux_gate"
    spec = importlib.util.spec_from_file_location(name, source / "scripts/linux_gate.py")
    require(spec is not None and spec.loader is not None, "gate import spec")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module

def inventory(root, pruned):
    result = {}
    for current, directories, names in os.walk(root, followlinks=False):
        directories[:] = sorted(set(directories) - set(pruned))
        for name in directories:
            require(not (Path(current) / name).is_symlink(), "source directory symlink")
        for name in sorted(names):
            path = Path(current) / name
            require(stat.S_ISREG(path.lstat().st_mode) and not path.is_symlink(), "nonregular source")
            result[path.relative_to(root).as_posix()] = sha(path.read_bytes())
    return result

def verify_pins(root, pins):
    for name, digest in pins.items():
        path = root / name
        require(path.is_relative_to(root) and not path.is_symlink() and path.is_file(), "invalid pinned file: " + name)
        require(sha(path.read_bytes()) == digest, "pin mismatch: " + name)

def payload_at(path):
    require(sha(path.read_bytes()) == PAYLOAD_SHA, "three-retarget payload changed")
    payload = load(path)
    items = payload["mutations"]
    require(len(items) == 3 and {x["id"] for x in items} == {"M03-byte-length", "E09-exact-old8d7-callback-donation", "R06-prev-as-primary"}, "three exact retarget IDs required")
    require({e["file"] for x in items for e in x["edits"]} == set(TARGETS), "three exact source targets required")
    selectors = sorted({s for item in items for s in item["tests"]})
    require(len(selectors) == 3 and all(len(x["tests"]) == 1 and len(x["edits"]) == 1 and x["semantic_exception_allowlist"] == [] for x in items), "three single named assertion witnesses only")
    require(payload["source_head"] == "76df5bd658edba777eaebcc590b0eb8cbaefd2f5", "wrong retarget source")
    return payload, selectors

def node_matches(node, selector):
    return node == selector or node.startswith(selector + "[")

def selector_ast(source, selector):
    path, _, node = selector.partition("::")
    target = source / path
    require(target.is_relative_to(source) and target.is_file(), "unknown selected path: " + path)
    tree = ast.parse(target.read_text(encoding="utf-8"), filename=path)
    for function in ast.walk(tree):
        if not isinstance(function, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        for dec in function.decorator_list:
            if not (isinstance(dec, ast.Call) and isinstance(dec.func, ast.Attribute) and dec.func.attr == "parametrize"):
                continue
            names = dec.args[0] if dec.args else next((k.value for k in dec.keywords if k.arg == "argnames"), None)
            if isinstance(names, ast.Constant) and isinstance(names.value, str):
                values = [s.strip() for s in names.value.split(",")]
            elif isinstance(names, (ast.Tuple, ast.List)):
                values = [x.value for x in names.elts if isinstance(x, ast.Constant)]
            else:
                continue
            require("request" not in values, "pytest reserved parameter request: " + path)
    require(bool(node) and "::" not in node, "function-only SI2 selector expected")
    name = node.split("[", 1)[0]
    require(sum(isinstance(x, (ast.FunctionDef, ast.AsyncFunctionDef)) and x.name == name for x in tree.body) == 1,
            "unknown literal function: " + selector)

def edit_bytes(original, edit):
    require(edit["type"] == "text", "only three frozen text edits are allowed")
    old, new = edit["old"].encode("utf-8"), edit["new"].encode("utf-8")
    require(original.count(old) == 1 and old != new, "mutation anchor absent/ambiguous/unchanged")
    data = original.replace(old, new, 1)
    require(data.count(new) == 1 and data.replace(new, old, 1) == original, "whole-byte inverse differs")
    ast.parse(data.decode("utf-8"), filename=edit["file"])
    return data

def mutated_files(source, item):
    require(len(item["edits"]) == 1, "single retarget edit required")
    edit = item["edits"][0]
    name = edit["file"]
    require(name in TARGETS, "nonowned mutation target")
    original = (source / name).read_bytes()
    require(sha(original) == item["before_sha256"] == TARGETS[name], "baseline target differs")
    data = edit_bytes(original, edit)
    require(sha(data) == item["mutated_sha256"], "mutated source pin differs")
    return {name: data}

def qualify(report, observation, code, expected, *, kill):
    problems = []
    outcomes = report.get("outcomes", {})
    if observation.get("exit_status") != code:
        problems.append("control recorder exit mismatch")
    if code != (1 if kill else 0) or report.get("exit_status") != code:
        problems.append("unexpected pytest exit")
    if any(value for key, value in outcomes.items() if key not in {"passed", "failed"}):
        problems.append("collection/error/skip/xfail outcome")
    if report.get("deselected") != 0 or report.get("skips"):
        problems.append("skip or deselection")
    collected = observation.get("collected", [])
    calls = observation.get("calls", [])
    if len(collected) != len(set(collected)) or set(collected) != set(expected):
        problems.append("collected identity differs")
    if len(calls) != len(expected) or {c.get("id") for c in calls} != set(expected):
        problems.append("call identity differs")
    if any(c.get("outcome") not in {"passed", "failed"} for c in calls):
        problems.append("nonterminal call outcome")
    failed = [c for c in calls if c.get("outcome") == "failed"]
    recorded = report.get("failures", [])
    if outcomes.get("passed", 0) != sum(c.get("outcome") == "passed" for c in calls):
        problems.append("passed outcome recorder mismatch")
    if kill:
        if not failed or outcomes.get("failed", 0) != len(failed):
            problems.append("no named assertion failure")
        if any(not c.get("assertion_failure", False) for c in failed):
            problems.append("unexpected exception is not a causal assertion kill")
        if any(f.get("kind") != "failed" or f.get("id") not in {c.get("id") for c in failed} for f in recorded):
            problems.append("unrelated recorded failure")
        if len(recorded) != len(failed):
            problems.append("failure recorder mismatch")
    elif failed or recorded or outcomes.get("passed", 0) != len(expected):
        problems.append("restored baseline is not completely green")
    return problems


def normalize_recorders(report, observation, expected_inventory):
    """Bind relative pytest IDs to observed native item paths; never suffix-match."""
    root = observation.get("pytest_root")
    config = observation.get("pytest_config", {})
    allowed = {".": "pyproject.toml", "tests/safebox": "tests/safebox/pytest.ini"}
    require(root in allowed and config.get("path") == allowed[root], "unqualified pytest root/config")
    require(config["path"] in expected_inventory and bool(re.fullmatch("[0-9a-f]{64}", config.get("sha256", ""))) and config["sha256"] == expected_inventory[config["path"]], "pytest config source identity differs")
    collected = observation.get("collected", [])
    origins = observation.get("node_origins", {})
    require(isinstance(collected, list) and len(collected) == len(set(collected)) and set(origins) == set(collected), "raw node origin bijection differs")
    mapped = {}
    for raw in collected:
        origin = origins[raw]
        path = origin.get("path")
        require(isinstance(path, str) and "\\" not in path and not PurePosixPath(path).is_absolute() and ".." not in PurePosixPath(path).parts and PurePosixPath(path).as_posix() == path, "unsafe node source path")
        require(path in expected_inventory and path.startswith("tests/") and path.endswith(".py") and bool(re.fullmatch("[0-9a-f]{64}", origin.get("sha256", ""))) and origin["sha256"] == expected_inventory[path], "actual node file is not the exact trial source")
        prefix = "" if root == "." else root + "/"
        require(path.startswith(prefix), "actual test is outside observed pytest root")
        filename, sep, suffix = raw.partition("::")
        require(sep and suffix and filename == path[len(prefix):], "raw node path is not relative to actual observed root")
        mapped[raw] = path + "::" + suffix
    require(len(set(mapped.values())) == len(mapped), "canonical node identity collision")
    normal_observation = json.loads(json.dumps(observation))
    normal_observation["raw_to_canonical"] = mapped
    normal_observation["collected"] = [mapped[n] for n in collected]
    for call in normal_observation.get("calls", []):
        require(call.get("id") in mapped, "call missing exact collected origin")
        call["id"] = mapped[call["id"]]
    normal_report = json.loads(json.dumps(report))
    for failure in normal_report.get("failures", []):
        require(failure.get("id") in mapped, "official failure missing exact collected origin")
        failure["id"] = mapped[failure["id"]]
    return normal_report, normal_observation


def proof_documents(control, *, check_original=False):
    values = {}
    for name, item in load(control / "proofs.json")["entries"].items():
        data = base64.b64decode(item["bytes_b64"], validate=True)
        require(sha(data) == item["sha256"], "frozen ROOT proof differs: " + name)
        if check_original:
            path = Path(item["path"]).resolve()
            root = Path("C:/Users/NSDAA/CRYPTO/.cache/continuation-20261024").resolve()
            require(path.is_relative_to(root) and path.is_file() and sha(path.read_bytes()) == item["sha256"], "original ROOT proof differs: " + name)
        values[name] = json.loads(data.decode("utf-8"))
    require(set(values) == {"claim", "owner-coverage", "retarget-candidates", "retarget-causal", "semantic-call-kills", "input-frontier", "graph-control", "count-erratum", "fullgate-qualified", "fullgate-summary", "arm-qualified", "canonical-fullgate-summary", "canonical-fullgate-qualified"}, "ROOT proof inventory differs")
    return values


def source_directories(root, pruned):
    # Count the root explicitly, matching the archived155-directory convention.
    result = ["."]
    for current, directories, _ in os.walk(root, followlinks=False):
        directories[:] = sorted(set(directories) - set(pruned))
        for name in directories:
            path = Path(current) / name
            require(not path.is_symlink(), "source directory symlink")
            result.append(path.relative_to(root).as_posix())
    return sorted(result)


def derive_saved_gate_summary(gate, manifest, proofs, documents, locks, artifact_hashes):
    """Pure re-evaluation of saved actual records; no default or synthetic native result."""
    qualified = proofs["fullgate-qualified"]
    old_summary = proofs["fullgate-summary"]
    require(documents["old-qualified"] == qualified and documents["old-summary"] == old_summary,
            "original full gate documents differ")
    require(qualified["status"] == "GREEN_REQUIRED_FULL_GATE_ONLY" and qualified["source"] == manifest["head"]
            and qualified["files"] == len(manifest["files"]) == 1513
            and qualified["ZIP"] == manifest["archive_sha256"]
            and qualified["all_source_ZIP_image_before_after_held"] is True
            and qualified["zero_fail_error_skip_deselected"] is True, "original source/identity qualification differs")
    require(qualified["summary_sha256"] == artifact_hashes["old-summary"]
            and qualified["native_results_sha256"] == artifact_hashes["native-results"]
            and qualified["raw_A_sha256"] == artifact_hashes["pytest-A-log"]
            and qualified["raw_B_sha256"] == artifact_hashes["pytest-B-log"]
            and qualified["retained_tools_sha256"] == artifact_hashes["tools-log"],
            "original qualified raw provenance differs")
    require(artifact_hashes["adapter"] == "18386003419aa4244039e9c576c347cf634d1390f2cd20054bcd2f9f8e8e2e71",
            "reviewed original resume adapter differs")
    require(old_summary["source"] == manifest["head"] and old_summary["files"] == 1513
            and old_summary["archive_sha256"] == manifest["archive_sha256"]
            and old_summary["source_unchanged_before"] is True and old_summary["source_unchanged_after"] is True
            and old_summary["infra"] == [] and old_summary["verdict"] == "GREEN"
            and old_summary["findings"] == [] and old_summary["acceptance_exit"] == 0,
            "old full gate completion/source proof differs")
    require(documents["running"] == {k: v for k, v in old_summary.items()
            if k not in {"source_unchanged_after", "counts", "native_result_keys", "infra",
                         "verdict", "findings", "notes", "acceptance_exit"}}, "original run-start provenance differs")
    image = qualified["image"]
    require(image == old_summary["image"] == documents["running"]["image"]
            and image == {"tag": "trader-linux-test:c4c2f8cdce5c",
                          "id": "sha256:b04f04597a1f5fc35beac8ef4b61a2d8080135fdaf3740d476cf50b22d3c70ba"},
            "actual retained gate image differs")
    results = documents["native-results"]
    require(set(results) == set(documents["raw-results"]) == {"tools", "pytest-A", "pytest-B"}
            and results == documents["raw-results"], "foreign/missing or non-raw native result")
    require(results["tools"] == old_summary["retained_tools"]["result"]
            and old_summary["retained_tools"]["sha256"] == artifact_hashes["tools-log"],
            "retained tools raw result differs")
    expected_steps = {"tools": {"snapshot", "install", *gate.TOOL_STEPS},
                      "pytest-A": {"snapshot", "install", "pytest-A"},
                      "pytest-B": {"snapshot", "install", "pytest-B"}}
    for name, result in results.items():
        require(result.get("machine") == "x86_64" and result.get("python") == "3.14.8",
                "actual saved native runtime differs: " + name)
        steps = result.get("steps")
        require(isinstance(steps, dict) and set(steps) == expected_steps[name]
                and all(step.get("exit") == 0 for step in steps.values()),
                "saved actual step inventory/exits differ: " + name)
        snap = steps["snapshot"]
        require(snap.get("files") == 1513 and snap.get("directories") == 155
                and snap.get("skipped") == 0, "saved snapshot inventory differs: " + name)
        if name != "tools":
            report = steps[name].get("report")
            require(isinstance(report, dict) and report.get("exit_status") == 0
                    and report.get("outcomes") == {"passed": 39444}
                    and report.get("deselected") == 0 and report.get("skips") == {}
                    and report.get("failures") == [], "saved full leg report differs: " + name)
    require(set(locks) == set(gate.IMAGE_LOCKS)
            and all(locks[name] == manifest["files"][name] for name in gate.IMAGE_LOCKS),
            "gate/source lock inventory differs")
    observed = gate.observe(results)
    findings, notes = gate.compare(observed)
    require(findings == [] and notes == [], "unchanged strict judge rejects saved actual results")
    about = {"label": "P6-SI3-RESUME-FULL-LEGS-20261028",
             "run": "native-full-legs", "head": manifest["head"]}
    require(documents["observed-results"] == gate.observed_results(observed, about),
            "saved observed results differ from unchanged judge")
    require(documents["failures"] == {**about, "failures": gate.failure_evidence(observed)},
            "saved failure evidence differs from unchanged judge")
    counts = gate._counts(results)
    require(counts == old_summary["counts"] == {"pytest-A": {"passed": 39444},
            "pytest-B": {"passed": 39444}}, "actual full leg counts differ")
    return {**about, "image": image, "locks": locks,
            "policy": {"mode": "strict", "allowed_nonwindows_skips": sorted(gate.ALLOWED_NONWINDOWS_SKIPS)},
            "containers": {name: {key: value for key, value in result.items() if key != "steps"}
                | {"durations": {step: outcome.get("seconds") for step, outcome in result["steps"].items()}}
                for name, result in results.items()},
            "counts": counts, "verdict": "GREEN", "findings": findings, "notes": notes,
            "provenance": {"kind": "CANONICAL_COMPANION_REEVALUATED_FROM_SAVED_ACTUAL_RAW",
                "artifact_sha256": artifact_hashes, "source_files": 1513,
                "source_zip_sha256": manifest["archive_sha256"],
                "historical_source_ZIP_image_held_receipt": artifact_hashes["old-qualified"],
                "new_native_runs": 0, "synthetic_native_results": False}}

def requalify_saved_gate(source, proofs, artifacts):
    """Read hash-bound raw evidence and run only frozen stdlib observe/compare."""
    required = {"adapter", "running", "native-results", "old-summary", "old-qualified",
                "tools-log", "pytest-A-log", "pytest-B-log", "observed-results", "failures", "builder"}
    require(set(artifacts) == required, "canonical companion artifact inventory differs")
    root = Path("C:/Users/NSDAA/CRYPTO/.cache/continuation-20261024").resolve()
    raw = {}
    hashes = {}
    for name, ref in artifacts.items():
        path = Path(ref["path"]).resolve()
        require(path.is_relative_to(root) and path.is_file() and not path.is_symlink(),
                "unqualified companion artifact path: " + name)
        data = path.read_bytes()
        require(sha(data) == ref["sha256"], "companion actual raw artifact drift: " + name)
        raw[name], hashes[name] = data, ref["sha256"]
    manifest = load(source.parent / "manifest.json")
    require(manifest["head"] == "76df5bd658edba777eaebcc590b0eb8cbaefd2f5"
            and len(manifest["files"]) == 1513
            and sha((source.parent / "manifest.json").read_bytes()) == "07c8b1f70faa8d92843734765d3f8f21b24f08f8ff77a23c045a4d576558048a"
            and sha((source.parent / "source.zip").read_bytes()) == manifest["archive_sha256"]
            == "c0ef18afdb141165ca7a2cde011d356bc6e09cebe5a588251b674a6d68431260",
            "companion source manifest/ZIP differs")
    verify_pins(source, manifest["files"])
    require(sha((source / "scripts/linux_gate.py").read_bytes())
            == manifest["files"]["scripts/linux_gate.py"]
            == "d669f860a468b49a2e81cbed3cd809e5a639142a9bd433476e3670fa288a4949",
            "frozen strict judge differs")
    gate = gate_module(source)
    require(inventory(source, gate.PRUNED_DIRECTORIES) == manifest["files"], "companion source inventory differs")
    documents = {name: json.loads(raw[name].decode("utf-8")) for name in
                 ("running", "native-results", "old-summary", "old-qualified", "observed-results", "failures")}
    documents["raw-results"] = {}
    for key, name in (("tools", "tools-log"), ("pytest-A", "pytest-A-log"), ("pytest-B", "pytest-B-log")):
        text = raw[name].decode("utf-8")
        require(sum(line.startswith(gate.RESULT_MARKER) for line in text.splitlines()) == 1,
                "missing/ambiguous raw result marker: " + name)
        result = gate.find_result(text)
        require(isinstance(result, dict), "raw actual result missing: " + name)
        documents["raw-results"][key] = result
    locks = {name: sha((source / name).read_bytes()) for name in gate.IMAGE_LOCKS}
    canonical = Path("C:/Users/NSDAA/CRYPTO")
    require(all(sha((canonical / name).read_bytes()) == digest for name, digest in locks.items()),
            "canonical current gate locks differ from frozen source")
    result = derive_saved_gate_summary(gate, manifest, proofs, documents, locks, hashes)
    verify_pins(source, manifest["files"])
    require(sha((source.parent / "source.zip").read_bytes()) == manifest["archive_sha256"]
            and all(sha((canonical / name).read_bytes()) == digest for name, digest in locks.items()),
            "companion source ZIP/current lock drift after raw re-evaluation")
    return result, documents, gate, manifest

def validate_gate_companion(control, source, proofs):
    receipt = proofs["canonical-fullgate-qualified"]
    companion = proofs["canonical-fullgate-summary"]
    require(receipt["status"] == "QUALIFIED_CANONICAL_FULL_GATE_SUMMARY_FROM_SAVED_RAW"
            and receipt["native_runs"] == 0 and receipt["synthetic_native_results"] is False,
            "canonical companion qualification missing")
    entries = load(control / "proofs.json")["entries"]
    require(receipt["canonical_summary_sha256"] == entries["canonical-fullgate-summary"]["sha256"]
            and receipt["original_summary_sha256"] == entries["fullgate-summary"]["sha256"]
            and receipt["original_qualification_sha256"] == entries["fullgate-qualified"]["sha256"],
            "canonical companion proof linkage differs")
    actual, _, _, manifest = requalify_saved_gate(source, proofs, receipt["artifacts"])
    require(companion == actual, "canonical summary differs from actual raw/frozen judge")
    require(receipt["source_head"] == manifest["head"]
            and receipt["source_manifest_sha256"] == sha((source.parent / "manifest.json").read_bytes())
            and receipt["source_zip_sha256"] == manifest["archive_sha256"]
            and receipt["locks"] == actual["locks"] and receipt["image"] == actual["image"]
            and receipt["counts"] == actual["counts"]
            and receipt["frozen_gate_sha256"] == manifest["files"]["scripts/linux_gate.py"],
            "canonical companion source/runtime contract differs")
    return actual
