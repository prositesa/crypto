"""Independent retained-evidence audit; never runs tests or imports the gate evaluator."""

from collections import Counter
import hashlib
import json
from pathlib import Path
import re
import subprocess

ROOT = Path("C:/Users/NSDAA/CRYPTO")
HERE = ROOT / ".cache/p4-impl/R11/resume-20261019/dry-run-v1"
MAP_HERE = ROOT / ".cache/p4-impl/R11/resume-20261019/mapped-economics-v1"
RUN = ROOT / ".cache/linux-gate/R11-DRY-RUN/run-0002"
OUT = HERE / "independent-fullgate-review-01a15df5.json"
BEFORE = HERE / "fullgate-before.json"


def digest(data):
    return hashlib.sha256(data).hexdigest()


def git(*args):
    return subprocess.check_output(["git", *args], cwd=ROOT)


def read_json(path):
    return json.loads(path.read_text())


def exact_rows(rows, fields):
    return {tuple(row[field] for field in fields): row for row in rows}


def raw_failure_lines(raw_text, failure):
    """Recover full E lines; report/failures.json deliberately cap each line at 400 chars."""
    raw_lines = raw_text.splitlines()
    wanted = ("ERROR collecting " + failure["id"] if failure["kind"] == "collect"
              else failure["id"].split("::")[-1])
    heading = re.compile(r"^_{3,} (.*?) _{3,}$")
    starts = [i for i, line in enumerate(raw_lines)
              if (match := heading.fullmatch(line)) and match[1] == wanted]
    assert len(starts) == 1, (wanted, starts)
    start = starts[0] + 1
    end = next((i for i in range(start, len(raw_lines))
                if heading.fullmatch(raw_lines[i]) or raw_lines[i].startswith("===")), len(raw_lines))
    errors = [line for line in raw_lines[start:end] if line.startswith("E ")]
    assert errors
    normalisers = (
        (re.compile(r"0x[0-9a-fA-F]+"), "0x?"),
        (re.compile(r"(?:/scratch|/tmp|/var/tmp)/[^\s'\"`,;:()\[\]{}]*"), "<tmp>"),
        (re.compile(r"\.py:\d+"), ".py:N"),
        (re.compile(r"\bline \d+"), "line N"),
        (re.compile(r"\bpid[=: ]+\d+"), "pid=N"),
    )
    result = []
    for line in errors:
        for pattern, placeholder in normalisers:
            line = pattern.sub(placeholder, line)
        result.append(line.rstrip())
    return result


assert not OUT.exists()
freeze_bytes = BEFORE.read_bytes()
assert digest(freeze_bytes) == "e0effcd2080a5245d3446c62a517cf10b88135e221fe825b919b7d40566bfef3"
freeze = json.loads(freeze_bytes)
head = freeze["head"]
assert head.startswith("b9cfb943")
paths = set(filter(None, git("-c", "core.fsmonitor=false", "ls-files", "-z").decode().split("\0")))
assert len(paths) == 963 and paths == set(freeze["pins"])
changed = {p: digest((ROOT / p).read_bytes()) for p, pinned in freeze["pins"].items()
           if digest((ROOT / p).read_bytes()) != pinned}
assert not changed, changed

summary = read_json(RUN / "summary.json")
assert summary["head"] == head
assert summary["label"] == "R11-DRY-RUN" and summary["run"] == "run-0002"
assert summary["verdict"] == "GREEN" and summary["findings"] == []
assert set(summary["containers"]) == {"tools", "pytest-A", "pytest-B"}
assert summary["locks"] == {p: freeze["pins"][p] for p in summary["locks"]}

ledger_bytes = (ROOT / "scripts/linux_ledger.json").read_bytes()
assert digest(ledger_bytes) == freeze["pins"]["scripts/linux_ledger.json"] == summary["ledger_sha256"]
ledger = json.loads(ledger_bytes)
git_ledger = git("show", f"{head}:scripts/linux_ledger.json")
assert json.loads(git_ledger) == ledger
assert ledger_bytes.replace(b"\r\n", b"\n") == git_ledger
assert ledger_bytes != git_ledger  # Existing local CRLF versus Git LF boundary, no edit/waiver.
assert ledger_bytes.count(b"\r\n") == 204

raws = {}
reports = {}
for name in ("tools", "pytest-A", "pytest-B"):
    raw = (RUN / f"{name}.log").read_bytes()
    raws[f"{name}.log"] = digest(raw)
    lines = raw.decode().splitlines()
    markers = [line.removeprefix("LINUX-GATE-RESULT ")
               for line in lines if line.startswith("LINUX-GATE-RESULT ")]
    assert len(markers) == 1
    report = json.loads(markers[0])
    reports[name] = report
    assert report["python"] == "3.14.8" and report["machine"] == "x86_64"
    assert report["started_utc"] == summary["containers"][name]["started_utc"]
    for setup in ("snapshot", "install"):
        assert report["steps"][setup]["exit"] == 0
    assert report["steps"]["snapshot"]["skipped"] == 0
    assert {k: v["seconds"] for k, v in report["steps"].items()} == summary["containers"][name]["durations"]

