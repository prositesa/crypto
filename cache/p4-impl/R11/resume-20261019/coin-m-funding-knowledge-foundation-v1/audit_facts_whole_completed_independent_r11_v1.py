"""Terminal-only normal whole audit; requires explicit completed host SHA. No tests."""
from collections import Counter
import hashlib
import json
from pathlib import Path
import re
import runpy
import subprocess
import sys

H = Path(__file__).resolve().parent
ROOT = Path("C:/Users/NSDAA/CRYPTO")
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
read = lambda p: json.loads(p.read_bytes())
git = lambda *a: subprocess.check_output(["git", "--no-optional-locks", "-c", "core.fsmonitor=false", *a], cwd=ROOT).decode().strip()
canon = lambda value: json.dumps(value, sort_keys=True, separators=(",", ":"))


def main():
    expected_host_sha, = sys.argv[1:]
    host_path = H / "facts-whole-host-result-root-v1.json"
    assert sha(host_path) == expected_host_sha
    host = read(host_path)
    freeze_path = H / "facts-whole-before-root-v1.json"
    assert sha(freeze_path) == host["freeze_sha256"] == "4364626640b887c3f040c7dc603d8f7fc58b56d89197f7c3b903ea86631b2dfc"
    freeze = read(freeze_path)
    pins = freeze["pins"]
    assert len(pins) == 982 and freeze["expected_snapshot_regular_files"] == 983
    assert freeze["head"] == "a81f5fbdb3d5dc81b26869416a06f0a22b868b11"
    assert freeze["label"] == "R11-FUNDING-KNOWLEDGE-CANONICAL" and freeze["run"] == "run-0001"
    assert host["actual982_SAME2_whole983_hashonly_HEAD_origin_cleanstatus_exact"] is True
    assert host["exit"] in (0, 1)
    assert host["command"] == ["C:/Python314/python.exe", "-I", "scripts/linux_gate.py", "gate", "--label", freeze["label"]]
    observer = H.parent / "native-configured-binding-v1/observe_whole_freeze_v1.py"
    assert sha(observer) == "e8f7f1071444916de33f7ce55385b8cd4d8aee08d58003f7d21cf2b090834a9e"
    inventory = runpy.run_path(str(observer), run_name="metadata_only")["inventory"]
    extra = freeze["ignored_extra_file_pins_hash_only_no_config_content"]
    assert set(extra) == {".claude/settings.local.json"} and len(freeze["shared_memory_pins"]) == 2

    def stable():
        assert all(sha(ROOT / p) == value for p, value in pins.items())
        assert all(sha(Path(p)) == value for p, value in freeze["shared_memory_pins"].items())
        assert all(sha(ROOT / p) == value for p, value in extra.items())
        assert inventory() == set(pins) | set(extra) and len(inventory()) == 983
        assert set(git("ls-files", "--cached", "--others", "--exclude-standard").splitlines()) == set(pins)
        assert git("rev-parse", "HEAD") == git("rev-parse", "origin/main") == freeze["head"]
        assert git("branch", "--show-current") == "main" and not git("status", "--porcelain")

    stable()
    utility = H.parent / "minimum-feasibility-v1/audit_combined_full_01a16039.py"
    assert sha(utility) == "58fb83307bca1b3b88114d7e4a06b097da2b22f26cf7ed24c658e6edd8ed3814"
    utilities = runpy.run_path(str(utility), run_name="raw_metadata_utilities_only")
    raw_failure, utc_ns = utilities["raw_failure"], utilities["utc_ns"]
    prior = ROOT / ".cache/linux-gate/R11-QUALITY-FUNDING-CANONICAL/run-0002"
    assert Path(freeze["prior_green_directory"]) == prior
    prior_peer_path = H.parent / "native-quality-funding-joint15-v1/combined-whole2-independent-completed-peer-r11-v1.json"
    assert sha(prior_peer_path) == "b66f5224631f99434a76bf3453c12788b35d2ea3b58d6cc0b7e5864111980899"
    prior_peer = read(prior_peer_path)
    assert prior_peer["acceptance_eligible"] is True and prior_peer["audit_findings"] == []
    assert all(sha(prior / p) == value for p, value in prior_peer["raw_pins"].items())
    assert sha(prior / "summary.json") == freeze["prior_green_summary_sha256"]
    prior_summary = read(prior / "summary.json")
    assert prior_summary["verdict"] == "GREEN" and prior_summary["findings"] == []
    child = H / "hash-import-policy-repair-v1"
    assert sha(child / "actual-scope167-and-union-completed-root-v1.json") == freeze["focused_union_root_sha256"] == "ccf5a1845422b9ac44815c4ea915c5f69f35041f6995d77b904c0268208e6238"
    assert sha(child / "actual-scope-independent-completed-peer-r11-v1.json") == freeze["focused_union_peer_sha256"] == "a6a6a6778c39962d3726be5ce96e738b324f4560c9f50cfc37c93b5057fa5fbf"
    assert read(child / "actual-scope-independent-completed-peer-r11-v1.json")["fresh_scope167_pass"]
    assert sha(H / "source-static-packet-v4.json") == freeze["source_static_packet_sha256"] == "9a8b3acee6141dbc11e20866baa6a4c7df82b20aa3d9ea531b8ff372365d4de9"
    assert sha(H / "source-static-independent-peer-r11-v1.json") == "ed5b3deca3df20a0d771f742e07876bdfc38f99d1c29024d12d93e6707fee2bd"
    assert all(sha(ROOT / p) == pins[p] == value for p, value in read(H / "source-static-packet-v4.json")["candidate_pins"].items())
    assert pins["tests/unit/binance_read/test_scope_law.py"] == "ae9f1204917e1c5e99e2409ba5bd7240eecb7639e226baec58b34be875dd2d72"
    assert sha(ROOT / "scripts/linux_gate.py") == "314d7a54d0ac41793e4ded2a8e54b7527b389dfec9262c6a77f9f51da75fc4b8"
    run = ROOT / ".cache/linux-gate" / freeze["label"] / freeze["run"]
    summary = read(run / "summary.json")
    assert summary["head"] == freeze["head"] and summary["label"] == freeze["label"] and summary["run"] == freeze["run"]
    assert summary["image"] == prior_summary["image"]
    assert summary["image"]["id"] == freeze["image"] == "sha256:b04f04597a1f5fc35beac8ef4b61a2d8080135fdaf3740d476cf50b22d3c70ba"
    assert summary["locks"] == prior_summary["locks"] and all(sha(ROOT / p) == value for p, value in summary["locks"].items())
    assert summary["ledger_sha256"] == freeze["ledger_sha256"] == sha(ROOT / "scripts/linux_ledger.json") == "0e2b85488931d7e807baaccea0b5aee5a41385072fa241c0f6e15efbd2ef59aa"
    assert summary["baseline_sha256"] == freeze["baseline_sha256"] == prior_summary["baseline_sha256"] == "41f3dfa99dda77dc2ccaedaa4a867903b062c316bddc6c01f3314d6caf733cdb"
    assert set(summary["containers"]) == {"tools", "pytest-A", "pytest-B"}
    ledger = read(ROOT / "scripts/linux_ledger.json")
    findings = []

    def need(condition, label, detail=None):
        if not condition:
            findings.append({"check": label, "detail": detail})

    def payload(path):
        text = path.read_text(encoding="utf-8")
        values = [json.loads(line.split(" ", 1)[1]) for line in text.splitlines() if line.startswith("LINUX-GATE-RESULT ")]
        assert len(values) == 1
        return text, values[0]

    texts, reports, chronology = {}, {}, {}
    install = "===== install: /opt/venv/bin/python -m pip install --isolated --no-index --no-deps --no-build-isolation --disable-pip-version-check --quiet -e /work"
    for name in ("tools", "pytest-A", "pytest-B"):
        text, report = payload(run / (name + ".log"))
        texts[name], reports[name] = text, report
        container = summary["containers"][name]
        assert report["python"] == container["python"] == "3.14.8" and report["machine"] == container["machine"] == "x86_64"
        assert report["started_utc"] == container["started_utc"] and report["max_rss_kib"] == container["max_rss_kib"]
        assert {p: value["seconds"] for p, value in report["steps"].items()} == container["durations"]
        assert report["steps"]["snapshot"]["exit"] == report["steps"]["install"]["exit"] == 0
        assert report["steps"]["snapshot"]["files"] == 983 and report["steps"]["snapshot"]["skipped"] == 0
        assert [line for line in text.splitlines() if line.startswith("===== install:")] == [install]
        chronology[name] = utc_ns(report["started_utc"]) - freeze_path.stat().st_mtime_ns
        assert chronology[name] > 0
    host_stdout, host_stderr = H / "facts-whole-host.stdout.txt", H / "facts-whole-host.stderr.txt"
    assert host_stderr.read_bytes() == b""
    host_text = host_stdout.read_text(encoding="utf-8")
    assert not any(line.startswith("LINUX-GATE-RESULT ") for line in host_text.splitlines())
    assert host_text.splitlines()[0] == f"gate {freeze['label']}: image {summary['image']['tag']}, logs .cache/linux-gate/{freeze['label']}/{freeze['run']}"
    assert {line for line in host_text.splitlines() if line.startswith("started ")} == {"started tools", "started pytest-A", "started pytest-B"}
    for finding in summary["findings"]:
        assert host_text.count("  - " + finding) == 1
    for note in summary["notes"]:
        assert host_text.count("  note: " + note) == 1
    legs_text = "; ".join(f"{name} {dict(counts)}" for name, counts in summary["counts"].items())
    location = f".cache/linux-gate/{freeze['label']}/{freeze['run']}"
    if summary["verdict"] == "GREEN":
        expected_status = f"GREEN {freeze['label']}: ledger-exact ({len(ledger['pytest'])} pytest, {len(ledger['mypy'])} mypy, {len(ledger['skips'])} skip entries); {legs_text}; {location}"
    else:
        expected_status = f"RED {freeze['label']}: {len(summary['findings'])} finding(s) against the ledger; {legs_text}; {location}"
    assert host_text.splitlines()[-1] == expected_status
    tools = reports["tools"]["steps"]
    assert set(tools) == {"snapshot", "install", "ruff-check", "ruff-format", "mypy", "lint-imports", "lock-verify"}
    commands = [line for line in texts["tools"].splitlines() if line.startswith("===== ") and line not in {"===== snapshot", install}]
    assert commands == ["===== ruff-check: ruff check .", "===== ruff-format: ruff format --check .", "===== mypy: mypy --strict", "===== lint-imports: lint-imports --cache-dir .cache/import-linter-linux", "===== lock-verify: python -I scripts/lock.py verify"]
    need(all(tools[p]["exit"] == 0 for p in tools if p != "mypy"), "non-mypy ordinary tools all0", {p: value["exit"] for p, value in tools.items()})
    old_tools = payload(prior / "tools.log")[1]["steps"]
    mykey = lambda row: (row["file"], row["code"], row["message"])
    actual_mypy = Counter(map(mykey, tools["mypy"].get("errors", [])))
    known_mypy = Counter(map(mykey, old_tools["mypy"]["errors"]))
    need(tools["mypy"]["exit"] == 1 and actual_mypy == known_mypy and sum(actual_mypy.values()) == 6, "original6 mypy exact")
    mypattern = re.compile(r"^(.+?):(\d+): error: (.+)  \[([^\]]+)\]$")
    raw_mypy = Counter((match[1], int(match[2]), match[4], match[3]) for line in texts["tools"].splitlines() if (match := mypattern.fullmatch(line)))
    assert raw_mypy == Counter((row["file"], row["line"], row["code"], row["message"]) for row in tools["mypy"].get("errors", []))
    skips = {row["reason"]: row["ceiling"] for row in ledger["skips"]}
    assert sum(skips.values()) == 115
    full_failures, per_leg = [], {}
    for leg in ("A", "B"):
        name = "pytest-" + leg
        assert set(reports[name]["steps"]) == {"snapshot", "install", name}
        step = reports[name]["steps"][name]
        report = step["report"]
        assert step["exit"] == report["exit_status"] and report["outcomes"] == summary["counts"][name]
        command = f"===== {name}: /opt/venv/bin/python -m pytest -p scripts.linux_gate --linux-gate-report /scratch/report-{name}.json --basetemp=/scratch/basetemp --continue-on-collection-errors -o verbosity_assertions=2 -q"
        assert [line for line in texts[name].splitlines() if line.startswith("===== " + name + ":")] == [command]
        known = {(row["id"], row["kind"]): row["fingerprint"] for row in ledger["pytest"] if row["leg"] == leg}
        actual = {(row["id"], row["kind"]): row["fingerprint"] for row in report["failures"]}
        assert len(actual) == len(report["failures"])
        need(actual == known and len(actual) == 8, "original8 IDs/kinds/fingerprints exact:" + leg, [{"id": key[0], "kind": key[1], "fingerprint": value} for key, value in actual.items()])
        counts = report["outcomes"]
        need(step["exit"] == 1 and counts.get("failed") == 5 and counts.get("collect") == 3 and counts.get("skipped") == 115, "original5FAIL3collect115skip only:" + leg, counts)
        need(report["deselected"] == 0 and report["skips"] == skips, "original skip reasons/no deselect:" + leg)
        assert counts.get("passed", 0) > 0 and re.search(r"\b" + str(counts["passed"]) + r" passed\b", texts[name])
        reconstructed = []
        for failure in report["failures"]:
            lines = raw_failure(texts[name], failure)
            fingerprint = hashlib.sha256("\n".join(lines).encode("utf-8", errors="backslashreplace")).hexdigest()
            assert fingerprint == failure["fingerprint"] and failure["lines"] == [line[:400] for line in lines[:80]]
            reconstructed.append({"id": failure["id"], "kind": failure["kind"], "fingerprint": fingerprint, "full_E_lines": lines})
            full_failures.append({**failure, "leg": leg})
        per_leg[leg] = {"observed_outcomes": counts, "original_debt_exact": actual == known, "skips": report["skips"], "deselected": report["deselected"], "full_E_reconstructions": reconstructed}
    need(summary["counts"]["pytest-A"] == summary["counts"]["pytest-B"], "observed A/B outcomes equal")
    observed, failure_doc = read(run / "observed-ledger.json"), read(run / "failures.json")
    for document in (observed, failure_doc):
        assert document["head"] == freeze["head"] and document["label"] == freeze["label"] and document["run"] == freeze["run"]
    prior_observed = read(prior / "observed-ledger.json")
    for field in ("mypy", "skips", "pytest"):
        need(Counter(map(canon, observed[field])) == Counter(map(canon, prior_observed[field])), "complete prior accepted ledger exact:" + field)
    assert Counter(map(canon, failure_doc["failures"])) == Counter(map(canon, full_failures))
    need(summary["verdict"] == "GREEN" and summary["findings"] == [] and host["exit"] == 0, "normal gate GREEN without findings", summary["findings"])
    assert (summary["verdict"] == "GREEN") == (host["exit"] == 0)
    stable()
    eligible = not findings
    raw_pins = {name: sha(run / name) for name in ("summary.json", "tools.log", "pytest-A.log", "pytest-B.log", "observed-ledger.json", "failures.json")}
    out = {"status": "COMPLETED_FACTS_WHOLE_INDEPENDENT_RAW_SOURCE_AUDIT", "gate_verdict": summary["verdict"], "gate_findings": summary["findings"], "audit_findings": findings, "acceptance_eligible": eligible, "whole_green_component_acceptance_eligible": eligible, "actual982_SAME2_whole983_hashonly_HEAD_origin_clean_exact_before_after": True, "freeze_sha256": sha(freeze_path), "host_receipt_sha256": sha(host_path), "raw_pins": raw_pins, "host_raw_pins": {"stdout": sha(host_stdout), "stderr": sha(host_stderr)}, "observed_counts": summary["counts"], "pytest": per_leg, "original_mypy6_exact": actual_mypy == known_mypy, "original_image_locks_ledger_baseline_exact": True, "known8_failure_fingerprints_eachleg_and_skip115_preserved": all(value["original_debt_exact"] for value in per_leg.values()), "prior_accepted_quality_run0002_raws_and_peer_retained": True, "count_boundary": "Completed raw observed counts only; no forecast credited or successful individual IDs invented for nonverbose whole. Focused disjoint3387 across source epochs is a separate receipt.", "scope_boundary": "Unqualified supplied historical knowledge facts plus explicit exact client sha256 import policy. No native Clock lineage, UTC/currentness, risk admission,69/18P/ENTRY/fullR11/SI3/B8/provider/learning/economics acceptance.", "software_samehost_start_minus_freeze_mtime_ns": chronology, "chronology_limit": "Software UTC/mtime comparison only, not independent daemon/process timing attestation.", "no_product_import_or_tool_test_rerun_or_actual_HF_memory_git_sync_edits": True, "whole_or_full_R11_acceptance": False, "auditor_sha256": sha(Path(__file__))}
    target = H / "facts-whole-independent-completed-peer-r11-v1.json"
    assert not target.exists()
    target.write_bytes((json.dumps(out, indent=2) + "\n").encode())
    print(json.dumps({"path": str(target), "sha256": sha(target), "gate_verdict": summary["verdict"], "acceptance_eligible": eligible, "audit_findings": findings, "counts": summary["counts"]}))


if __name__ == "__main__":
    main()
