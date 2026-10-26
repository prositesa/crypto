"""OFFLINE qualification of the preserved E2 four-property run; never runs native tools."""

import ast
import hashlib
import json
import re
import zipfile
from pathlib import Path

ROOT = Path("C:/Users/NSDAA/CRYPTO")
CACHE = ROOT / ".cache/continuation-20261024/p5-e2-intent-trade-plan"
ARCHIVE = ROOT / ".cache/continuation-20261024/linux-archives/P5-E2-F3-ENTRY-BOUNDARY-REPAIRED-SOURCE"
LABEL = "P5-E2-REQUIRED-OP1-OP2-THOROUGH"
EXPECTED_SOURCE = "d91221130434f7ce676316f9c7da74e4b068b59a"
EXPECTED_RAW = "4d7a6b68d0ca1fb1c895a96722c52828b3abe21f81e8c96c45ce531b02547be4"
EXPECTED_EVENTS = "4db8c90e53f802dd656679107bba168b424c2a55e7b63eefabfcc2a0ae73f5eb"
EXPECTED_NODES = (
    "tests/unit/execution/test_oms_properties.py::test_op1_normal_order_terminal_monotone_and_absence_rules",
    "tests/unit/execution/test_oms_properties.py::test_op1_literal_q_over_r_over_s_and_unknown_status_laws",
    "tests/unit/execution/test_oms_properties.py::test_op1_trade_alarm_can_only_be_discharged_by_verified_cover_or_emergency",
    "tests/unit/execution/test_oms_properties.py::test_op2_approved_payload_immutable_and_one_tx1_dispatch",
)
HEADER = re.compile(r"(?m)^(tests/[^\r\n:]+::test_[A-Za-z0-9_]+):[ \t]*$")
ROW = re.compile(r"(?m)^[ \t]*-[ \t]+(\d+) passing,[ \t]+(\d+) failing,[ \t]+and[ \t]+(\d+) invalid test cases[ \t]*$")
STOP = re.compile(r"(?m)^[ \t]*-[ \t]+Stopped because settings\.max_examples=(\d+)[ \t]*$")


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def parse_statistics(raw, expected=EXPECTED_NODES):
    headers = list(HEADER.finditer(raw))
    if tuple(m[1] for m in headers) != tuple(expected) or len(set(expected)) != 4:
        raise ValueError("require exactly the four unique selected node blocks, in order")
    stats = {}
    for index, match in enumerate(headers):
        end = headers[index + 1].start() if index + 1 < len(headers) else len(raw)
        block = raw[match.end():end]
        rows = ROW.findall(block)
        stops = STOP.findall(block)
        if len(rows) != 1 or stops != ["10000"]:
            raise ValueError(f"require one explicit count triple and max_examples stop: {match[1]}")
        passing, failing, invalid = map(int, rows[0])
        if passing < 10000 or failing != 0:
            raise ValueError(f"need >=10000 valid passing and explicit0failing: {match[1]}")
        stats[match[1]] = {"passing": passing, "failing": failing, "invalid": invalid,
                          "valid_passing_min10000_proven": True, "settings_max_examples_stop": 10000}
    return stats


def literal_constants(path):
    values = {}
    for n in ast.parse(path.read_bytes()).body:
        target = n.target if isinstance(n, ast.AnnAssign) else n.targets[0] if isinstance(n, ast.Assign) and len(n.targets) == 1 else None
        if isinstance(target, ast.Name):
            try:
                values[target.id] = ast.literal_eval(n.value)
            except (ValueError, TypeError):
                pass
    return values


