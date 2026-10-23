"""Write epoch4/preparation-state-epoch4.json from the observed receipts (no claims beyond them).

Run: C:/Python314/python.exe -I write_state.py <epoch4 folder>
"""

import hashlib
import json
import sys
from pathlib import Path

E4 = Path(sys.argv[1]).resolve()


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def find(o: object, key: str) -> object:
    if isinstance(o, dict):
        if key in o:
            return o[key]
        for v in o.values():
            r = find(v, key)
            if r is not None:
                return r
    return None


def receipt(tree: str, label: str, log: str = "") -> dict[str, object]:
    base = E4 / tree / ".cache" / "linux-gate" / label
    if not base.is_dir():
        # The run directory was removed with the scratch .cache before the copy to w3f; the
        # wrapper's own console log (with its LINUX-GATE-RESULT line) is the kept receipt.
        text = (E4 / "evidence" / log).read_text(encoding="utf-8")
        line = next(row for row in text.splitlines() if row.startswith("LINUX-GATE-RESULT "))
        result = json.loads(line.removeprefix("LINUX-GATE-RESULT "))
        report = find(result, "report")
        return {
            "label": label,
            "run": "run-0001 (summary.json not kept; console log kept)",
            "verdict": "RED" if "RED " + label in text else None,
            "outcomes": None if not isinstance(report, dict) else report.get("outcomes"),
            "failures": None
            if not isinstance(report, dict)
            else [(f.get("id"), f.get("kind")) for f in report.get("failures", [])],
            "log": "evidence/" + log,
            "log_sha256": sha(E4 / "evidence" / log),
        }
    runs = sorted(p for p in base.iterdir() if p.is_dir())
    run = runs[-1]
    summary = json.loads((run / "summary.json").read_text(encoding="utf-8"))
    report = find(summary, "report")
    return {
        "label": label,
        "run": run.name,
        "verdict": summary.get("verdict"),
        "outcomes": None if not isinstance(report, dict) else report.get("outcomes"),
        "failures": None
        if not isinstance(report, dict)
        else [(f.get("id"), f.get("kind")) for f in report.get("failures", [])],
        "summary_sha256": sha(run / "summary.json"),
    }