tools = reports["tools"]["steps"]
assert set(tools) == {"snapshot", "install", "ruff-check", "ruff-format", "mypy", "lint-imports", "lock-verify"}
assert all(tools[name]["exit"] == 0 for name in tools if name != "mypy")
assert tools["mypy"]["exit"] == 1
mypy_errors = tools["mypy"]["errors"]
assert len(mypy_errors) == 6
expected_mypy = Counter()
for entry in ledger["mypy"]:
    expected_mypy[(entry["file"], entry["code"], entry["message"])] = entry["count"]
actual_mypy = Counter()
for error in mypy_errors:
    matches = [key for key in expected_mypy
               if error["file"] == key[0] and error["code"] == key[1] and error["message"].startswith(key[2])]
    assert len(matches) == 1
    actual_mypy[matches[0]] += 1
assert actual_mypy == expected_mypy

# Parse the six actual diagnostic text lines independently of the gate's report builder.
mypy_pattern = re.compile(r"^(.+?):(\d+): error: (.+)  \[([^\]]+)\]$")
raw_mypy = []
for line in (RUN / "tools.log").read_text().splitlines():
    match = mypy_pattern.fullmatch(line)
    if match:
        raw_mypy.append((match[1], int(match[2]), match[4], match[3]))
assert Counter(raw_mypy) == Counter((e["file"], e["line"], e["code"], e["message"]) for e in mypy_errors)

all_failures = []
per_leg = {}
expected_skips = {e["reason"]: e["ceiling"] for e in ledger["skips"]}
assert sum(expected_skips.values()) == 115
for leg in ("A", "B"):
    name = f"pytest-{leg}"
    step = reports[name]["steps"][name]
    report = step["report"]
    assert step["exit"] == report["exit_status"] == 1
    expected_counts = {"collect": 3, "failed": 5, "passed": 23904, "skipped": 115}
    assert report["outcomes"] == expected_counts == summary["counts"][name]
    assert report["deselected"] == 0 and report["skips"] == expected_skips
    failures = report["failures"]
    assert len(failures) == 8
    expected = {(e["id"], e["kind"]): e["fingerprint"]
                for e in ledger["pytest"] if e["leg"] == leg}
    actual = {(e["id"], e["kind"]): e["fingerprint"] for e in failures}
    assert len(actual) == len(failures) and actual == expected
    raw_text = (RUN / f"{name}.log").read_text()
    for failure in failures:
        full_lines = raw_failure_lines(raw_text, failure)
        assert [line[:400] for line in full_lines[:80]] == failure["lines"]
        reconstructed = digest("\n".join(full_lines).encode("utf-8", errors="backslashreplace"))
        assert reconstructed == failure["fingerprint"]
        all_failures.append({**failure, "leg": leg})
    assert "23904 passed" in raw_text and "115 skipped" in raw_text and "3 errors" in raw_text
    assert "test_mapped_economics.py" not in {e["id"].split("::")[0] for e in failures}
    per_leg[leg] = {"outcomes": report["outcomes"], "deselected": 0,
                    "failure_fingerprints_exact_ledger": True, "failure_lines_sha256_recomputed": True,
                    "skips_exact_reasons_and_counts": report["skips"]}

observed = read_json(RUN / "observed-ledger.json")
failures_doc = read_json(RUN / "failures.json")
assert observed["head"] == failures_doc["head"] == head
assert observed["label"] == failures_doc["label"] == summary["label"]
assert observed["run"] == failures_doc["run"] == summary["run"]
for collection, fields in (("pytest", ("id", "kind", "leg")),
                           ("mypy", ("file", "code", "message")),
                           ("skips", ("reason",))):
    assert len(observed[collection]) == len(ledger[collection])
    assert exact_rows(observed[collection], fields) == exact_rows(ledger[collection], fields)
assert len(failures_doc["failures"]) == len(all_failures) == 16
assert exact_rows(failures_doc["failures"], ("id", "kind", "leg")) == exact_rows(all_failures, ("id", "kind", "leg"))

for name in ("summary.json", "observed-ledger.json", "failures.json"):
    raws[name] = digest((RUN / name).read_bytes())
