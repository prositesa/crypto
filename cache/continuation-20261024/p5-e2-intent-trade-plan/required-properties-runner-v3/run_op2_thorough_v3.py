"""One future source-bound OP2-only 10k run through the unchanged official Linux gate.

Usage: python -I this_file.py FINAL_ARCHIVE UNIQUE_LABEL EXPECTED_RUNNER_SHA256
ROOT must review/release exact runner+archive first. Never runs old OP1/OP4 or whole gate.
"""
import ast
import hashlib
import json
import re
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path("C:/Users/NSDAA/CRYPTO")
ARCHIVES = ROOT / ".cache/continuation-20261024/linux-archives"
PFILE = "tests/unit/execution/test_oms_properties.py"
NODE = PFILE + "::test_op2_approved_payload_immutable_and_one_tx1_dispatch"
EXPECTED_NODES = (NODE,)
IMAGE_ALGORITHM_AST = "8c4c609406d660ca0da386293ebb00641c6a55abdf65e5ce62f7ec6b0b6b77e3"
GATE_SHA = "447923da0a2fc5f306e0e4cd4f0c234fde0e2388acdd77b4f23d36e9e9695f4e"
CONFTEST_SHA = "a7b7a5db4160da44cd671c712ba77508f0726dfc67760fc85f4c3f437a8ac55f"
HEADER = re.compile(r"(?m)^(tests/[^\r\n:]+::test_[A-Za-z0-9_]+):[ \t]*$")
ROW = re.compile(r"(?m)^[ \t]*-[ \t]+(\d+) passing,[ \t]+(\d+) failing,[ \t]+and[ \t]+(\d+) invalid test cases[ \t]*$")
STOP = re.compile(r"(?m)^[ \t]*-[ \t]+Stopped because settings\.max_examples=(\d+)[ \t]*$")
TERMINAL = re.compile(r"(?m)^1 passed(?:, \d+ warnings?)? in [0-9]+(?:\.[0-9]+)?s(?: \([^\r\n]*\))?[ \t]*$")
PROPERTY_FUNCTION_AST_SHA = 'a7590f5bf5c997a1a1659784a2c1952cec58f25ca52403cf6cddb78857624289'
EXPECTED_INPUT_SHA = {'tests/unit/execution/oms_property_inputs.py': '76e9e8590dac42f29b6f3060107c9e0dd1cdbbc381755ae997606686462683b8', 'src/trader_domain/exec_machine.py': '5c4344154c974ed991bf606c9051d8034b6e81a3e89fc360dd28ee50b4ae1c06', 'src/trader_domain/exec_plan.py': 'da4531462ba388cfb07c981339b5371674bedc266eecffc6995e250144ab649e'}
EXPECTED_HELPERS = {'C:\\Users\\NSDAA\\CRYPTO\\.cache\\continuation-20261024\\p5-e2-intent-trade-plan\\dev-timing-preparation\\run_whole_pfile_dev_timing_v1.py': '988ad692789ae13b70e04d53f50a00a5fd9cf9b38e7000f1b719b445131e50c5', 'C:\\Users\\NSDAA\\CRYPTO\\.cache\\continuation-20261024\\p5-e2-intent-trade-plan\\required-properties-native-qualification\\qualify_required_properties_v3.py': '6de41ef60773f8b2172ba6444ef8485db1823b0d0555e10f1df0ad37eb5f6dd7', 'C:\\Users\\NSDAA\\CRYPTO\\.cache\\continuation-20261024\\p5-e2-intent-trade-plan\\run_pinned_required_properties.py': 'd359e5bfa3101c30f29df0b767c72178712882b0dfbe3245a8ff8ee142aaf8c3'}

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


