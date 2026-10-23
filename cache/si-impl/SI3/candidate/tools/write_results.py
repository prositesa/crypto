"""SB-SI3-CONS: the one result record of the task, candidate/results.json.

Reads only the task's own evidence (and the two input documents it pins); recomputes the numbers
it states from the raw receipts; ends with a sha256 manifest of every file under candidate/
(except work/, the deleted scratch area) and of rebase-map.json, so an independent reviewer can
check that nothing moved after this record.
Run: C:/Python314/python.exe -I write_results.py
"""

import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
CANDIDATE = HERE.parent
SI3 = CANDIDATE.parent
CRYPTO = CANDIDATE.parents[3]
WORKTREE = CRYPTO / ".claude" / "worktrees" / "project-status-remaining-dd262f"
EV = CANDIDATE / "evidence"

# What each closed part claimed for its own suite, and the modules that hold it in the union.
PART_SUITES = [
    ("secret-masker", 125, ["test_masker_floor.py", "test_scrub.py", "test_secret.py",
                            "test_secret_scan.py"]),
    ("keyintake (553 = key385 + Secret/Masker125 + intake43)", 553 - 125,
     ["test_vault_key.py", "test_key_intake.py"]),
    ("vault-contract", 86, ["test_vault_contract.py", "test_names.py", "test_portable_contract.py"]),
    ("file-header", 125, ["test_file_header.py"]),
    ("subkeys (39 new)", 39, ["test_subkeys.py"]),
    ("envelope / authenticated-payload", 73, ["test_authenticated_payload.py"]),
    ("entry-payload", 82, ["test_entry_payload.py"]),
    ("index-codec", 171, ["test_index_codec.py"]),
    ("composition", 133, ["test_composition.py"]),
    ("authenticated-reader", 70, ["test_file_vault_read.py"]),
    ("atomic-writer", 53, ["test_atomic_file_replace.py"]),
    ("held-auth-reader (28 new; with reader70 = 98)", 28, ["test_held_index_auth.py"]),
    ("native-duration (test_duration.py part of the 47; the other 31 test the tracked CLK "
     "proposal, not merged)", 16, ["../test_duration.py"]),
]


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load(path: Path) -> dict:
    return json.loads(path.read_bytes())


def collected() -> dict[str, int]:
    log = (EV / "linux-gate-collect/leg-B/pytest-B.log").read_text(encoding="utf-8")
    counts = {}
    for line in log.splitlines():
        if line.endswith(tuple("0123456789")) and ".py: " in line:
            name, number = line.rsplit(": ", 1)
            counts[name.removeprefix("vault/")] = int(number)
    return counts


def leg(path: str, step: str) -> dict:
    summary = load(EV / path / "summary.json")
    report = summary["steps"][step]["report"]
    return {"verdict": summary["verdict"], "machine": summary["machine"],
            "python": summary["python"], "pytest_exit": summary["steps"][step]["exit"],
            "pytest_seconds": summary["steps"][step]["seconds"], "outcomes": report["outcomes"],
            "skips": report["skips"], "deselected": report["deselected"],
            "failures": len(report["failures"]),
            "summary_sha256": sha(EV / path / "summary.json"),
            "log_sha256": sha(EV / path / f"{step}.log")}


