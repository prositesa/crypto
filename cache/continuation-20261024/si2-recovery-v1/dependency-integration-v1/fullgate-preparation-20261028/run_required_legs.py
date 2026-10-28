"""Prepare or resume complete SI2 A/B legs with actual qualified tools reused unchanged.

Default preparation is offline: no Docker, test imports, pytest or native trial.
Execution requires a separate exact-source/helper review and ROOT idle-window release.
Official frozen gate leg_spec/timeouts/run_container/observe/compare stay unchanged.
"""
import argparse
import ast
import copy
import datetime
import hashlib
import importlib.util
import json
import stat
import sys
import traceback
from pathlib import Path

ROOT = Path("C:/Users/NSDAA/CRYPTO")
BASE = Path(__file__).resolve().parent
ARCHIVE = ROOT / ".cache/continuation-20261024/linux-archives/P6-SI2-SI3-UNION-SOURCE-20261028"
SOURCE = ARCHIVE / "source"
HEAD = "963285a5e2bd86be6ff7e4a7757f041686d5b7f2"
MANIFEST_SHA = "19af2af71e61c288ad4b06b6d706a4fb9d5ecaec84e92ad58fa8229d5a302dc0"
ZIP_SHA = "418d66439197d8f6a3dec5e850409a0aeda29221d4fb1d722988f47a1da431c1"
GATE_SHA = "d669f860a468b49a2e81cbed3cd809e5a639142a9bd433476e3670fa288a4949"
TOOLS_DIRECTORY = ARCHIVE / "P6-SI2-SI3-UNION-TOOLS-20261028"
TOOLS_SHA = "fd72d92f0277acbe37d0ec1aacbc2f963dbca94be483db8fc06c91df397f6c99"
TOOLS_JSON_SHA = "2dd9723aef82dd3e61e250926f3da0eff79922e9b4e14656740c939af16e15c6"
TOOLS_QUALIFIED_SHA = "38c6d8c400998e0f8d295d1728c315040de92fb0ccb2a810d2fb1c82ca982464"
UNION_REVIEW = BASE.parent / "review-by-root.json"
UNION_REVIEW_SHA = "fcba1c3c0451e730f0fdd0db4963cdb6a125a2c7d3e57c3cf422f3d53f602cf7"
EXPECTED_IMAGE = "sha256:b04f04597a1f5fc35beac8ef4b61a2d8080135fdaf3740d476cf50b22d3c70ba"
EXPECTED_TAG = "trader-linux-test:c4c2f8cdce5c"
LABEL = "P6-SI2-FULL-LEGS-20261028"
PRUNED = frozenset({".git", ".venv", ".cache", "_wf", ".pytest_cache", ".hypothesis", ".import_linter_cache", "__pycache__", ".mypy_cache", ".ruff_cache"})

def require(condition, message):
    if not condition:
        raise ValueError(message)

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def load(path):
    return json.loads(path.read_text(encoding="utf-8"))

def save(path, value):
    path.write_text(json.dumps(value, indent=2, ensure_ascii=True) + "\n", encoding="utf-8", newline="\n")

def source_inventory():
    found = {}
    for current, directories, names in SOURCE.walk(top_down=True):
        directories[:] = sorted(set(directories) - PRUNED)
        require(not any((current / name).is_symlink() for name in directories), "source directory symlink")
        for name in sorted(names):
            path = current / name
            require(stat.S_ISREG(path.stat(follow_symlinks=False).st_mode), "source nonregular file")
            found[path.relative_to(SOURCE).as_posix()] = sha(path)
    return found

def load_gate():
    spec = importlib.util.spec_from_file_location("si2_full_frozen_gate", SOURCE / "scripts/linux_gate.py")
    require(spec is not None and spec.loader is not None, "frozen gate import spec")
    gate = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = gate
    spec.loader.exec_module(gate)
    return gate

