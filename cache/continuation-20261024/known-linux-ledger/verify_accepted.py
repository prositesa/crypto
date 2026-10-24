"""Compare preserved GREEN/RED gate evidence to the unchanged ledger; no tests or gate runs."""

import hashlib
import json
from pathlib import Path
import subprocess


ROOT = Path("C:/Users/NSDAA/CRYPTO")
WT = ROOT / ".claude/worktrees/codex-phase4-integration"
OUT = ROOT / ".cache/continuation-20261024/known-linux-ledger"
LEDGER = WT / "scripts/linux_ledger.json"
GATES = {
    "P4-R11-B1_GREEN": ROOT / ".cache/linux-gate/P4-R11-B1/run-0001",
    "KR1_RED": ROOT / ".cache/continuation-20261024/kr1/gate-336f8432f/source/.cache/linux-gate/KR1/run-0001",
    "MV8_RED": ROOT / ".cache/continuation-20261024/linux-archives/MV8-REPAIRED/source/.cache/linux-gate/MV8/run-0001",
    "KR5_RED": ROOT / ".cache/continuation-20261024/linux-archives/KR5-FOCUSED/source/.cache/linux-gate/KR5/run-0001",
}


def read(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def key(entry: dict) -> tuple:
    return entry["id"], entry["kind"], entry["leg"]


def git(*args: str) -> bytes:
    return subprocess.run(["git", "-c", "core.fsmonitor=false", *args], cwd=WT, capture_output=True, check=True).stdout


ledger = read(LEDGER)
pytest_rows = {key(entry): entry for entry in ledger["pytest"]}
assert len(pytest_rows) == 16
expected_mypy = {(entry["file"], entry["code"], entry["message"]): entry["count"] for entry in ledger["mypy"]}
expected_skips = {entry["reason"]: entry["ceiling"] for entry in ledger["skips"]}
proofs = {}
for name, folder in GATES.items():
    summary = read(folder / "summary.json")
    observed = read(folder / "observed-ledger.json")
    known = {key(entry): entry for entry in observed["pytest"] if key(entry) in pytest_rows}
    assert set(known) == set(pytest_rows)
    assert all(known[k]["fingerprint"] == pytest_rows[k]["fingerprint"] and known[k]["owner"] == pytest_rows[k]["owner"] for k in known)
    seen_mypy = {(entry["file"], entry["code"], entry["message"]): entry["count"] for entry in observed["mypy"]}
    assert seen_mypy == expected_mypy
    skips = {entry["reason"]: entry["ceiling"] for entry in observed["skips"]}
    assert skips == expected_skips
    proofs[name] = {
        "folder": str(folder),
        "verdict": summary["verdict"],
        "findings": summary["findings"],
        "counts": summary["counts"],
        "ledger_sha256": summary["ledger_sha256"],
        "baseline_sha256": summary["baseline_sha256"],
        "all_16_pytest_rows_exact_fingerprint_and_owner": True,
        "all_6_mypy_diagnostics_exact_four_rows_and_counts": True,
        "both_skip_reasons_and_115_ceiling_exact": True,
        "summary_sha256": hashlib.sha256((folder / "summary.json").read_bytes()).hexdigest(),
        "observed_ledger_sha256": hashlib.sha256((folder / "observed-ledger.json").read_bytes()).hexdigest(),
    }

assert proofs["P4-R11-B1_GREEN"]["verdict"] == "GREEN"
assert not proofs["P4-R11-B1_GREEN"]["findings"]
original_copy = ROOT / ".claude/worktrees/project-status-remaining-dd262f/.cache/linux-gate/P4-R11-B1/run-0001/summary.json"
assert original_copy.read_bytes() == (GATES["P4-R11-B1_GREEN"] / "summary.json").read_bytes()
current_head = git("rev-parse", "HEAD").decode().strip()
main_head = git("rev-parse", "main").decode().strip()
git("merge-base", "--is-ancestor", "01bfee03", "main")
paths = (
    "src/trader/admin/vault/windows.py",
    "src/trader/admin/vault/console.py",
    "src/trader/admin/vault/__main__.py",
    "src/trader/admin/ctl/entry.py",
    "tests/unit/vault/test_windows_real.py",
    "tests/unit/vault/test_commands.py",
    "tests/unit/vault/support.py",
    "tests/architecture/test_process_boundaries.py",
    "tests/architecture/rules/imports.py",
)
source_pins = {}
for path in paths:
    current = (WT / path).read_bytes().replace(b"\r\n", b"\n")
    old = git("show", f"336f8432f:{path}").replace(b"\r\n", b"\n")
    assert current == old
    source_pins[path] = hashlib.sha256(current).hexdigest()

report = {
    "status": "KNOWN_DEBT_EXACTLY_ACCEPTED_BY_PRIOR_GREEN_NOT_REPAIRED_IN_ASSEMBLY",
    "method": "Read-only comparison of preserved raw reports, ledger JSON, source bytes and Git ancestry; zero pytest/mypy/gate execution.",
    "assembled_head": current_head,
    "main_head": main_head,
    "B1_source_01bfee03_is_ancestor_of_main": True,
    "B1_canonical_and_original_summary_bytes_equal": True,
    "ledger_normalized_lf_sha256": hashlib.sha256(LEDGER.read_bytes().replace(b"\r\n", b"\n")).hexdigest(),
    "gates": proofs,
    "pytest_entries": list(pytest_rows.values()),
    "mypy_entries": ledger["mypy"],
    "skip_entries": ledger["skips"],
    "nine_causal_source_files_unchanged_from_336f": source_pins,
    "gate_policy": {
        "source": "scripts/linux_gate.py expected_steps, _mypy_findings, _pytest_findings, _skip_findings, _owner_findings, compare",
        "result": "Formal GREEN is allowed with these exact ledger entries for a P4/non-L<n> label when every other finding is absent and report floors/setup/skip counts match; raw pytest/mypy need not exit zero.",
        "owner_order": "P4 task labels produce an explicit owner-order-not-checked note; L6/L7 migration labels impose their plan owner ordering.",
        "not_an_approval": "Future combined outcome must be measured; this is proof of pre-existing accepted ledger debt, not a forecast or Linux-vault completion claim.",
    },
    "ownership": {
        "L6": "3 ctl collections, 4 vault command failures, 2 console mypy errors; encrypted file-vault/lazy factory/console migration.",
        "L7": "1 process-boundary failure, 4 Windows-test mypy errors, 115 Windows skips; planned Windows-backend removal/strict ledger close.",
        "board": "Existing Linux SAFE BOX foundation SI3/SI7 handover to Codex remains a distinct unfinished claim; current integration claim does not adopt or complete L6/L7.",
    },
}
output = OUT / "accepted-proof.json"
output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
print(json.dumps({"receipt": str(output), "status": report["status"], "assembled_head": current_head, "B1_verdict": proofs["P4-R11-B1_GREEN"]["verdict"], "B1_counts": proofs["P4-R11-B1_GREEN"]["counts"], "source_paths": len(source_pins)}))