proof = json.loads((E4 / "inverse-normalization-proof-epoch4.json").read_text(encoding="utf-8"))
paths = (
    "src/trader/marketdata/publisher.py",
    "src/trader/admin/ctl/market_source.py",
    "src/trader/risk/market_source.py",
    "tests/unit/ctl/test_native_quality_selective_forget.py",
)
state = {
    "task": "DQ-NQ-FORGET-REVIEW",
    "status": "EPOCH4_SOURCE_STATIC_CLEAN_PRIVATE_RUNTIME_OBSERVED_ROOT_AND_PEER_REVIEW_REQUIRED",
    "draft_epoch": 4,
    "not_claimed": [
        "No root review and no different-peer review of the epoch-4 bytes exist yet (the author's own pass is not a review)",
        "No adoption, no actual-tree change, no gate label, no R11 acceptance",
        "No UTC/current-source/69/18P/ENTRY authority, no direct session routing, no LE opening",
        "KCF BIRTH-HANDOFF01 is NOT resolved",
        "No universal Python mutation isolation (module globals, __defaults__, __globals__, __code__, closure cells)",
    ],
    "epochs_1_to_3_preserved": "all 26 pins of source-preparation-evidence-pins-r11-v1.json re-verified byte-exact; nothing outside epoch4/ was written",
    "source3_preimages": {p: proof["files"][p]["preimage_sha256"] for p in paths[:3]},
    "preimage_checks": {p: proof["files"][p]["preimage_checks"] for p in paths[:3]},
    "preimage_recheck_note": "Equal to HEAD blobs and files of the worktree (8bf76011f at build, 0e11b73aa at the final recheck; only docs/HANDOFF.md and docs/spec/readme-answers.md differ between them) and of the main checkout (2b1d46d5c then 7561752d4). The NEW test is absent at both HEADs.",
    "epoch4_sha256": {p: sha(E4 / "source" / p) for p in paths},
    "builder": {
        "edits": "tools/edits_epoch4.py",
        "edits_sha256": sha(E4 / "tools" / "edits_epoch4.py"),
        "build": "tools/build_epoch4.py",
        "build_sha256": sha(E4 / "tools" / "build_epoch4.py"),
        "hunks": proof["byte_inverse"]["hunk_count"],
        "test_input": "new-test/tests/unit/ctl/test_native_quality_selective_forget.py",
    },
    "inverse_proof": {
        "file": "inverse-normalization-proof-epoch4.json",
        "sha256": sha(E4 / "inverse-normalization-proof-epoch4.json"),
        "verdict": proof["verdict"],
        "tool": "tools/inverse_proof_epoch4.py",
        "per_file": {
            p: {
                "original_functions_exact": proof["files"][p]["observed"]["original_functions_exact"],
                "original_functions": proof["files"][p]["observed"]["original_functions"],
                "declared_changed_functions": proof["files"][p]["observed"]["changed_functions"],
                "new_top_level": proof["files"][p]["observed"]["new_top_level"],
                "changed_top_level_values": proof["files"][p]["observed"]["changed_top_level_values"],
                "new_class_members": proof["files"][p]["observed"]["new_class_members"],
                "changed_class_fields": proof["files"][p]["observed"]["changed_class_fields"],
                "added_imports": proof["files"][p]["observed"]["added_imports"],
            }
            for p in paths[:3]
        },
        "epoch3_publisher_module_docstring_equal": proof["epoch3_cross_check"][paths[0]][
            "module_docstring_equal"
        ],
    },
    "review": {
        "file": "review-epoch3-independent-v1.json",
        "sha256": sha(E4 / "review-epoch3-independent-v1.json"),
        "epoch3_verdict": "NOT CLEAR: F1 blocker (NameError at import), F2/F3/F4 major, F5-F8/F11 minor, F9/F10 info",
    },
    "contract_epoch4": {
        "pending": "Controller closes ('PASS',) for the original forget and keeps _PendingNativeForget(invocation, predecessor) with continuation None. Reset, abort, stale completion and a later forget/reset begin cannot reseed; only the same invocation's guarded abort clears a still-matching record.",
        "success": "After all original local work, the publisher offers the forget to the bound completion; the bound lease validates the retained defining completion before that same local pointer is called. The completion captures genuine raw snapshots, stages and claims one EMPTY completion, and the controller publishes under the same claimed lease with a Root CAS.",
        "projection": "Only requested predecessor symbols absent from genuine raw snapshots leave tracks/seen/symbols; global, link, resume and backward-step history and the last winner are unchanged; unknown/no-op restores the exact predecessor identity; a still-present requested predecessor symbol refuses the whole request.",
        "failure_containment": "NativeQualityUnavailableError inside the completion (e.g. a UTC-dependent world) only stales the attempt and closes history like the original; it never escapes VerdictPublisher.forget, so MarketHub._on_listing completes. Other exceptions keep the existing abort-then-raise pattern.",
        "limits": [
            "No new Clock read or UTC authority",
            "No real session routing or LE opening",
            "Existing 4-field runtime metadata unchanged",
            "_nq_lease and _nq_checked_lease byte-exact",
            "No actual files, shared docs, memory or git touched",
        ],
    },
    "statics_private_closure": {
        "closure": "epoch4/w4 = git archive of HEAD 8bf76011f + the four epoch-4 files",
        "windows_ruff_check": "All checks passed (evidence/e4-ruff.txt)",
        "windows_ruff_format": "4 files already formatted",
        "windows_mypy_strict_4_files": "only the 2 ledger-known L6 console.py errors, identical to HEAD with the existing producer test (evidence/e4-mypy-strict-win.txt, head-mypy-strict-win-with-producer-test.txt)",
        "linux_tools_final": receipt("w4", "DQ-NQ-FORGET-E4-FINAL-TOOLS"),
        "linux_tools_head_baseline": receipt("w0", "DQ-NQ-FORGET-HEAD-TOOLS"),
        "linux_tools_note": "ruff-check, ruff-format, lint-imports (22 kept, 0 broken) and lock-verify exit 0; mypy exit 1 with 40 errors identical to the pristine HEAD baseline (0 epoch-4-only): 6 ledger debts (L6/L7) plus 34 from HEAD's committed scanner modules importing the uncommitted trader_domain/scan_vocab.py (P10 lane, not this task).",
    },
    "private_runtime": {
        "authority_note": "Private scratch-closure observations only; not a gate, not adoption.",
        "epoch3_observe": receipt("w3", "DQ-NQ-FORGET-E3-OBSERVE", "e3-linux-legB-observe.log"),
        "epoch3_probe_with_one_import_line": receipt("w3f", "DQ-NQ-FORGET-E3F-PROBE"),
        "epoch4_final_focus": receipt("w4", "DQ-NQ-FORGET-E4-FINAL-FOCUS"),
        "epoch4_final_focus_note": "4424 passed, 1 failed in 1379 s. The only failure is tests/architecture/test_process_boundaries.py::test_every_import_respects_the_process_boundaries, the ledger-known IMP-3 debt (owner L7, fingerprint 035b2369 equal to scripts/linux_ledger.json); the single-leg command prints RED because it applies no ledger. Inputs pinned in evidence/e4-final-inputs.sha256.",
        "epoch4_final_newtest": receipt("w4", "DQ-NQ-FORGET-E4-FINAL-NEWTEST"),
        "epoch4_final_newtest_note": "12 passed, every case listed PASSED with -rA (evidence/e4-final-linux-legB-newtest.log).",
        "interrupted_without_verdict": [
            "DQ-NQ-FORGET-E4-BROAD run-0001: stopped by me at about 10% (exit 143) because the broad selection would exceed the 3600 s single-run limit under 5 parallel lanes; no failure seen before the stop; no verdict",
            "DQ-NQ-FORGET-E4-FOCUS run-0001: stopped by me at about 1% to rerun on the final bytes (F11 guard); no verdict",
        ],
        "windows_pytest": "Native-world tests cannot be collected on Windows at HEAD or epoch 4 (trader.store.writer_lock imports fcntl; product is Linux-only); test_publisher.py + test_owned_source_values.py + risk/test_market_source.py: 142 passed on both HEAD and epoch 4 (evidence/w0-, w4-windows-pytest-marketdata.txt)",
    },
    "new_test": {
        "path": paths[3],
        "cases": 12,
        "families": 11,
        "from_epoch3": 11,
        "new": ["test_utc_dependent_listing_removal_keeps_legacy_forget_and_burns_history"],
    },
    "scratch_closures_note": "w0 (HEAD), w3 (epoch 3), w3f (epoch 3 + one import line + probe), w4 (epoch 4) were mirrored by the background CRYPTO sync into origin/sync-state (about 4,290 files; identical blobs dedup). They are left in place: deleting them would exceed the sync's 100-deletion guard. Removing them is the lead's decision (sync --allow-deletions).",
    "known_remaining_review_items": [
        "Root review and a different-peer review CLEAR on these exact epoch-4 bytes (acceptance). Reviewers start from review-epoch3-independent-v1.json, inverse-normalization-proof-epoch4.json and the three *.epoch4.diff files.",
        "Before adoption, coordinate with the R11 batch-2 owner (PR #4 on claude/project-status-remaining-dd262f).",
        "Adoption needs a separate claim, then a focused normal run and a whole gate; the current HEAD whole-tree mypy is RED for the unrelated scan_vocab reason until that lane commits the module.",
        "Pre-call rewriting of the publisher's module-global reader stays outside the claim (same premise as _produce_native_quality); KCF BIRTH-HANDOFF01 stays OPEN.",
    ],
    "exact_next_step": "Root review then a different-peer review of the epoch-4 bytes pinned here (no rebuild needed: tools/build_epoch4.py reproduces them from preimages). If both CLEAR: coordinate with the PR #4 owner, claim the four paths on the HANDOFF board, copy the exact bytes, run a normal focused leg B on the same selection as DQ-NQ-FORGET-E4-FINAL-FOCUS, then a whole gate. Any review finding goes into a preserved epoch 5.",
}
(E4 / "preparation-state-epoch4.json").write_text(
    json.dumps(state, indent=1) + "\n", encoding="utf-8", newline="\n"
)
print(json.dumps(state["private_runtime"]["epoch4_final_focus"], indent=1))