def input_identity(helper_sha):
    require(sha(Path(__file__)) == helper_sha, "adapter control identity changed")
    require(sha(ARCHIVE / "manifest.json") == MANIFEST_SHA, "source manifest changed")
    manifest = load(ARCHIVE / "manifest.json")
    require(manifest["head"] == HEAD and len(manifest["files"]) == 1530, "source head/inventory mismatch")
    require(sha(ARCHIVE / "source.zip") == ZIP_SHA == manifest["archive_sha256"], "source ZIP changed")
    require(source_inventory() == manifest["files"], "complete source inventory/hash mismatch")
    require(sha(SOURCE / "scripts/linux_gate.py") == GATE_SHA, "official gate changed")
    require(sha(TOOLS_DIRECTORY / "run.log") == TOOLS_SHA, "actual retained tools log changed")
    require(sha(TOOLS_DIRECTORY / "official-result.json") == TOOLS_JSON_SHA, "actual tools parsed result changed")
    require(sha(TOOLS_DIRECTORY / "qualified.json") == TOOLS_QUALIFIED_SHA, "tools source/image qualification changed")
    require(sha(UNION_REVIEW) == UNION_REVIEW_SHA, "independent source union review changed")
    review = load(UNION_REVIEW)
    require(review["status"] == "CLOSED" and review["findings_count"] == 0 and review["source_head"] == HEAD and review["archive_sha256"] == ZIP_SHA, "source union review is not qualified")
    return manifest

def retained_tools(gate):
    parsed = gate.find_result((TOOLS_DIRECTORY / "run.log").read_text(encoding="utf-8"))
    require(parsed == load(TOOLS_DIRECTORY / "official-result.json"), "actual tools marker and saved parsed result differ")
    require(parsed["machine"] == "x86_64" and parsed["python"] == "3.14.8", "retained tools platform differs")
    steps = parsed["steps"]
    require(set(steps) == {"snapshot", "install", *gate.TOOL_STEPS}, "incomplete actual tools result")
    require(steps["snapshot"]["files"] == 1530 and steps["snapshot"]["skipped"] == 0, "retained tools snapshot differs")
    require(all(step["exit"] == 0 for step in steps.values()), "retained tools not completely green")
    qualified = load(TOOLS_DIRECTORY / "qualified.json")
    require(qualified["acceptance_exit"] == 0 and qualified["source_manifest_zip_control_image_before_after_exact"] is True, "tools identity proof not qualified")
    require(qualified["source_head"] == HEAD and qualified["manifest_sha256"] == MANIFEST_SHA and qualified["archive_sha256"] == ZIP_SHA, "tools source binding differs")
    require(qualified["image_tag"] == EXPECTED_TAG and qualified["image_id"] == EXPECTED_IMAGE, "tools image binding differs")
    return parsed

def complete_leg_problems(name, native, process_exit):
    problems = []
    steps = native.get("steps", {})
    snapshot = steps.get("snapshot", {})
    if native.get("machine") != "x86_64" or native.get("python") != "3.14.8" or snapshot.get("files") != 1530 or snapshot.get("skipped") != 0:
        problems.append(name + ": native runtime/source snapshot identity is unqualified")
    if set(steps) != {"snapshot", "install", name}:
        problems.append(name + ": official complete-leg step shape differs")
    report = steps.get(name, {}).get("report")
    if not isinstance(report, dict) or report.get("deselected") != 0:
        problems.append(name + ": complete unselected suite report/zero deselection missing")
    expected_exit = 0 if steps and all(step.get("exit") == 0 for step in steps.values()) else 1
    if process_exit != expected_exit:
        problems.append(name + ": container process exit differs from actual official step exits")
    return problems