red_original = read_json(ROOT / ".cache/linux-gate/R11-MAPPED-ECONOMICS/run-0001/summary.json")
red_risk = read_json(ROOT / ".cache/linux-gate/R11-MAPPED-ECONOMICS/run-0002/summary.json")
assert red_original["verdict"] == red_risk["verdict"] == "RED"
assert red_original["steps"]["pytest-B"]["report"]["outcomes"] == {"failed": 9, "passed": 1}
assert red_risk["steps"]["pytest-B"]["report"]["outcomes"] == {"failed": 1, "passed": 2980}
initial = (MAP_HERE / "recovery-initial-10case.py").read_bytes()
initial_pin = read_json(MAP_HERE / "original-before.json")["pins"]["tests/unit/risk/test_mapped_economics.py"]
assert digest(initial) == initial_pin

focused = read_json(HERE / "focused-before.json")
protected = ("src/trader/risk/engine.py", "tests/unit/risk/test_engine_app.py",
             "tests/architecture/rules/scope.py", "tests/architecture/test_tripwires.py")
assert all(freeze["pins"][p] == focused["pins"][p] for p in protected)
focused_summary = read_json(ROOT / ".cache/linux-gate/R11-DRY-RUN/run-0001/summary.json")
assert focused_summary["verdict"] == "GREEN"
assert focused_summary["steps"]["pytest-B"]["report"]["outcomes"] == {"passed": 304}

receipt = {
    "schema": "same-r11-independent-preview-fullgate-audit-v1",
    "reviewer": "Codex multiplier_review subagent, session 01a15df5-6257-7fc3-afe6-b80353d44d12",
    "scope": "Read-only independent reparse of completed raw tools/pytest-A/pytest-B reports, ledger, source freeze and prior RED artifacts; no test rerun or tracked mutation.",
    "head": head,
    "observed_head": git("rev-parse", "HEAD").decode().strip(),
    "before_launch_freeze": {"path": str(BEFORE), "sha256": digest(freeze_bytes), "files": 963},
    "all963_worktree_bytes_and_path_set_still_exact": True,
    "snapshot_extra_untracked_bytes_not_claimed": True,
    "run": str(RUN), "verdict": "GREEN", "findings": [],
    "actual_runtime": {"python": "3.14.8", "machine": "x86_64", "containers": list(reports)},
    "tools": {"ruff-check": 0, "ruff-format": 0, "lint-imports": 0, "lock-verify": 0,
              "mypy_exit": 1, "mypy_exact_known_errors": 6, "mypy_text_and_report_match": True,
              "no_new_or_removed_known_mypy_failure": True},
    "pytest": per_leg,
    "observed_ledger_exact_all_three_collections": True,
    "failures_json_exact_raw_reports": True,
    "fingerprint_audit_method": "Reconstructed full E lines independently from each untruncated raw traceback section, applied the five documented normalisers, recomputed SHA256, and matched both the ledger fingerprint and the report's 80-line/400-character prefixes. Initial cache auditor incorrectly hashed the intentionally abbreviated report lines; it was corrected to read full console sections. No source, test, gate or ledger change or rerun.",
    "ledger_boundary": {"local_raw_sha256": digest(ledger_bytes), "git_blob_sha256": digest(git_ledger),
                        "local_CRLF_pairs": ledger_bytes.count(b"\r\n"), "local_LF_count": ledger_bytes.count(b"\n"),
                        "local_raw_exact_before_launch": True, "git_and_local_json_equal": True,
                        "local_CRLF_to_LF_equals_git_blob": True, "local_and_git_raw_bytes_equal": False,
                        "remote_raw_ledger_byte_equality_not_asserted": True, "ledger_edit_or_waiver": False},
    "raw_sha256": raws,
    "prior_mapped_slice_red_preserved": {"run-0001": {"failed": 9, "passed": 1},
                            "run-0002": {"failed": 1, "passed": 2980},
                            "initial_10_case_exact_recovery_sha256": digest(initial)},
    "focused_actual_package_source4_exact_same": True,
    "prior_preview_focused_green": {"passed": 304, "new_preview_cases": 38, "deselected": 0},
    "baseline_sha256_from_gate": summary["baseline_sha256"],
    "gate_notes": summary["notes"],
    "acceptance_scope": "Finite historical read-only preview, actual-package imports, H1/private-state coherence, reduction independence and optional historical Stage A association only. Injected provider remains declared read-only, unauthenticated. Native currentness/ENTRY, complete RiskGate/evaluate/recheck/feasibility/admission, lifecycle/durable authority, FeeSource/effective18P, Linux vault, mandatory mail and whole R11/project remain INCOMPLETE.",
    "conclusion": "CLOSED for the historical preview slice: actual full Linux gate GREEN with 23904 passed per leg, zero deselections, unchanged exact known 5 failed/3 collection/115 skipped per leg and six mypy diagnostics; all 963 BEFORE-launch pinned bytes retained.",
}
OUT.write_text(json.dumps(receipt, indent=2) + "\n")
print(json.dumps({"receipt": str(OUT), "sha256": digest(OUT.read_bytes()), "conclusion": receipt["conclusion"]}))
