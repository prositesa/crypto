"""Preflight or explicitly released SI2 strict mutation execution. Defaults to no native run.

preflight ARCHIVE --report FILE
execute ARCHIVE --release FILE --label LABEL

ARCHIVE contains source/, manifest.json. Execution release must bind the complete
helper bundle, original payload, source manifest, reviewed preflight and actual strict
GREEN full-gate summary. The source archive and six historical target bytes stay frozen.
"""
import argparse
import ast
import json
import re
import sys
import traceback
import zipfile
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from si2_common import (BUNDLE, PAYLOAD_SHA, TARGETS, gate_module, inventory, load,
                        mutated_files, payload_at, qualify, require, selector_ast,
                        sha, verify_pins, write_json, contracts_at, causal_contract_checks, node_matches)

from r6_support import (R6_BUNDLE as BUNDLE, OLD_BUNDLE, POLICY_SHA, OLD_RUN, contracts_checked, validate_seal, initial_source_pins)

HERE = Path(__file__).resolve().parent
INPUT = HERE
CANONICAL = Path("C:/Users/NSDAA/CRYPTO")
CACHE = CANONICAL / ".cache/continuation-20261024"
PLAN_SHA = "fef05b2e40ea02e62e37617df66406fcff3d31e87b0574bfb7145f1d9bbddd9d"

def bundle_pins():
    return {name: sha((HERE / name).read_bytes()) for name in BUNDLE}

def contained(path, root, what):
    path = path.resolve()
    require(path.is_relative_to(root.resolve()), what + " outside permitted cache")
    return path

def qualified_gate_runtime(full_gate, tag, image_id):
    require(full_gate["image"]["tag"] == tag and full_gate["image"]["id"] == image_id,
            "current runner tag/image ID differs from the qualified authoritative gate")
    containers = full_gate["containers"]
    require(set(containers) == {"tools", "pytest-A", "pytest-B"}, "full gate containers missing")
    versions = {x["python"] for x in containers.values()}
    machines = {x["machine"] for x in containers.values()}
    require(len(versions) == 1 and bool(re.fullmatch(r"3\.14\.[0-9]+", next(iter(versions)))), "qualified gate exact Python patch is missing or inconsistent")
    require(machines == {"x86_64"}, "qualified gate must be native Linux x86_64")
    return {"python": next(iter(versions)), "machine": "x86_64", "platform": "linux", "docker_platform": "linux/amd64"}

def runtime_contract_checks():
    original = {"image": {"tag": "pinned:tag", "id": "sha256:qualified"},
                "containers": {k: {"python": "3.14.8", "machine": "x86_64"} for k in ("tools", "pytest-A", "pytest-B")}}
    require(qualified_gate_runtime(original, "pinned:tag", "sha256:qualified")["python"] == "3.14.8", "runtime positive selfcheck")
    rejected = 0
    for tag, image_id, field, replacement in [
        ("retagged:tag", "sha256:qualified", None, None),
        ("pinned:tag", "sha256:different", None, None),
        ("pinned:tag", "sha256:qualified", "python", "3.14.9"),
        ("pinned:tag", "sha256:qualified", "machine", "aarch64"),
    ]:
        document = json.loads(json.dumps(original))
        if field is not None:
            document["containers"]["pytest-B"][field] = replacement
        try:
            qualified_gate_runtime(document, tag, image_id)
        except ValueError:
            rejected += 1
    require(rejected == 4, "runtime negative selfchecks")
    return {"positive": 1, "negative": rejected, "native_runs": 0}