def pure_complete_leg_controls():
    name = "pytest-A"
    baseline = {"machine": "x86_64", "python": "3.14.8", "steps": {
        "snapshot": {"exit": 0, "files": 1530, "skipped": 0}, "install": {"exit": 0},
        name: {"exit": 0, "report": {"deselected": 0}}}}
    require(not complete_leg_problems(name, baseline, 0), "complete-leg positive control")
    trials = []
    deselected = copy.deepcopy(baseline); deselected["steps"][name]["report"]["deselected"] = 1; trials.append((deselected, 0))
    wrong_python = copy.deepcopy(baseline); wrong_python["python"] = "3.14.9"; trials.append((wrong_python, 0))
    wrong_machine = copy.deepcopy(baseline); wrong_machine["machine"] = "aarch64"; trials.append((wrong_machine, 0))
    wrong_files = copy.deepcopy(baseline); wrong_files["steps"]["snapshot"]["files"] = 1529; trials.append((wrong_files, 0))
    skipped_source = copy.deepcopy(baseline); skipped_source["steps"]["snapshot"]["skipped"] = 1; trials.append((skipped_source, 0))
    wrong_shape = copy.deepcopy(baseline); wrong_shape["steps"]["unqualified-step"] = {"exit": 0}; trials.append((wrong_shape, 0))
    trials.extend([(baseline, 137), (baseline, 1)])
    for native, process_exit in trials:
        require(bool(complete_leg_problems(name, native, process_exit)), "complete-leg negative control")
    return {"positive": 1, "negative": len(trials), "synthetic_only_no_native": True}

def pure_judge_controls(gate):
    def document():
        setup = {name: {"exit": 0} for name in gate.SETUP_STEPS}
        data = {"tools": {"steps": {**copy.deepcopy(setup), **{name: {"exit": 0} for name in gate.TOOL_STEPS}}}}
        for leg in gate.LEGS:
            data["pytest-" + leg] = {"steps": {**copy.deepcopy(setup), "pytest-" + leg: {"exit": 0, "report": {
                "exit_status": 0, "outcomes": {"passed": gate.PASSED_FLOOR}, "deselected": 0, "failures": [], "skips": {}}}}}
        return data
    findings, _ = gate.compare(gate.observe(document()))
    require(not findings, "pure full-judge positive control")
    trials = []
    missing = document(); del missing["pytest-B"]; trials.append(("missing full leg", missing))
    failed_tool = document(); failed_tool["tools"]["steps"]["ruff-check"]["exit"] = 1; trials.append(("failed retained tool", failed_tool))
    below_floor = document(); below_floor["pytest-A"]["steps"]["pytest-A"]["report"]["outcomes"]["passed"] -= 1; trials.append(("incomplete full suite", below_floor))
    skipped = document(); skipped["pytest-B"]["steps"]["pytest-B"]["report"]["skips"] = {"unqualified synthetic skip": 1}; trials.append(("unqualified skip", skipped))
    failure = document(); failure["pytest-A"]["steps"]["pytest-A"]["report"]["failures"] = [{"id": "tests/synthetic.py::test_failure", "kind": "failed", "fingerprint": "synthetic", "lines": ["AssertionError"]}]; trials.append(("actual assertion failure", failure))
    for name, data in trials:
        findings, _ = gate.compare(gate.observe(data))
        require(bool(findings), "pure full judge failed to reject " + name)
    return {"positive": 1, "negative": len(trials), "synthetic_only_no_native": True}

