"""Preflight or explicitly released SI3 strict mutation execution. Defaults to no native run.

preflight ARCHIVE --report FILE
execute ARCHIVE --release FILE --label LABEL

ARCHIVE contains source/, manifest.json. Execution release must bind the complete
helper bundle, original payload, source manifest, reviewed preflight and actual strict
GREEN full-gate summary. The source archive and three current target bytes stay frozen.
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
from si3_common import (BUNDLE, PAYLOAD_SHA, TARGETS, gate_module, inventory, load,
                        mutated_files, payload_at, qualify, require, selector_ast,
                        sha, verify_pins, write_json, proof_documents, source_directories, normalize_recorders, validate_gate_companion)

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


def namespace_contract_checks():
    def sample(root="tests/safebox", digest="a" * 64):
        file = "tests/safebox/test_x.py"
        raw = ("tests/safebox/" if root == "." else "") + "test_x.py::test_control"
        inventory = {file: digest, "pyproject.toml": "1" * 64, "tests/safebox/pytest.ini": "2" * 64}
        observation = {"pytest_root": root, "pytest_config": {"path": "pyproject.toml" if root == "." else "tests/safebox/pytest.ini", "sha256": "1" * 64 if root == "." else "2" * 64}, "collected": [raw], "node_origins": {raw: {"path": file, "sha256": digest}}, "calls": [{"id": raw, "outcome": "failed", "assertion_failure": True}], "exit_status": 1}
        report = {"exit_status": 1, "outcomes": {"failed": 1}, "deselected": 0, "failures": [{"id": raw, "kind": "failed"}], "skips": {}}
        return report, observation, inventory
    positive = 0
    for root, digest in ((".", "a" * 64), ("tests/safebox", "a" * 64), ("tests/safebox", "b" * 64)):
        report, observed, pins = sample(root, digest)
        before = json.dumps([report, observed], sort_keys=True)
        canonical_report, canonical_observation = normalize_recorders(report, observed, pins)
        require(before == json.dumps([report, observed], sort_keys=True), "raw recorder was changed")
        require(canonical_observation["collected"] == ["tests/safebox/test_x.py::test_control"] and not qualify(canonical_report, canonical_observation, 1, canonical_observation["collected"], kill=True), "namespace positive")
        positive += 1
    changes = [
        ("unknown root", lambda r, o, p: o.update(pytest_root="tests")),
        ("wrong config path", lambda r, o, p: o["pytest_config"].update(path="pyproject.toml")),
        ("wrong config hash", lambda r, o, p: o["pytest_config"].update(sha256="3" * 64)),
        ("missing node origin", lambda r, o, p: o.update(node_origins={})),
        ("foreign same basename", lambda r, o, p: o["node_origins"][o["collected"][0]].update(path="tests/foreign/test_x.py")),
        ("traversal origin", lambda r, o, p: o["node_origins"][o["collected"][0]].update(path="tests/safebox/../foreign/test_x.py")),
        ("wrong actual file hash", lambda r, o, p: o["node_origins"][o["collected"][0]].update(sha256="4" * 64)),
        ("duplicate raw collection", lambda r, o, p: o["collected"].append(o["collected"][0])),
        ("unmapped call", lambda r, o, p: o["calls"][0].update(id="test_foreign.py::test_control")),
        ("unmapped official failure", lambda r, o, p: r["failures"][0].update(id="test_foreign.py::test_control")),
    ]
    negative = 0
    for label, change in changes:
        report, observed, pins = sample()
        change(report, observed, pins)
        try:
            normalize_recorders(report, observed, pins)
        except (ValueError, KeyError, TypeError):
            negative += 1
        else:
            raise ValueError("namespace invalid accepted: " + label)
    require(positive == 3 and negative == 10, "namespace checks incomplete")
    return {"positive": positive, "negative": negative, "native_runs": 0, "raw_recorders_unchanged": True}

def preflight(archive):
    archive = contained(archive, CACHE, "archive")
    source = archive / "source"
    manifest_path = archive / "manifest.json"
    manifest = load(manifest_path)
    pins = manifest["files"]
    require(isinstance(pins, dict) and len(pins) == 1513, "complete frozen manifest required")
    require(manifest["head"] == "76df5bd658edba777eaebcc590b0eb8cbaefd2f5", "exact SI3 source commit required")
    require(sha(manifest_path.read_bytes()) == "07c8b1f70faa8d92843734765d3f8f21b24f08f8ff77a23c045a4d576558048a", "exact source manifest differs")
    require(manifest["archive_sha256"] == "c0ef18afdb141165ca7a2cde011d356bc6e09cebe5a588251b674a6d68431260", "exact source ZIP pin differs")
    for name, digest in pins.items():
        require(not Path(name).is_absolute() and ".." not in Path(name).parts and "\\" not in name, "unsafe manifest path")
        require(bool(re.fullmatch("[0-9a-f]{64}", digest)), "invalid source pin")
    verify_pins(source, pins)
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
    require(len(source_directories(source, gate.PRUNED_DIRECTORIES)) == 155, "source directory count differs")
    proofs = proof_documents(HERE, check_original=True)
    canonical_gate = validate_gate_companion(HERE, source, proofs)
    require(proofs["owner-coverage"]["source_head"] == manifest["head"], "owner coverage source differs")
    require({p.name for p in HERE.glob("*.py")} == {n for n in BUNDLE if n.endswith(".py")}, "extra control Python source")
    for path, digest in load(HERE / "provenance.json")["plans"].items():
        require(sha((CANONICAL / path).read_bytes()) == digest, "effective phase plan changed: " + path)
    require(sha((CANONICAL / ".cache/si-design/PLAN.md").read_bytes()) == PLAN_SHA, "effective SI plan changed; requalify scope")
    payload, selectors = payload_at(INPUT / "payload.json")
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
    return {"schema": "si3-strict-linux-controller-preflight-v1", "status": "STATIC_ONLY_NATIVE_NOT_EXECUTED",
            "source_head": manifest["head"], "source_manifest_sha256": sha(manifest_path.read_bytes()),
            "source_pins": len(pins), "source_zip_sha256": manifest["archive_sha256"], "payload_sha256": PAYLOAD_SHA, "bundle": bundle_pins(),
            "effective_si_plan_sha256": PLAN_SHA, "source_gate_sha256": pins["scripts/linux_gate.py"],
            "literal_selectors": selectors, "reserved_request_parametrize": [], "mutations": edits,
            "root_proofs": {name: item["sha256"] for name, item in load(HERE / "proofs.json")["entries"].items()},
            "namespace_contract_checks": namespace_contract_checks(),
            "selected_test_file_pins": {selector.partition("::")[0]: pins[selector.partition("::")[0]] for selector in selectors},
            "expected_node_ids": selectors,
            "controller_contract_checks": static_contract_checks(), "qualified_runtime_contract_checks": runtime_contract_checks(),
            "canonical_gate_companion": {"counts": canonical_gate["counts"], "image": canonical_gate["image"], "locks": canonical_gate["locks"], "raw_requalified": True, "new_native_runs": 0},
            "native_ready": False,
            "limits": ["Static validation only: parameter IDs remain pytest-validated at baseline.",
                       "Target supplied for preflight may be historical; execution requires exact source-bound authoritative gate and independent review.",
                       "No gate, mutation, full-SI3, P6 or release credit is granted.",
                       "Only three exact current target pins are supported; a target delta needs a new reviewed payload qualification."],
            "execution_contract": {"rounds": 2, "mutants_per_round": 3, "baseline": "exact3 selectors before; same collected IDs green after each round",
                                   "kill": "named call AssertionError or pytest.raises DID NOT RAISE only; exact collection/call identities; zero errors/skips/deselection",
                                   "identity": "all immutable source pins/inventory and inverse scratch inventory before/after each trial; restore in finally",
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
    for key in ("source_head", "source_manifest_sha256", "source_zip_sha256", "payload_sha256", "bundle", "root_proofs"):
        require(release[key] == prepared[key], "release does not bind " + key)
    review = bound_receipt(release, "independent_review")
    require(review["status"] == "CLOSED" and review["findings_count"] == 0 and review["bundle"] == prepared["bundle"], "controller review is not closed on exact bundle")
    require(review["source_head"] == prepared["source_head"] and review["payload_sha256"] == PAYLOAD_SHA, "review source/payload differs")
    proofs = proof_documents(HERE, check_original=True)
    gate_binding = proofs["fullgate-qualified"]
    full_gate = validate_gate_companion(HERE, archive.resolve() / "source", proofs)
    require(gate_binding["status"] == "GREEN_REQUIRED_FULL_GATE_ONLY" and gate_binding["source"] == prepared["source_head"] and gate_binding["files"] == 1513 and gate_binding["ZIP"] == prepared["source_zip_sha256"] and gate_binding["all_source_ZIP_image_before_after_held"] is True, "actual SI3 gate qualification differs")
    require(gate_binding["summary_sha256"] == load(HERE / "proofs.json")["entries"]["fullgate-summary"]["sha256"], "gate summary proof differs")
    require(full_gate["verdict"] == "GREEN" and not full_gate["findings"] and full_gate["policy"]["mode"] == "strict", "actual full gate not strict GREEN")
    require(set(full_gate["containers"]) == {"tools", "pytest-A", "pytest-B"}, "not actual full gate")
    require(all(full_gate["counts"]["pytest-" + leg].get("passed") == 39444 for leg in ("A", "B")), "exact full gate leg missing")
    require(proofs["arm-qualified"]["status"] == "GREEN_REQUIRED_ARM_ONLY", "required ARM proof missing")
    source = archive.resolve() / "source"
    gate = gate_module(source)
    tag, image_key = gate.runner_tag("amd64", source)
    require(gate._image_exists(tag), "required pinned runner image unavailable; no build/download is performed")
    image_before = gate._image_id(tag)
    require(bool(image_before), "runner image id unavailable")
    expected_runtime = qualified_gate_runtime(full_gate, tag, image_before)
    out = HERE / "runs" / label
    out.mkdir(parents=True, exist_ok=False)
    write_json(out / "preflight.json", prepared)
    write_json(out / "execution-release.json", release)
    spec = gate.ContainerSpec(image=image_before,
        command=gate.inner_command("run", rest=(gate.VENV_PYTHON, "-I", "-B", "-X", "pycache_prefix=/scratch/si3-inner-fresh", "/si3-control/inner.py", expected_runtime["python"], expected_runtime["machine"], prepared["source_zip_sha256"], json.dumps(prepared["bundle"], sort_keys=True, separators=(",", ":")))),
        platform=expected_runtime["docker_platform"],
        mounts=(gate.source_mount(source), gate.Mount(target=gate.SCRATCH),
                gate.Mount(target="/si3-control", source=str(HERE), kind="bind", readonly=True),
                gate.Mount(target="/si3-input", source=str(INPUT), kind="bind", readonly=True),
                gate.Mount(target="/si3-archive", source=str(archive.resolve()), kind="bind", readonly=True),
                gate.Mount(target="/si3-evidence", source=str(out), kind="bind")),
        labels=((gate.LABEL_KEY, "1"), (gate.LABEL_KEY + ".label", label), (gate.LABEL_KEY + ".step", "SI3-strict3x2")))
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
        require(native.get("status") == "STRICT_LINUX_3X2_GREEN" and native.get("final_source_and_scratch_identity_exact") is True, "strict campaign is not green")
        result["status"] = "STRICT_LINUX_3X2_GREEN_PENDING_ROOT_ACCEPTANCE"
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