def static_contract_checks():
    expected = ["tests/x.py::test_control"]
    green = {"exit_status": 0, "outcomes": {"passed": 1}, "deselected": 0, "failures": [], "skips": {}}
    observation = {"exit_status": 0, "collected": expected, "calls": [{"id": expected[0], "outcome": "passed", "assertion_failure": False}]}
    require(not qualify(green, observation, 0, expected, kill=False), "selfcheck legitimate green")
    red = {"exit_status": 1, "outcomes": {"failed": 1}, "deselected": 0,
           "failures": [{"id": expected[0], "kind": "failed"}], "skips": {}}
    red_observation = {"exit_status": 1, "collected": expected, "calls": [{"id": expected[0], "outcome": "failed", "assertion_failure": True}]}
    require(not qualify(red, red_observation, 1, expected, kill=True), "selfcheck legitimate assertion kill")
    invalid = [
        (red, {**red_observation, "calls": [{"id": expected[0], "outcome": "failed", "assertion_failure": False}]}, 1, "RuntimeError call cannot kill"),
        ({**red, "outcomes": {"failed": 1, "error": 1}}, red_observation, 1, "setup/teardown error cannot kill"),
        ({**red, "outcomes": {"failed": 1, "collect": 1}}, red_observation, 1, "collection error cannot kill"),
        ({**red, "outcomes": {"failed": 1, "skipped": 1}}, red_observation, 1, "skip cannot kill"),
        ({**red, "deselected": 1}, red_observation, 1, "deselection cannot kill"),
        (red, {**red_observation, "collected": []}, 1, "missing collection cannot kill"),
        (red, {**red_observation, "calls": []}, 1, "missing call cannot kill"),
        ({**red, "failures": [{"id": "tests/foreign.py::test_foreign", "kind": "failed"}]}, red_observation, 1, "unrelated failure cannot kill"),
        ({**red, "failures": [{"id": expected[0], "kind": "collect"}]}, red_observation, 1, "wrong failure kind cannot kill"),
        (red, red_observation, 5, "no-tests/infra exit cannot kill"),
        (red, {**red_observation, "exit_status": 0}, 1, "control recorder exit mismatch cannot kill"),
        ({**red, "outcomes": {"failed": 1, "passed": 99}}, red_observation, 1, "recorder count mismatch cannot kill"),
        (green, observation, 0, "surviving mutation cannot kill"),
    ]
    for report, observed, code, label in invalid:
        require(bool(qualify(report, observed, code, expected, kill=True)), "selfcheck " + label)
    return {"positive": 2, "negative": len(invalid), "native_pytest_executed": False}