def preparation():
    helper_sha = sha(Path(__file__))
    manifest = input_identity(helper_sha)
    gate = load_gate()
    require(gate.PRUNED_DIRECTORIES == PRUNED, "official source inventory rules changed")
    require(gate.LEGS == ("A", "B"), "official complete leg definition changed")
    require(gate.runner_tag("amd64", SOURCE)[0] == EXPECTED_TAG, "source runner tag/key differs")
    tools = retained_tools(gate)
    ast.parse(Path(__file__).read_text(encoding="utf-8"), filename=str(Path(__file__)))
    controls = pure_judge_controls(gate)
    input_identity(helper_sha)
    return {"schema": "si2-full-legs-preparation-v1", "status": "PREPARED_STATIC_ONLY_HOLD_DOCKER", "adapter_sha256": helper_sha,
            "source_head": HEAD, "source_pins": len(manifest["files"]), "source_manifest_sha256": MANIFEST_SHA, "source_zip_sha256": ZIP_SHA,
            "official_gate_sha256": GATE_SHA, "expected_image": {"tag": EXPECTED_TAG, "id": EXPECTED_IMAGE},
            "expected_runtime": {"python": tools["python"], "machine": tools["machine"], "platform": "linux/amd64"},
            "retained_tools": {"raw_log_sha256": TOOLS_SHA, "parsed_result_sha256": TOOLS_JSON_SHA, "qualification_sha256": TOOLS_QUALIFIED_SHA,
                               "actual_result_preserved": True, "rerun_authorized": False},
            "source_union_review_sha256": UNION_REVIEW_SHA, "pure_judge_controls": controls, "pure_complete_leg_controls": pure_complete_leg_controls(),
            "native_runs": 0, "selectors": [], "scope": "complete original A/B legs; original strict observe/compare; actual current tools reused on identical1530inputs",
            "hold": "No Docker before ROOT independent helper review, separate exact release and idle window after ROOT P5 profiling.",
            "not_acceptance": "No native gate, mutation, merge, source/full-SI2/P6/release completion."}

def checked_receipt(release, key):
    record = release[key]
    path = Path(record["path"]).resolve()
    require(path.is_relative_to((ROOT / ".cache/continuation-20261024").resolve()), "receipt outside canonical cache")
    require(sha(path) == record["sha256"], "release receipt identity changed: " + key)
    return load(path)