def main() -> int:
    part_pins = load(EV / "part-pins.json")
    provenance = load(CANDIDATE / "provenance.json")
    rebase = load(SI3 / "rebase-map.json")
    counts = collected()
    suites = []
    for name, claimed, modules in PART_SUITES:
        observed = sum(counts[m.removeprefix("../")] for m in modules)
        suites.append({"part": name, "claimed": claimed, "union_modules": modules,
                       "collected_in_union": observed, "equal": observed == claimed})
    windows = load(EV / "windows-pytest/run-0001/receipt.json")
    totals = {"closure_documents": 0, "links_equal": 0, "links": 0, "source_pins_equal": 0,
              "source_pins": 0, "evidence_pins_equal": 0, "evidence_pins_different": 0,
              "evidence_pins_missing": 0, "tracked_preimage_pins_left_to_rebase_map": 0}
    for row in part_pins["summary"]:
        equal, total = (int(x) for x in row["links_equal"].split("/"))
        totals["closure_documents"] += row["closure_docs"]
        totals["links_equal"] += equal
        totals["links"] += total
        totals["source_pins_equal"] += row["source_pins_equal"]
        totals["source_pins"] += row["source_pins_total"]
        totals["evidence_pins_equal"] += row["evidence_equal"]
        totals["evidence_pins_different"] += row["evidence_different"]
        totals["evidence_pins_missing"] += row["evidence_missing_in_cache"]
        totals["tracked_preimage_pins_left_to_rebase_map"] += row["tracked_preimages"]
    record = {
        "task": "SB-SI3-CONS",
        "title": "One consolidated SI3 cache candidate plus a rebase map against the current trees",
        "author": "Claude 85437152 (workflow engineer subagent), laptop win-naji, 2026-10-23",
        "status": "DONE_PENDING_INDEPENDENT_REVIEW_NOT_ADOPTED",
        "inputs": {
            "round2.json": sha(WORKTREE / ".cache/claude-85437152/takeover/round2.json"),
            "decisions.md": sha(SI3 / "decisions.md"),
            "user_answer_Q-SI3-1": "1 = program-side vault until SI9, no lock opened "
                                   "(readme-answers 2026-10-23, commit 7561752d4)",
        },
        "step1_part_pins": {
            "record": "evidence/part-pins.json", "sha256": sha(EV / "part-pins.json"),
            "verdict": part_pins["verdict"], "parts": len(part_pins["parts"]), **totals,
            "per_part": part_pins["summary"],
        },
        "step2_merged_tree": {
            "tree": "tree/", "tree_pins": "tree-pins.json",
            "tree_pins_sha256": sha(CANDIDATE / "tree-pins.json"),
            "provenance_sha256": sha(CANDIDATE / "provenance.json"),
            "files": provenance["files"], "from_part": provenance["from_part_counts"],
            "every_file_is_the_newest_closed_version": provenance["not_newest"] == [],
            "every_file_byte_equal_to_a_verified_closure_pin": True,
            "not_merged": provenance["not_merged"],
        },
        "statics3": {
            "targets": ["src/trader_safebox", "tests/safebox"], "files": 40,
            "config": "tree/pyproject.toml (main 83454d8b + the duration's two TID251 lines)",
            "windows_run_0001": load(EV / "statics/windows-run-0001/receipt.json")["exits"],
            "linux_run_0001": {
                "exits": load(EV / "statics/linux-run-0001/receipt.json")["exits"],
                "kept_RED_harness_artifact": "ruff EXE002 x40: the Windows bind mount shows every "
                                             "file 0755; the gate snapshot writes 0644, so the "
                                             "runner now normalises modes the same way"},
            "linux_run_0002": load(EV / "statics/linux-run-0002/receipt.json")["exits"],
            "findings_in_green_runs": 0,
        },
        "union_run_linux_x64": {
            "selection": ["tests/safebox/vault", "tests/safebox/test_duration.py"],
            "tree": "scratch git archive of the PR branch 8bf76011 + the candidate at its tracked "
                    "paths (pyproject.toml not overlaid); candidate-relevant paths unchanged up to "
                    "the PR head of the rebase map",
            "ini": "tests/safebox/pytest.ini (strict markers/config, importlib, warnings=error)",
            "vault_tmpfs_leg_A": leg("linux-gate-vault-tmpfs/leg-A", "pytest-A"),
            "vault_tmpfs_leg_B": leg("linux-gate-vault-tmpfs/leg-B", "pytest-B"),
            "harness_delta_from_plain_gate_leg": "--tmpfs /vault-test:rw,noexec,mode=0700,"
                                                 "uid=1000,gid=1000,size=16777216 (the parts' own "
                                                 "harness mount); nothing else",
            "plain_gate_leg_A": leg("linux-gate-plain/leg-A", "pytest-A"),
            "plain_gate_leg_B": leg("linux-gate-plain/leg-B", "pytest-B"),
            "collected_per_module_leg_B": counts,
            "collected_total": sum(counts.values()),
            "union_equals_sum_of_part_suites": all(s["equal"] for s in suites),
            "part_suites": suites,
        },
        "windows_supplementary": {
            "summary": windows["summary_line"], "junit": windows["junit_counts"],
            "causes": windows["not_passed_reasons"],
            "meaning": "Windows-only limits (no fcntl/O_NOFOLLOW, handle semantics for the FIFO "
                       "intake, the 32767-character environment limit on two NUL-id cases); the "
                       "product is Linux only and every case passed on Linux",
        },
        "informational": {
            "frozen_boundary_on_overlay": {
                "outcomes": load(EV / "linux-gate-boundary/leg-B/summary.json")["steps"]
                ["pytest-B"]["report"]["outcomes"],
                "failed": ["test_the_manifest_lists_exactly_the_safe_box_files (38 rows "
                           "missing, B1)",
                           "test_importing_every_safe_box_module_loads_no_trader_and_no_other_"
                           "package (_cffi_backend, _openssl, B2)"],
            },
            "crypto_closure_probe": "evidence/probe-crypto-closure.json",
            "head_scanners_over_candidate_src": "evidence/statics/linux-run-0002 (B3)",
        },
        "rebase_map": {
            "path": "C:/Users/NSDAA/CRYPTO/.cache/si-impl/SI3/rebase-map.json",
            "sha256": sha(SI3 / "rebase-map.json"),
            "trees": {k: rebase["trees"][k] for k in ("main", "pr_head", "runs_tree_commit")},
            "summary": rebase["summary"],
            "stale_preimages": [
                f"{r['path']}: pinned {str(r['pinned'])[:8]}, main {str(r['main'])[:8]}, "
                f"PR {str(r['pr'])[:8]} -> {r['status']} ({r['kind']}, {r['part'][:40]})"
                for r in rebase["stale_preimages"]],
        },
        "deviations": [
            "The plain linux_gate pytest legs cannot run the 137 file-I/O cases (no /vault-test "
            "tmpfs); the authoritative union run is the same gate leg plus that one mount, as "
            "every closed file-I/O part ran (run_gate_leg_vault_tmpfs.py wraps create_args only).",
            "pyproject.toml of the tree is the statics configuration only (not overlaid in the "
            "whole-tree runs; a tracked file to be re-patched, B5).",
            "Linux statics run-0001 RED is a harness artifact (file modes), kept; run-0002 GREEN.",
            "No ARM64 run of the merged tree (gate b belongs to adoption; the duration ARM RED "
            "stays CLOSED RED, no retry).",
            "The duration part's 31 tracked-file CLK tests are not in the union: their preimage "
            "test_tripwires.py is stale on the PR branch (rebase map).",
        ],
        "open_items": [
            "Independent review of this candidate (acceptance: it closes the task).",
            "B2 is NEW and needs the lead: the INVARIANT runtime-closure node of test_boundary.py "
            "(:148-157) refuses _cffi_backend/_openssl, which any cryptography submodule import "
            "loads; the user's Q-SI3-1 answer keeps test_boundary.py untouched, so the box vault "
            "cannot be adopted as designed until the lead/user settle it (LOCKED).",
            "B1 MANIFEST rows, B3 SB_GRANTS/CLK, B4 gate /vault-test mount, B5 TID251 lines: all "
            "adoption-time work, after slot #34 (P4-V) and the SAFE_BOX two-vendor review.",
        ],
        "nothing_adopted": "no tracked file, MANIFEST row, grant, git write, sync, router, "
                           "account, model or mail action",
    }
    files = sorted(p for p in CANDIDATE.rglob("*")
                   if p.is_file() and "work" not in p.relative_to(CANDIDATE).parts
                   and p.name != "results.json")
    record["manifest"] = {p.relative_to(CANDIDATE).as_posix(): sha(p) for p in files}
    out = CANDIDATE / "results.json"
    out.write_bytes((json.dumps(record, indent=1) + "\n").encode())
    print(json.dumps({"out": str(out), "sha256": sha(out), "status": record["status"],
                      "union": record["union_run_linux_x64"]["collected_total"],
                      "suites_equal": record["union_run_linux_x64"]
                      ["union_equals_sum_of_part_suites"],
                      "manifest_files": len(record["manifest"])}, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