def parse_statistics(raw, expected=EXPECTED_NODES):
    headers = list(HEADER.finditer(raw))
    if tuple(expected) != EXPECTED_NODES or tuple(m[1] for m in headers) != EXPECTED_NODES:
        raise ValueError("require exactly the one selected OP2 node block")
    match = headers[0]
    block = raw[match.end():]
    rows, stops = ROW.findall(block), STOP.findall(block)
    if len(rows) != 1 or stops != ["10000"]:
        raise ValueError("require one explicit count triple and settings.max_examples=10000 stop")
    passing, failing, invalid = map(int, rows[0])
    if passing < 10000 or failing != 0:
        raise ValueError("require >=10000 valid passing and explicit zero failing")
    return {NODE: {"passing": passing, "failing": failing, "invalid": invalid,
                   "valid_passing_min10000_proven": True, "settings_max_examples_stop": 10000}}


def qualify_native(raw, summary, expected_files, label):
    lines = [l.removeprefix("LINUX-GATE-RESULT ") for l in raw.splitlines()
             if l.startswith("LINUX-GATE-RESULT ")]
    if len(lines) != 1:
        raise ValueError("one actual native marker required; duplicates or missing markers refuse")
    native = json.loads(lines[0])
    steps = native.get("steps", {})
    if set(steps) != {"snapshot", "install", "pytest-B"}:
        raise ValueError("require the unchanged official three-step leg-B invocation")
    if any(v.get("exit") != 0 for v in steps.values()):
        raise ValueError("every actual native setup/test step must exit zero")
    expected = {"exit_status": 0, "outcomes": {"passed": 1},
                "deselected": 0, "failures": [], "skips": {}}
    if steps["pytest-B"].get("report") != expected:
        raise ValueError("require actual one PASS and no failure/error/skip/deselection")
    if (steps["snapshot"].get("files") != expected_files
            or steps["snapshot"].get("skipped") != 0):
        raise ValueError("native source snapshot count or skip mismatch")
    if (native.get("machine") != "x86_64" or native.get("python") != "3.14.8"):
        raise ValueError("not the current pinned official native runtime")
    if (not isinstance(summary, dict) or summary.get("verdict") != "GREEN"
            or summary.get("label") != label or summary.get("findings") != []
            or summary.get("steps") != steps):
        raise ValueError("fresh real official summary must agree with actual native result")
    if len(TERMINAL.findall(raw)) != 1:
        raise ValueError("exactly one literal one-PASS terminal summary required")
    return native, parse_statistics(raw)


def artifact_state():
    runner = Path(__file__).resolve()
    observed = {name: sha(Path(name)) if Path(name).is_file() else None
                for name in EXPECTED_HELPERS}
    return {"runner": str(runner), "runner_sha256": sha(runner) if runner.is_file() else None,
            "helpers_observed_sha256": observed,
            "helpers_match_reviewed_pins": observed == EXPECTED_HELPERS}


def image_valid(state, identity):
    return bool(state.get("exists") and re.fullmatch(r"sha256:[0-9a-f]{64}", state.get("id", ""))
                and state.get("architecture") == "amd64" and state.get("os") == "linux"
                and state.get("gate_key") == identity["key"])


def final_integrity(before, after, artifacts_before, artifacts_after, expected_runner):
    return bool(after.get("all_source_files_match") and after.get("zip_matches_manifest")
                and before["zip_sha256"] == after.get("zip_sha256")
                and before["manifest_sha256"] == after.get("manifest_sha256")
                and artifacts_before == artifacts_after
                and artifacts_after.get("helpers_match_reviewed_pins")
                and artifacts_after.get("runner_sha256") == expected_runner)