def execute(release_path):
    prepared = preparation()
    release_path = release_path.resolve()
    require(release_path.is_relative_to(BASE.resolve()), "ROOT native release must be saved in this preparation folder")
    release_sha = sha(release_path)
    release = load(release_path)
    require(release["schema"] == "si2-full-legs-release-v1" and release["native_execution_authorized"] is True and release["ROOT_idle_window_released"] is True,
            "ROOT review/profile idle-window native release absent")
    for name in ("adapter_sha256", "source_head", "source_manifest_sha256", "source_zip_sha256"):
        require(release[name] == prepared[name], "release binding differs: " + name)
    review = checked_receipt(release, "independent_review")
    require(review["status"] == "CLOSED" and review["findings_count"] == 0 and review["adapter_sha256"] == prepared["adapter_sha256"], "adapter review not closed on exact helper")
    gate = load_gate()
    require(gate._image_exists(EXPECTED_TAG) and gate._image_id(EXPECTED_TAG) == EXPECTED_IMAGE, "pinned qualified tools image unavailable/different; never build or download")
    tools = retained_tools(gate)
    run_dir = BASE / "native-full-legs"
    run_dir.mkdir(exist_ok=False)
    save(BASE / "prepared-at-execution.json", prepared)
    start = {"label": LABEL, "head": HEAD, "source_manifest_sha256": MANIFEST_SHA, "source_zip_sha256": ZIP_SHA, "source_pins": 1530,
             "adapter_sha256": prepared["adapter_sha256"], "release_sha256": release_sha,
             "image": {"tag": EXPECTED_TAG, "id": EXPECTED_IMAGE}, "source_unchanged_before": True,
             "started_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(), "selectors": [],
             "retained_tools": {"path": str(TOOLS_DIRECTORY / "run.log"), "sha256": TOOLS_SHA, "parsed_result_sha256": TOOLS_JSON_SHA,
                                "qualification_sha256": TOOLS_QUALIFIED_SHA, "reused_not_reexecuted": True}}
    save(BASE / "running.json", start)
    print(json.dumps(start), flush=True)
    results = {"tools": tools}
    outcomes = {}
    summary = {**start, "run": run_dir.name,
               "locks": {name: sha(SOURCE / name) for name in gate.IMAGE_LOCKS},
               "policy": {"mode": "strict", "allowed_nonwindows_skips": sorted(gate.ALLOWED_NONWINDOWS_SKIPS)},
               "verdict": "INFRA", "findings": [], "notes": [], "acceptance_exit": gate.EXIT_INFRA}
    try:
        jobs = {"pytest-" + leg: (gate.leg_spec(EXPECTED_IMAGE, LABEL, leg), gate.PYTEST_TIMEOUT_S) for leg in gate.LEGS}
        outcomes = gate._run_parallel(jobs, run_dir)
        infra = gate._infra_problems(outcomes)
        for name, outcome in outcomes.items():
            if not isinstance(outcome, gate.ContainerOutcome) or outcome.result is None:
                continue
            native = outcome.result
            results[name] = native
            save(run_dir / (name + ".official-result.json"), native)
            infra.extend(complete_leg_problems(name, native, outcome.exit_code))
        save(BASE / "native-results.json", results)
        summary["infra"] = infra
        if infra:
            summary.update(verdict="INFRA", findings=infra, acceptance_exit=gate.EXIT_INFRA)
        else:
            observed = gate.observe(results)
            findings, notes = gate.compare(observed)
            about = {"label": LABEL, "run": run_dir.name, "head": HEAD}
            save(BASE / "observed-results.json", gate.observed_results(observed, about))
            save(BASE / "failures.json", {**about, "failures": gate.failure_evidence(observed)})
            summary.update(verdict="RED" if findings else "GREEN", findings=findings, notes=notes,
                           acceptance_exit=gate.EXIT_RED if findings else gate.EXIT_GREEN)
    except BaseException as exc:
        summary.update(verdict="INFRA", findings=["adapter exception: " + type(exc).__name__ + ": " + str(exc)], acceptance_exit=gate.EXIT_INFRA)
        (BASE / "host-failure.log").write_text(traceback.format_exc(), encoding="utf-8")
    finally:
        # OFFICIAL gate-compatible container metadata/counts, derived from actual native results.
        summary["containers"] = {name: {k: v for k, v in native.items() if k != "steps"}
                                 | {"durations": {step: value.get("seconds") for step, value in native.get("steps", {}).items()}}
                                 for name, native in results.items()}
        summary["counts"] = gate._counts(results)
        summary["native_processes"] = {name: {"exit_code": outcome.exit_code, "timed_out": outcome.timed_out}
                                       for name, outcome in outcomes.items() if isinstance(outcome, gate.ContainerOutcome)}
        try:
            input_identity(prepared["adapter_sha256"])
            require(sha(release_path) == release_sha, "ROOT release changed during execution")
            checked_receipt(release, "independent_review")
            require(gate._image_id(EXPECTED_TAG) == EXPECTED_IMAGE, "qualified image changed after execution")
            require(results["tools"] == tools == retained_tools(gate), "retained actual tools result changed")
            summary["source_manifest_zip_image_control_tools_review_release_before_after_exact"] = True
            summary["source_unchanged_after"] = True
        except BaseException as exc:
            summary["verdict"] = "UNQUALIFIED_SOURCE_IDENTITY"
            summary["findings"].append("final identity: " + str(exc))
            summary["acceptance_exit"] = 1
            summary["source_unchanged_after"] = False
        save(BASE / "native-results.json", results)
        save(BASE / "summary.json", summary)
        print(json.dumps(summary), flush=True)
    return summary["acceptance_exit"]

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("prepare", "execute"))
    parser.add_argument("--report", type=Path)
    parser.add_argument("--release", type=Path)
    args = parser.parse_args()
    if args.mode == "prepare":
        require(args.report is not None and args.release is None, "prepare requires report only")
        report = args.report.resolve()
        require(report.is_relative_to(BASE.resolve()) and not report.exists(), "new preparation report inside exact helper folder required")
        prepared = preparation()
        save(report, prepared)
        print(json.dumps({"status": prepared["status"], "adapter_sha256": prepared["adapter_sha256"], "report_sha256": sha(report),
                          "pure_controls": prepared["pure_judge_controls"], "native_runs": 0}), flush=True)
        return 0
    require(args.release is not None and args.report is None, "execute requires separate ROOT release only")
    return execute(args.release)

if __name__ == "__main__":
    raise SystemExit(main())