def preflight(archive):
    archive = contained(archive, CACHE, "archive")
    source = archive / "source"
    manifest_path = archive / "manifest.json"
    manifest = load(manifest_path)
    pins = manifest["files"]
    require(isinstance(pins, dict) and len(pins) > 1000, "complete frozen manifest required")
    require(bool(re.fullmatch("[0-9a-f]{40}", manifest["head"])), "full source commit required")
    for name, digest in pins.items():
        require(not Path(name).is_absolute() and ".." not in Path(name).parts and "\\" not in name, "unsafe manifest path")
        require(bool(re.fullmatch("[0-9a-f]{64}", digest)), "invalid source pin")
    verify_pins(source, pins)
    initial_source_pins(source, pins)
    archive_zip = archive / "source.zip"
    require(sha(archive_zip.read_bytes()) == manifest["archive_sha256"], "frozen source ZIP hash differs")
    with zipfile.ZipFile(archive_zip) as package:
        file_entries = [entry for entry in package.infolist() if not entry.is_dir()]
        require(len(file_entries) == len(pins) and {e.filename for e in file_entries} == set(pins), "source ZIP entry inventory differs")
        for entry in file_entries:
            require(sha(package.read(entry)) == pins[entry.filename], "source ZIP content differs: " + entry.filename)
    # Import only the frozen stdlib-only runner after its source pin has been verified.
    gate = gate_module(source)
    require(inventory(source, gate.PRUNED_DIRECTORIES) == pins, "source inventory differs from manifest")
    require(sha((CANONICAL / ".cache/si-design/PLAN.md").read_bytes()) == PLAN_SHA, "effective SI plan changed; requalify scope")
    payload, original_selectors = payload_at(INPUT / "payload.json")
    contracts, payload, selectors = contracts_checked(HERE, source, payload, archive)
    require(sha((HERE / "root-r3-contract-disposition-v1.json").read_bytes()) == contracts["root_disposition_sha256"], "ROOT R3 disposition drift")
    retained_path = contained(Path(contracts["retained_baseline"]["path"]), CACHE, "retained baseline")
    require(sha(retained_path.read_bytes()) == contracts["retained_baseline"]["sha256"], "retained baseline input drift")
    retained = load(retained_path)["collected"]
    require(len(retained) == 228 and sorted([n for n in retained if any(node_matches(n, q) for q in selectors)] + ["tests/safebox/test_deny_entry_casefold.py::test_permanent_deny_matches_uppercase_path"]) == contracts["effective_expected_ids"], "retained source-bound effective baseline IDs differ")
    require(all(pins.get(name) == digest for name, digest in TARGETS.items()), "original six target pins changed; requalify payload")
    for name in BUNDLE:
        if name.endswith(".py"):
            ast.parse((HERE / name).read_text(encoding="utf-8"), filename=name)
    for selector in selectors:
        selector_ast(source, selector)
    edits = []
    for item in payload["mutations"]:
        changed = mutated_files(source, item)
        edits.append({"id": item["id"], "selectors": item["tests"],
                      "mutated_target_sha256": {name: sha(data) for name, data in changed.items()}})
    verify_pins(source, pins)
    resume = None
    if (HERE / "resume-seal-r6.json").is_file():
        sealed = load(HERE / "resume-seal-r6.json")
        resumed = validate_seal(HERE, sealed, manifest, contracts)
        resume = {"retained_mutation_trials":len(resumed["completed"]), "missing_mutation_trials":len(resumed["missing"]),
                  "new_native_trials":len(resumed["missing"])+2, "retained_current_source_baseline_nodes":180,
                  "resume_seal_sha256":sha((HERE / "resume-seal-r6.json").read_bytes()),
                  "original_R3_host_qualified":"ABSENT", "old_whole_attempt":"RED_OR_UNQUALIFIED",
                  "old_R3_footer":"MISSING", "old_source_components":39, "current_source_components":5}
    require(sha((HERE / "continuation-policy-r6.json").read_bytes()) == POLICY_SHA, "Root recovery policy changed")
    return {"identity_policy_sha256":POLICY_SHA, "old_r3_bundle":OLD_BUNDLE, "resumption":resume,
            "resume_seal_sha256":resume["resume_seal_sha256"] if resume else None, "schema": "si2-strict-linux-controller-preflight-v1", "status": "STATIC_ONLY_NATIVE_NOT_EXECUTED",
            "source_head": manifest["head"], "source_manifest_sha256": sha(manifest_path.read_bytes()),
            "source_pins": len(pins), "source_zip_sha256": manifest["archive_sha256"], "payload_sha256": PAYLOAD_SHA, "bundle": bundle_pins(),
            "effective_si_plan_sha256": PLAN_SHA, "source_gate_sha256": pins["scripts/linux_gate.py"],
            "literal_selectors": selectors, "original_literal_selectors": original_selectors, "reserved_request_parametrize": [], "mutations": edits,
            "contracts_sha256": sha((HERE / "contracts-r6.json").read_bytes()), "expected_node_ids": contracts["effective_expected_ids"],
            "r3_contract_checks": causal_contract_checks(contracts), "root_disposition_sha256": contracts["root_disposition_sha256"],
            "controller_contract_checks": static_contract_checks(), "qualified_runtime_contract_checks": runtime_contract_checks(),
            "native_ready": False,
            "limits": ["Static validation only: parameter IDs remain pytest-validated at baseline.",
                       "Target supplied for preflight may be historical; execution requires newly source-bound authoritative gate and independent review.",
                       "No gate, mutation, full-SI2, P6 or release credit is granted.",
                       "Only six exact historical target pins are supported; a target delta needs a new reviewed payload qualification."],
            "execution_contract": {"rounds": 2, "mutants_per_round": 44, "baseline": "Retained source-qualified R5 pristine180; missing restored-r1 BEFORE round2; same180 restored-r2",
                                   "kill": "Strict assertions except exact M01 ancillary noncredited and separately approved X17 both typed-refusal CALLs; zero errors/skips/deselection",
                                   "identity": "SOURCE endpoints; full actual WORK1531/type/dirs/inverse and manifest/ZIPmembers/all8controls before/after each trial; restore finally; unused SOURCE transient drift detection explicitly dropped",
                                   "isolation": "official ContainerSpec/run_container slot and offline prepare; readonly source/control/input/archive; uid1000/networknone/ext4 scratch",
                                   "execution_requires": "source/bundle-bound CLOSED independent review receipt and actual GREEN strict full-gate summary"}}