def main():
    if len(sys.argv) != 4:
        raise SystemExit("usage: runner FINAL_ARCHIVE UNIQUE_LABEL EXPECTED_RUNNER_SHA256")
    archive = Path(sys.argv[1]).resolve(strict=True)
    label, expected_runner = sys.argv[2:]
    if archive == ARCHIVES.resolve() or not archive.is_relative_to(ARCHIVES.resolve()):
        raise ValueError("use an existing canonical linux-archives child")
    if re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}", label) is None:
        raise ValueError("invalid official gate label")
    if re.fullmatch(r"[0-9a-f]{64}", expected_runner) is None:
        raise ValueError("explicit ROOT-reviewed runner SHA required")
    artifacts_before = artifact_state()
    if (not artifacts_before["helpers_match_reviewed_pins"]
            or artifacts_before["runner_sha256"] != expected_runner):
        raise ValueError("runner/helper pin mismatch before any native operation")
    manifest = json.loads((archive / "manifest.json").read_text(encoding="utf-8"))
    if re.fullmatch(r"[0-9a-f]{40}", manifest["head"]) is None:
        raise ValueError("committed full source HEAD required")
    source = archive / "source"
    for name, pin in manifest["files"].items():
        path = Path(name)
        if path.is_absolute() or ".." in path.parts or not path.parts or re.fullmatch(r"[0-9a-f]{64}", pin) is None:
            raise ValueError("unsafe manifest path or content hash")
    before = source_state(archive, manifest)
    if not before["all_source_files_match"] or not before["zip_matches_manifest"] or not zip_members_match(archive, manifest):
        raise ValueError("pre-run source and ZIP names/content hashes must match")
    if sha(source / "scripts/linux_gate.py") != GATE_SHA or sha(source / "tests/conftest.py") != CONFTEST_SHA:
        raise ValueError("official gate/profile source changed; re-review")
    for name, expected in EXPECTED_INPUT_SHA.items():
        if sha(source / name) != expected or manifest["files"].get(name) != expected:
            raise ValueError("new lean input or reviewed producer binding mismatch")
    conf = constants(source / "tests/conftest.py")
    if conf["EXAMPLES_BY_PROFILE"]["thorough"] != 10000:
        raise ValueError("do not change the actual native thorough profile")
    gate_values = constants(source / "scripts/linux_gate.py")
    if gate_values["LEG_ENVIRONMENTS"]["B"] != {"PYTHONUTF8": "1", "LANG": "C.UTF-8", "TZ": "UTC"}:
        raise ValueError("official leg-B environment changed")
    module = ast.parse((source / PFILE).read_bytes())
    tests = [n for n in module.body if isinstance(n, ast.FunctionDef) and n.name == NODE.split("::")[1]]
    if len(tests) != 1 or hashlib.sha256(ast.dump(tests[0], include_attributes=False).encode()).hexdigest() != PROPERTY_FUNCTION_AST_SHA:
        raise ValueError("required property/decorators/generators/assertions changed")
    aliases = [n for n in module.body if isinstance(n, ast.ImportFrom)
               and n.module == "tests.unit.execution"
               and any(a.name == "oms_property_inputs" and a.asname == "_op2_cases" for a in n.names)]
    if len(aliases) != 1:
        raise ValueError("this is the NEW lean OP2 path only; never replay the old import path")
    identity = image_identity(source)
    out, gate_dir = archive / label, source / ".cache/linux-gate" / label
    reservation = archive / "E2-OP2-thorough-v3-reservation.json"
    if out.exists() or gate_dir.exists() or reservation.exists():
        raise FileExistsError("no overwritten evidence, appended run, or automatic retry")
    argv = [sys.executable, "-I", str(source / "scripts/linux_gate.py"), "pytest",
            "--leg", "B", "--label", label, "--", "--hypothesis-profile=thorough",
            "--hypothesis-show-statistics", NODE]
    selection = {"source": manifest["head"], "manifest_pins": len(manifest["files"]),
        "manifest_sha256": before["manifest_sha256"], "ZIP_sha256": manifest["archive_sha256"],
        "nodes": [NODE], "argv": argv, "leg": "B", "profile": "thorough",
        "required_valid_passing": 10000, "failing_must_be_explicit_zero": True,
        "settings_max_examples_stop_required": 10000, "runner_SHA_reviewed": expected_runner,
        "artifacts_before": artifacts_before, "official_image": identity,
        "gate_sha256": GATE_SHA, "conftest_sha256": CONFTEST_SHA,
        "property_file_sha256": sha(source / PFILE),
        "lock_sha256": {n:sha(source/n) for n in gate_values["IMAGE_LOCKS"]},
        "Dockerfile_sha256": sha(source / "scripts/linux-runner.Dockerfile"),
        "auto_retry": False, "warmup_runs": 0, "extra_settings_or_seeds": None,
        "actual_worktree_identity_claim": False, "whole_E2_or_phase_acceptance": False,
        "release_owner": "ROOT exact runner/source review before execution; no execution inferred from cache readiness"}
    write_new(reservation, selection)
    out.mkdir()
    before["official_image"] = image_state(identity)
    write_new(out / "selection.json", selection)
    write_new(out / "before.json", before)
    raw_path = out / "run.log"
    process_exit, exception = None, None
    try:
        if not image_valid(before["official_image"], identity):
            raise ValueError("actual pre-run full image ID must already be recorded and pinned")
        with raw_path.open("xb") as log:
            done = subprocess.run(argv, cwd=source, stdout=log, stderr=subprocess.STDOUT, check=False)
        process_exit = done.returncode
    except BaseException as exc:
        exception = type(exc).__name__ + ": " + str(exc)
    try:
        after = source_state(archive, manifest)
    except OSError as exc:
        after = {"integrity_error": type(exc).__name__}
    after["official_image"] = image_state(identity)
    artifacts_after = artifact_state()
    write_new(out / "after.json", after)
    raw = raw_path.read_text(encoding="utf-8", errors="replace") if raw_path.is_file() else ""
    summary_path = gate_dir / "run-0001/summary.json"
    native_log_path = gate_dir / "run-0001/pytest-B.log"
    native, statistics, validation_error, summary = None, None, None, None
    try:
        summary = json.loads(summary_path.read_text(encoding="utf-8"))
        native, statistics = qualify_native(raw, summary, len(manifest["files"]), label)
        inner_native, inner_statistics = qualify_native(native_log_path.read_text(encoding="utf-8"), summary, len(manifest["files"]), label)
        if native != inner_native or statistics != inner_statistics:
            raise ValueError("outer raw and fresh native log disagree")
    except (OSError, ValueError, TypeError, KeyError) as exc:
        validation_error = type(exc).__name__ + ": " + str(exc)
    image_before, image_after = before["official_image"], after["official_image"]
    image_ok = bool(image_valid(image_before, identity) and image_valid(image_after, identity)
                    and image_before["id"] == image_after["id"])
    integrity = final_integrity(before, after, artifacts_before, artifacts_after, expected_runner)
    accepted = bool(process_exit == 0 and exception is None and validation_error is None
                    and native is not None and statistics and image_ok and integrity)
    result = selection | {"process_exit": process_exit, "exception": exception,
        "raw_sha256": sha(raw_path) if raw_path.is_file() else None,
        "before_sha256": sha(out/"before.json"), "after_sha256": sha(out/"after.json"),
        "artifacts_after": artifacts_after, "actual_native_result": native,
        "statistics": statistics, "validation_error": validation_error,
        "gate_summary_sha256": sha(summary_path) if summary_path.is_file() else None,
        "native_log_sha256": sha(native_log_path) if native_log_path.is_file() else None,
        "source_ZIP_manifest_runner_helpers_unchanged": integrity,
        "actual_pre_post_full_image_ID_stable": image_ok,
        "bounded_OP2_only_required_10000_accepted": accepted,
        "historical_full_image_ID_claimed": False, "whole_E2_or_phase_acceptance": False}
    write_new(out / "result.json", result)
    print(json.dumps(result), flush=True)
    return (process_exit if process_exit else (0 if accepted else 1)) if exception is None else 3


if __name__ == "__main__":
    raise SystemExit(main())
