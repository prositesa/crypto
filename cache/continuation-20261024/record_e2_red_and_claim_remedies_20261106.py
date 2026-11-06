import hashlib
import json
from pathlib import Path
import runpy
import subprocess

ROOT = Path("C:/Users/NSDAA/CRYPTO")
Q = ROOT / ".cache/p6-full-closure/p5-native-order-machine-20261106"
result = json.loads((Q / "source-ready-v2/first-current-native/RESULT.json").read_text(encoding="utf-8"))
assert result["exit"] == 1 and result["source_archive_Git_worktree_identity_before_and_after"]
assert result["summary"]["steps"]["pytest-A"]["report"]["outcomes"] == {"failed": 3, "passed": 1399}
assert result["log_sha256"] == "fa69be992648925635d6481754d9b7bed9f54d03fc4aa30fcbb8c1e0edcbb5e6"
claim = {
    "status": "ACTUAL_RED_SOURCE_REMEDIES_CLAIMED_BEFORE_EDITS",
    "source": result["source"], "native": "1399 passed,3 failed,0skip on source2147/ZIP8e81; original evidence retained",
    "root_peer5": "HELD until affected architecture fixes qualify. Driver source is reviewed in principle, pristine source path corrected, but no native execution is released.",
    "HYG2_owner": "UID successor on original PR130; Root will integrate exact repaired source into active PR134",
    "HYG2_paths": ["src/trader/sys/service/app.py", "tests/unit/service/test_app.py"],
    "HYG2_task": "Remove real mutable module-global cleanup registry through actual explicit lifetime ownership; preserve physical retention, caller cancellation, independent Store/vault retirement and honest unconfirmed debt. Do not hide same mutable global behind a tuple/cache/class or add a hygiene exception. Add meaningful GC/caller-release native lifetime control, preserve original oracles. Source-complete release of PR130 is withdrawn pending this actual defect.",
    "E8_owner": "Root on active PR134",
    "E8_paths": ["src/trader/adapters/binance/trade_face.py", "tests/architecture/test_tripwires.py"],
    "E8_task": "Resolve legitimate NativeGateData type/bridge import against effective E8 boundary. Do not blindly broaden the allowlist or rename/re-export a forbidden dependency. A narrow explicit port contract must preserve no signing/HTTP/amend imports, original builder/context checks, and mutation guards. Root will review the actual source/spec before selecting the repair.",
}
(Q / "source-ready-v2/ACTUAL_RED_AND_REMEDY_CLAIM.json").write_text(json.dumps(claim, indent=2) + "\n", encoding="utf-8")
IQ = ROOT / ".cache/p6-full-closure/p6-safebox-vault-production-binding-20261105/authenticated-init-producer-audit-20261106"
import_claim = {
    "owner": "Root01a187fc / E11 successor author / win-naji",
    "branch": "codex/p6-sbox-import-legacy", "source_before": "d33b1098d5d18a409e8f5f1acfbaaade187c4a2e",
    "status": "IMPORT_SF1_01_REMEDY_CLAIM_BEFORE_SOURCE",
    "finding": "af5ca878c7aa4ed68114e9d46ea98c31db6dcf5549c2e5594cd2a5a919dbe6ef",
    "precedence": "SI7298 lines347/2110 require nlink1; QSI3A3 preserves vault format but does not waive the read guard. Root engineering ACK2ce8's multi-link source exception is superseded for this scope. Old bytes/evidence stay preserved.",
    "exact_source_paths": ["deploy/router/safebox_state.py", "src/trader_safebox/vault/import_legacy.py",
        "src/trader_safebox/data/MANIFEST.toml"],
    "whole_test_paths": ["tests/unit/deploy/test_safebox_initialization.py",
        "tests/safebox/vault/test_import_legacy.py", "tests/unit/deploy/test_root_initialization_transport.py"],
    "rules": "Enforce source primary single-link on both native Root and daemon, retain real nlink/FD/identity/flock/AEAD guards and target refusal. Correct only wrong-scope source-hardlink expectation/eligible public fixture preparation; preserve originals before change and keep every unrelated oracle/deadline/payload. Never alter private FileVault format or backup mechanics, unlink source backups, mutate real vaults or silently claim literal SF1 conformance while single=False.",
    "remaining": "Original FileVault can legitimately hardlink CURRENT primary. Strict refusal preserves format, but a real private-source single-link migration preparation producer remains an explicit SI9 prerequisite if needed; it is not authorized as a fabricated fixture proof or a guard waiver. No new prep source lease yet.",
    "next": "Successor claims same branch in HANDOFF before source. Focused ordinary source checks may run after static/AST/source freeze. Root performs nonauthor final delta review; genuine Root import/native/current-main/full gates still pending.",
}
(IQ / "ROOT_IMPORT_SF1_REMEDY_CLAIM.json").write_text(json.dumps(import_claim, indent=2) + "\n", encoding="utf-8")
e2 = (
    "Actual first current-input run on c4601f2e9/2147 files is RED:1399 passed,3 architecture failures,zero skipped. Source/archive/image stayed exact and owned containers are gone. "
    "All three V2 ordinary cases passed within that mixed run; this is not a GREEN architecture or whole gate. "
    "One failure is PR130's mutable module-global cleanup registry. Two are E8's closed face import checks rejecting the newly introduced NativeGateData module. "
    "UID claims the real cleanup ownership fix on original PR130 app.py and whole test_app.py; Root owns the E8 source/strict boundary disposition on this active PR134 branch. "
    "No broad hygiene/import exception is allowed. Preserve all old oracles, actual physical cleanup and unknown debt. "
    "The fixed five-case Root peer is held until the affected architecture qualifies; no Root run or full train is queued. "
    "Review/native/current inputs/factory/full acceptance stay explicit. Evidence: source-ready-v2/ACTUAL_RED_AND_REMEDY_CLAIM.json; raw fa69be99."
)
init = (
    "E11's integrated PR135 review found one P2: IMPORT-SF1-01. Both source readers admit a multi-link primary contrary to literal SI7298 SF-1 lines347/2110. "
    "Original FileVault really does link the current primary to backups, but that is not a spec amendment. Root corrects its older engineering ACK for this guard. "
    "E11 now succeeds UID on the same PR135 branch for the exact three production/hash files and three whole test files in ROOT_IMPORT_SF1_REMEDY_CLAIM.json. "
    "Enforce nlink1 on both Root and daemon, preserve format/backups/source bytes, and keep wrong-scope old evidence. "
    "A genuine private-source migration preparation remains a separate prerequisite when current primary is hardlinked; no such producer is claimed or proved by fixture preparation. "
    "No real vault access or native import occurred. Initialization/pins/state_id/slot/normal startup, native checks/current gates, merge/deployment and full P6 remain open."
)
helper = runpy.run_path(str(ROOT / ".cache/continuation-20261024/record_terminal_20261105.py"), run_name="helper")
head = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, encoding="utf-8").strip()
main = helper["update"](
    ROOT, head, "docs: preserve actual architecture RED and claim source remedies",
    [
        ("- **P5 native E2 persisted order machine CURRENT", "- **P5 native E2 persisted order machine CURRENT (Root01a187fc / UID cleanup repair / win-naji; PR134 DRAFT):** " + e2),
        ("| P5 native E2 persisted order machine |", "| P5 native E2 persisted order machine | Root01a187fc / UID cleanup repair / win-naji; PR134 DRAFT | Actual current run1399PASS3FAIL. HYG2 and E8 boundary source fixes claimed; Root peer held. Three V2 ordinary cases pass, architecture/whole acceptance do not. |"),
        ("- **P6 SI9 authenticated initialization and recovery CURRENT", "- **P6 SI9 authenticated initialization and recovery CURRENT (Root01a187fc / E11 successor / win-naji; PR135 DRAFT):** " + init),
        ("| P6 SI9 authenticated initialization and recovery |", "| P6 SI9 authenticated initialization and recovery | Root01a187fc / E11 successor / win-naji; PR135 DRAFT | Integrated review has IMPORT-SF1-01 P2. Strict nlink1 remedy claimed; source preparation, native tests and actual init/slot remain open. No acceptance. |"),
    ],
    "- ROOT فحص الاعتماديات انتهى بـ١٣٩٩ نجاحًا و٣ إخفاقات معمارية؛ إصلاحاتها موزعة الآن، والفحص التالي متوقف عليها. مراجعة الاستيراد وجدت شرط روابط ملف يحتاج تصحيحًا مطابقًا للخطة، مع إبقاء صيغة الخزنة والنسخ الاحتياطية محفوظة.",
    cleanup_root_summaries=True,
)
(Q / "source-ready-v2/RED_REMEDY_RECORD.json").write_text(json.dumps({"main": main, "result": result["log_sha256"]}, indent=2) + "\n", encoding="utf-8")