def qualify():
    source = ARCHIVE / "source"
    run = ARCHIVE / LABEL
    gate_run = source / ".cache/linux-gate" / LABEL / "run-0001"
    paths = {"raw": run / "run.log", "V2_result": run / "result.json", "selection": run / "selection.json",
             "manifest": ARCHIVE / "manifest.json", "ZIP": ARCHIVE / "source.zip",
             "events": CACHE / "required-properties-image-readback/events.jsonl",
             "original_wrapper": CACHE / "run_pinned_required_properties.py"}
    preserved_before = {name: sha(path) for name, path in paths.items()}
    v2_ready = json.loads((CACHE / "required-properties-helper-v2-ready.json").read_text())
    assert preserved_before["original_wrapper"] == v2_ready["current"]
    if preserved_before["raw"] != EXPECTED_RAW or preserved_before["events"] != EXPECTED_EVENTS:
        raise ValueError("not the released historical raw/events")
    manifest = json.loads(paths["manifest"].read_text())
    selection = json.loads(paths["selection"].read_text())
    original = json.loads(paths["V2_result"].read_text())
    raw = paths["raw"].read_text()
    assert manifest["head"] == EXPECTED_SOURCE and len(manifest["files"]) == 1335
    assert selection["head"] == EXPECTED_SOURCE and selection["profile"] == "thorough"
    assert tuple(selection["nodes"]) == EXPECTED_NODES and selection["autoretry"] is False
    assert selection["command"][1] == "-I"
    assert Path(selection["command"][2]).resolve() == (source / "scripts/linux_gate.py").resolve()
    assert selection["command"][3:11] == ["pytest", "--leg", "B", "--label", LABEL, "--", "--hypothesis-profile=thorough", "--hypothesis-show-statistics"]
    assert tuple(selection["command"][11:]) == EXPECTED_NODES
    assert original["exit"] == 0 and original["source_unchanged"] is True and original["zip_unchanged"] is True
    assert original["required_valid_10000_each_proven"] is False and original["raw_sha256"] == EXPECTED_RAW
    source_mismatches = [p for p,s in manifest["files"].items() if not (source / p).is_file() or sha(source / p) != s]
    assert not source_mismatches
    assert sha(paths["ZIP"]) == manifest["archive_sha256"] == selection["zip_sha256"]
    with zipfile.ZipFile(paths["ZIP"]) as z:
        names = [i.filename for i in z.infolist() if not i.is_dir()]
        assert len(names) == len(set(names)) == 1335 and set(names) == set(manifest["files"])
        assert all(hashlib.sha256(z.read(p)).hexdigest() == s for p,s in manifest["files"].items())
    gate = source / "scripts/linux_gate.py"
    conf = source / "tests/conftest.py"
    assert sha(gate) == selection["gate_sha256"] and sha(conf) == selection["conftest_sha256"]
    conf_values = literal_constants(conf)
    assert conf_values["EXAMPLES_BY_PROFILE"]["thorough"] == 10000
    markers = [l.removeprefix("LINUX-GATE-RESULT ") for l in raw.splitlines() if l.startswith("LINUX-GATE-RESULT ")]
    assert len(markers) == 1
    native = json.loads(markers[0])
    report = native["steps"]["pytest-B"]["report"]
    assert report == {"exit_status": 0, "outcomes": {"passed": 4}, "deselected": 0, "failures": [], "skips": {}}
    assert all(v["exit"] == 0 for v in native["steps"].values())
    assert native["steps"]["snapshot"]["files"] == 1335 and native["steps"]["snapshot"]["skipped"] == 0
    summary = json.loads((gate_run / "summary.json").read_text())
    assert summary["verdict"] == "GREEN" and summary["findings"] == [] and summary["steps"] == native["steps"]
    terminal = re.findall(r"(?m)^4 passed in ([0-9.]+)s(?: \([^\r\n]*\))?[ \t]*$", raw)
    assert terminal == ["197.19"]
    statistics = parse_statistics(raw)
    values = literal_constants(gate)
    combined = hashlib.sha256()
    image_inputs = ("scripts/linux-runner.Dockerfile", *values["IMAGE_LOCKS"])
    for name in image_inputs:
        combined.update(hashlib.sha256((source / name).read_bytes()).digest())
    base = values["BASE_DIGESTS"]["amd64"]
    combined.update(hashlib.sha256(base.encode("ascii")).digest())
    key = combined.hexdigest()[:values["KEY_LENGTH"]]
    tag = f"{values['IMAGE_REPOSITORIES']['amd64']}:{key}"
    events = [json.loads(l) for l in paths["events"].read_text().splitlines() if l.strip()]
    ids = {e["Actor"]["ID"] for e in events}
    assert len(ids) == 1 and next(iter(ids)).startswith("f6a5c79d44bd")
    actions = [e["Action"] for e in events]
    assert actions == ["create", "attach", "start", "die", "destroy"]
    for e in events:
        a = e["Actor"]["Attributes"]
        assert e["Type"] == "container" and a["image"] == tag and a["trader.linux-gate.key"] == key
        assert a["trader.linux-gate.label"] == LABEL and a["trader.linux-gate.step"] == "pytest-B"
        assert Path(a["desktop.docker.io/mounts/0/Source"]).resolve() == source.resolve()
        assert a["desktop.docker.io/mounts/0/Target"] == "/src"
    die = next(e for e in events if e["Action"] == "die")
    assert die["Actor"]["Attributes"]["exitCode"] == "0"
    assert {name: sha(path) for name,path in paths.items()} == preserved_before
    return {
        "schema": "E2-required-properties-native-qualification-v3",
        "status": "BOUNDED_REQUIRED_FOUR_10K_TRIALS_QUALIFIED_OFFLINE_NATIVE0",
        "reviewer": "Codex /root/e2_integrated_review",
        "source": EXPECTED_SOURCE, "manifest_pin_count": 1335,
        "all1335_source_and_ZIP_member_hashes_independently_match": True,
        "ZIP_sha256": manifest["archive_sha256"], "preserved_original_paths": {k:str(v) for k,v in paths.items()},
        "preserved_original_sha256": preserved_before, "original_files_unchanged_after_qualification": True,
        "selection": selection, "actual_native_report": report, "statistics": statistics,
        "required_valid10000_each_explicit0failing_proven": True,
        "native_pytest_summary_literal": "4 passed in 197.19s (0:03:17)",
        "actual_native_exit": 0, "actual_gate_summary_sha256": sha(gate_run / "summary.json"),
        "actual_gate_log_sha256": sha(gate_run / "pytest-B.log"),
        "gate_script_sha256": sha(gate), "conftest_sha256": sha(conf),
        "property_file_sha256": sha(source / "tests/unit/execution/test_oms_properties.py"),
        "runtime": {"python": native["python"], "machine": native["machine"], "started_utc": native["started_utc"]},
        "historical_container_image_binding": {
            "container_id": next(iter(ids)), "event_actions": actions, "die_exit": 0,
            "reported_exec_seconds": die["Actor"]["Attributes"]["execDuration"],
            "actual_historical_tag": tag, "actual_inherited_image_key": key,
            "source_mount": str(source), "platform_from_official_ContainerSpec": "linux/amd64",
            "pinned_base_digest": base, "Dockerfile_and_lock_sha256": {n:sha(source/n) for n in image_inputs},
            "historical_full_image_ID": None,
            "limitation": "Full image ID is not recorded by historical events or single summary; current inspect is not proof of prior execution. No full SHA is invented. Future E2fullgate records fullID."
        },
        "timeout_diagnostic": {
            "raw_faulthandler120s_text_seen": "Timeout (0:02:00)!" in raw,
            "pinned_pyproject_faulthandler_timeout_seconds": 120,
            "pyproject_sha256": sha(source / "pyproject.toml"),
            "official_gate_pytest_timeout_seconds": values["PYTEST_TIMEOUT_S"],
            "classification": "Diagnostic stack dump at120s; pytest completed197.19s, native exit0, report4PASS and historical container die0. Not a job timeout. No deadline modified."
        },
        "V2_disposition": "Original required_valid_10000_each_proven=false and raw remain untouched. Empty lists result from regex expecting 'passing examples' while pinned native output is '10000 passing, 0 failing, and N invalid test cases'. ROOT reported wrapper exit1; preserved result.exit0 is native subprocess exit, not wrapper acceptance.",
        "native_runs_by_reviewer": 0, "product_imports": 0, "source_tests_Git_docs_settings_changes": 0,
        "profile": "thorough unchanged", "OP4_thorough_replayed": False,
        "whole_E2_or_phase_acceptance": False,
        "next": "ROOT reviews this V3 qualification, then the separate whole-Pfile dev timing helper67e03 may run once; mutation campaign/gate remain separate."
    }


if __name__ == "__main__":
    result = qualify()
    out = CACHE / "required-properties-native-qualification/qualified-result-v3.json"
    with out.open("x", encoding="utf-8") as handle:
        json.dump(result, handle, indent=2)
        handle.write("\n")
    print(json.dumps({"qualified_result_sha256": sha(out), "status": result["status"], "native": 0}))