def bound_receipt(release, key):
    spec = release[key]
    path = contained(Path(spec["path"]), CACHE, key)
    require(sha(path.read_bytes()) == spec["sha256"], key + " receipt bytes changed")
    return load(path)

def execute(archive, release_path, label):
    require(bool(re.fullmatch("[A-Za-z0-9_-]{1,80}", label)), "invalid label")
    prepared = preflight(archive)
    release_path = contained(release_path, CACHE, "execution release")
    release = load(release_path)
    require(release["status"] == "RELEASED_AFTER_INDEPENDENT_REVIEW", "ROOT execution release missing")
    for key in ("source_head", "source_manifest_sha256", "source_zip_sha256", "payload_sha256", "bundle", "contracts_sha256", "root_disposition_sha256", "identity_policy_sha256", "resume_seal_sha256", "old_r3_bundle"):
        require(release[key] == prepared[key], "release does not bind " + key)
    require(prepared["resumption"] is not None and prepared["resumption"]["retained_mutation_trials"] == 44
            and prepared["resumption"]["missing_mutation_trials"] == 44, "sealed complete44 round1 contributions required")
    require(release.get("remaining_mutation_trials") == 44 and release.get("required_mutation_obligations") == 88,
            "Root missing-only scope differs")
    review = bound_receipt(release, "independent_review")
    require(review.get("identity_policy_sha256") == POLICY_SHA
            and review.get("resume_seal_sha256") == prepared["resume_seal_sha256"], "integrated review does not bind actual recovery seal/policy")
    require(review["status"] == "CLOSED" and review["findings_count"] == 0 and review["bundle"] == prepared["bundle"], "controller review is not closed on exact bundle")
    require(review.get("contracts_sha256") == prepared["contracts_sha256"] and review.get("source_head") == prepared["source_head"], "review does not bind R3 contracts/source")
    require(review.get("exact_X17_terminal_frame_line") == release.get("exact_X17_terminal_frame_line") == 478
            and review.get("retained_current_source_baseline_nodes") == release.get("retained_current_source_baseline_nodes") == 180, "exact frame478 and current-source baseline reuse not jointly reviewed/released")
    semantic = "APPROVED_EXACT_TYPED_REFUSAL_CONTRACT_BREACH"
    require(release.get("semantic_adjudication", {}).get("X17") == semantic and review.get("semantic_adjudication", {}).get("X17") == semantic, "X17 exact semantic adjudication must be separately reviewed and released")
    # Old-source full gate qualifies identical native image/runtime/locks ONLY.
    runtime_binding = bound_receipt(release, "runtime_environment_binding")
    require(runtime_binding["source_head"] == "963285a5e2bd86be6ff7e4a7757f041686d5b7f2"
            and runtime_binding["source_manifest_sha256"] == "19af2af71e61c288ad4b06b6d706a4fb9d5ecaec84e92ad58fa8229d5a302dc0"
            and runtime_binding["status"] == "QUALIFIED_AUTHORITATIVE_GATE_GREEN" and runtime_binding["source_before_after_exact"] is True, "old runtime qualification differs")
    full_gate = bound_receipt(runtime_binding, "summary")
    require(full_gate["verdict"] == "GREEN" and not full_gate["findings"] and full_gate["policy"]["mode"] == "strict"
            and set(full_gate["containers"]) == {"tools", "pytest-A", "pytest-B"}
            and all(full_gate["counts"]["pytest-" + leg] == {"passed":39948} for leg in ("A", "B")), "old actual runtime full gate differs")
    launch = bound_receipt(release, "updated_authoritative_gate_launch")
    require(launch["authority"] == "ROOT" and launch["status"] == "RELEASED_ORIGINAL_AUTHORITATIVE_GATE_ON_CHANGED_FINAL_SOURCE"
            and launch["source_head"] == prepared["source_head"] and launch["source_files"] == 1531
            and launch["manifest_sha256"] == prepared["source_manifest_sha256"] and launch["ZIP"] == prepared["source_zip_sha256"]
            and launch["selectors"] == [] and launch["expected_passes_each_leg"] == 39949
            and launch["argv"][-3:] == ["gate", "--label", "P6-SI2-DIRECT-CASEFOLD-FULL-20261028"]
            and Path(launch["argv"][-4]).resolve() == (archive / "source/scripts/linux_gate.py").resolve(), "new full gate source/scope launch differs")
    source = archive.resolve() / "source"
    gate = gate_module(source)
    require(full_gate["locks"] == {name: sha((source / name).read_bytes()) for name in gate.IMAGE_LOCKS}, "actual full-gate frozen locks differ")
    tag, image_key = gate.runner_tag("amd64", source)
    require(gate._image_exists(tag), "required pinned runner image unavailable; no build/download is performed")
    image_before = gate._image_id(tag)
    require(bool(image_before), "runner image id unavailable")
    expected_runtime = qualified_gate_runtime(full_gate, tag, image_before)
    require(launch["image"] == image_before and launch["tag"] == tag, "current-source gate image differs from qualified native environment")
    out = HERE / "runs" / label
    out.mkdir(parents=True, exist_ok=False)
    write_json(out / "preflight.json", prepared)
    write_json(out / "execution-release.json", release)
    spec = gate.ContainerSpec(image=image_before,
        command=gate.inner_command("run", rest=(gate.VENV_PYTHON, "-I", "-B", "-X", "pycache_prefix=/scratch/si2-inner-r6", "/si2-control/inner.py", expected_runtime["python"], expected_runtime["machine"], prepared["source_zip_sha256"], semantic, json.dumps(prepared["bundle"], sort_keys=True, separators=(",", ":")), prepared["resume_seal_sha256"])),
        platform=expected_runtime["docker_platform"],
        mounts=(gate.source_mount(source), gate.Mount(target=gate.SCRATCH),
                gate.Mount(target="/si2-control", source=str(HERE), kind="bind", readonly=True),
                gate.Mount(target="/si2-input", source=str(INPUT), kind="bind", readonly=True),
                gate.Mount(target="/si2-prior", source=str(HERE.parent / "runs" / OLD_RUN), kind="bind", readonly=True),
                gate.Mount(target="/si2-prior-r4", source=str(HERE.parent / "r4-fast-identity-v1/runs/SI2-STRICT-MUTATIONS-R4-20261028"), kind="bind", readonly=True),
                gate.Mount(target="/si2-r5-control", source=str(HERE.parent / "r5-direct-casefold-v1"), kind="bind", readonly=True),
                gate.Mount(target="/si2-old-control", source=str(HERE.parent / "r4-fast-identity-v1"), kind="bind", readonly=True),
                gate.Mount(target="/si2-old-archive", source=str(CACHE / "linux-archives/P6-SI2-SI3-UNION-SOURCE-20261028"), kind="bind", readonly=True),
                gate.Mount(target="/si2-archive", source=str(archive.resolve()), kind="bind", readonly=True),
                gate.Mount(target="/si2-evidence", source=str(out), kind="bind")),
        labels=((gate.LABEL_KEY, "1"), (gate.LABEL_KEY + ".label", label), (gate.LABEL_KEY + ".step", "SI2-strict44x2")))
    result = {"source_head": prepared["source_head"], "source_manifest_sha256": prepared["source_manifest_sha256"],
              "bundle": prepared["bundle"], "payload_sha256": PAYLOAD_SHA, "image_id": image_before,
              "image_tag": tag, "image_key": image_key, "expected_runtime": expected_runtime,
              "source_zip_sha256": prepared["source_zip_sha256"], "status": "RUNNING", "acceptance_exit": 1}
    try:
        outcome = gate.run_container(spec, out / "container.log", timeout_s=86400, echo=False)
        result["container_exit"] = outcome.exit_code
        result["timed_out"] = outcome.timed_out
        result["official_result"] = outcome.result
        native = load(out / "result.json") if (out / "result.json").is_file() else {}
        result["native_status"] = native.get("status", "MISSING")
        require(not outcome.timed_out and outcome.exit_code == 0 and outcome.result is not None, "container failed/infra/missing official result")
        require(set(outcome.result["steps"]) == {"snapshot", "install", "run"} and all(x["exit"] == 0 for x in outcome.result["steps"].values()), "official prepare/run failed")
        require(outcome.result["python"] == expected_runtime["python"] and outcome.result["machine"] == expected_runtime["machine"], "official campaign runtime differs from qualified full gate")
        require(native.get("python") == expected_runtime["python"] and native.get("machine") == expected_runtime["machine"] and native.get("platform") == "linux", "native campaign runtime differs from qualified full gate")
        require(native.get("source_zip_sha256") == prepared["source_zip_sha256"] and native.get("source_zip_before_after_exact") is True, "native ZIP identity not qualified")
        require(native.get("contracts_sha256") == prepared["contracts_sha256"] and native.get("semantic_adjudication", {}).get("X17") == semantic, "native R3 contract/semantic release differs")
        require(native.get("status") == "STRICT_R6_COMBINED_88_GREEN" and native.get("final_source_and_scratch_identity_exact") is True, "strict campaign is not green")
        require(native.get("resume_seal_sha256") == prepared["resume_seal_sha256"]
                and native.get("qualified_mutation_obligations") == 88 and native.get("retained_mutation_trials") == 44
                and native.get("actual_mutation_trials") == 44 and native.get("native_trials_executed") == 46
                and native.get("baseline_reused_from_R5") is True,
                "exact retained44/new44 plus2requiredrestoredcontrols and current180baseline reuse required")
        result["status"] = "STRICT_R6_COMBINED_88_GREEN_PENDING_UPDATED_FULL_GATE_AND_ROOT_ACCEPTANCE"
        result["acceptance_exit"] = 0
    except BaseException as exc:
        result["status"] = "RED_OR_UNQUALIFIED"
        result["failure"] = str(exc)
        (out / "host-failure.log").write_text(traceback.format_exc(), encoding="utf-8")
    finally:
        try:
            require(preflight(archive) == prepared, "source/control/payload/plan identity drift after campaign")
            require(gate._image_id(tag) == image_before, "runner image tag drift after campaign")
            result["host_source_and_control_before_after_exact"] = True
        except BaseException as exc:
            result["status"] = "RED_OR_UNQUALIFIED"
            result["identity_failure"] = str(exc)
            result["acceptance_exit"] = 1
        result["container_log_sha256"] = sha((out / "container.log").read_bytes()) if (out / "container.log").is_file() else None
        write_json(out / "qualified.json", result)
        print(json.dumps(result), flush=True)
    return result["acceptance_exit"]

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="mode", required=True)
    check = sub.add_parser("preflight")
    check.add_argument("archive", type=Path)
    check.add_argument("--report", type=Path, required=True)
    run = sub.add_parser("execute")
    run.add_argument("archive", type=Path)
    run.add_argument("--release", type=Path, required=True)
    run.add_argument("--label", required=True)
    args = parser.parse_args()
    if args.mode == "preflight":
        report = contained(args.report, HERE, "preflight report")
        require(not report.exists(), "never overwrite an earlier preflight")
        document = preflight(args.archive)
        write_json(report, document)
        print(json.dumps({"status": document["status"], "report": str(report), "report_sha256": sha(report.read_bytes()), "bundle": document["bundle"]}), flush=True)
        return 0
    return execute(args.archive, args.release, args.label)

if __name__ == "__main__":
    raise SystemExit(main())
