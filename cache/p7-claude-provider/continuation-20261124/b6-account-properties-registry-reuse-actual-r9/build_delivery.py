"""Static byte/archive proof only; imports no product or test modules."""

import hashlib
import json
from pathlib import Path
import subprocess
import zipfile


ROOT = Path(__file__).parent
WT = Path("C:/Users/NSDAA/CRYPTO/.claude/worktrees/p7-account-properties-01a20b62")
FROZEN = ROOT.parent / "b6-account-properties-registry-reuse-r9"
BASE = "6c332aaca112b0d86027f731c9d2987c1ec568cb"
TESTED = "95c6dbe3db70eb8e52b890087bfcf638ed308f40"
EXPECTED_FINAL = "8f9a7780b2d09bc7bad648e8a878ffe777fed10e"
BRANCH = "codex/p7-account-properties-01a20b62"
REL = "tests/unit/brain/test_account_properties.py"
LABEL = "DIAG-P7-ACCOUNT4-REUSE-95C6DBE-B-20261125"
DOCS = ["docs/HANDOFF.md", "docs/spec/lessons.md", "docs/spec/mistakes-ledger.md"]


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def git(*args: str) -> bytes:
    return subprocess.run(["git", *args], cwd=WT, check=True, capture_output=True).stdout


def save(name: str, data: bytes) -> None:
    path = ROOT / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)


def save_json(name: str, value: object) -> None:
    save(name, (json.dumps(value, indent=2, ensure_ascii=False) + "\n").encode())


head = git("rev-parse", "HEAD").decode().strip()
assert head == EXPECTED_FINAL
status = git("status", "--porcelain").decode().splitlines()
assert not status
assert git("branch", "--show-current").decode().strip() == BRANCH
remote = git("ls-remote", "origin", f"refs/heads/{BRANCH}").decode().split()[0]
assert remote == head
changed = git("diff", "--name-only", BASE, head).decode().splitlines()
after_test = git("diff", "--name-only", TESTED, head).decode().splitlines()
assert set(changed) == {REL, *DOCS}
assert set(after_test) == set(DOCS)
source = git("show", f"{head}:{REL}")
assert source == (WT / REL).read_bytes() == (FROZEN / "source" / REL).read_bytes()
assert sha(source) == "c660c9301dbc97fb17fd0376f856cf763a4790b3f761dac9f452a531166b39e0"
assert sha(git("show", f"{BASE}:{REL}")) == "64b487e0dbd976c266d4edbaf83a5b2d538fcbc99f5b1bea3f2a3565ae7596fd"
assert not git("ls-files", "tests/unit/brain/account_property_cost_probe.py")
patch = git("diff", "--full-index", "--binary", BASE, head, "--", REL)
assert patch == (FROZEN / "registry-reuse.patch").read_bytes()
for rel in [REL, *DOCS]:
    save("source/" + rel, git("show", f"{head}:{rel}"))
save("ADOPTED_REGISTRY_REUSE.patch", patch)
for name in ["EXACT_COVERAGE_AND_LIFETIME_PROOF.json", "CONTEXT_PINS.json", "APPLY_PROOF.json"]:
    save("FROZEN_" + name, (FROZEN / name).read_bytes())
save("FROZEN_MANIFEST.json", (FROZEN / "MANIFEST.json").read_bytes())

result = json.loads((ROOT / LABEL / "result.json").read_text())
proof = json.loads((ROOT / "ACTUAL_RESULT_PROOF.json").read_text())
assert result["status"] == "DIAG_GREEN" and result["exit"] == 0
assert result["head"] == TESTED and result["worktree_removed"] is True
assert result["identity"] == "PROVEN_CLEAN_AND_UNCHANGED"
assert result["summary_body"]["steps"]["pytest-B"]["report"]["outcomes"] == {"passed": 2}
assert proof["owned_freeze_absent"] and proof["owned_labeled_container_absent"]
archive = Path(result["archive"])
assert sha(archive.read_bytes()) == result["archive_sha256"]
with zipfile.ZipFile(archive) as z:
    assert z.testzip() is None and len(z.namelist()) == 8
    assert len(z.namelist()) == len(set(z.namelist()))
    log = z.read("linux-gate/run-0001/pytest-B.log")
    assert sha(log) == proof["raw_pytest_log_sha256"]
    assert b"2 passed in 34.14s" in log
save("OFFICIAL_RUNTIME_ARCHIVE.zip", archive.read_bytes())
save("RAW_OFFICIAL_PYTEST.log", log)
receipt = Path(result["receipt"])
save("OFFICIAL_RECEIPT.json", receipt.read_bytes())
finish = json.loads((ROOT / "SYNC_FINISH.json").read_text())
assert finish["terminal"] is True
save_json("SYNC_START.json", {"session": 83982, "exit": 1, "state": "LOCK_HELD", "terminal": True, "source": "previous task terminal tool observation retained in handoff context", "retry_or_bypass": False})
save_json("SYNC_CLAIM.json", {"session": 12514, "exit": 1, "state": "LOCK_HELD", "terminal": True, "source": "Root message explicitly confirmed terminal before source GO", "retry_or_bypass": False})
custody = {
    "format": "p7.account4.registry-reuse.source-custody.v1",
    "base": BASE,
    "claim": "611566e24c667c930f4eaf0cc867caa3b7c60a47",
    "tested_head": TESTED,
    "final_clean_pushed_head": head,
    "remote_head_verified": remote,
    "branch": BRANCH,
    "worktree": str(WT),
    "status_porcelain": status,
    "source_path": REL,
    "original_sha256": "64b487e0dbd976c266d4edbaf83a5b2d538fcbc99f5b1bea3f2a3565ae7596fd",
    "adopted_sha256": sha(source),
    "full_index_patch_sha256": sha(patch),
    "changed_paths_since_base": changed,
    "after_test_docs_only_paths": after_test,
    "all_other_tracked_product_shared_profile_tools_config_owners_held": True,
    "source_worktree_retained_clean": True,
    "diagnostic_plugin_absent": True,
    "custody": "RETURN Root P7 ONLY; exclusive property path, no P6 grant",
    "future_write_or_runtime_delegation": False,
    "review_qualification_or_phase_acceptance": False,
}
save_json("SOURCE_CUSTODY.json", custody)
save("ACTUAL_RESULT.md", ("R9: original two properties passed in 34.14s on exact clean source " + TESTED + ".\n\n"
    "Account sequence: 26.99s call; runner sequence: 0.19s call; account setup: 0.11s. Official pytest step: 36.5s; snapshot: 81.0s; install: 2.2s; receipted wall: 128.62983469991013s; max RSS: 216224KiB.\n\n"
    "Original unprofiled baseline 54.10s is retained. Hypothesis traces and concurrent load were not isolated, so this is not a controlled causal speed measurement. The PLAN target about 3s for all four dev property files remains NOT_MET. No example/profile/health/deadline/durability changes. No profiling plugin, control or mutant executed.\n\n"
    "Actual native Registry schema is reused locally. Settings, state, files, original runtime/admin/journal and real fsync remain fresh; original property assertions, strategies and examples are preserved. Private Registry tables are immutable by narrow serial test use, not deep frozen. The temporary admin binding is restored after original owner close.\n\n"
    "Original receipt is terminal exit0 and source/index unchanged. Runtime archive has 8 CRC/byte-verified members. Official owned freeze and labeled container were removed. Final follow-up changes docs only. Source custody RETURN Root P7 ONLY; no phase qualification or further runtime grant.\n").encode())

names = ["source/" + rel for rel in [REL, *DOCS]] + [
    "ADOPTED_REGISTRY_REUSE.patch", "FROZEN_MANIFEST.json", "FROZEN_EXACT_COVERAGE_AND_LIFETIME_PROOF.json",
    "FROZEN_CONTEXT_PINS.json", "FROZEN_APPLY_PROOF.json", "CLAIM_AND_BEFORE.json", "ACTUAL_SOURCE_CONTEXT.json",
    "STATIC_RUFF.json", "STATIC_FORMAT.json", "STATIC_MYPY.json", "ACTUAL_RESULT_PROOF.json", "SOURCE_CUSTODY.json",
    "ACTUAL_RESULT.md", "SYNC_START.json", "SYNC_CLAIM.json", "SYNC_FINISH.json", "OFFICIAL_RUNTIME_ARCHIVE.zip",
    "RAW_OFFICIAL_PYTEST.log", "OFFICIAL_RECEIPT.json", "run_registry_reuse_diag.py",
    f"{LABEL}/result.json", f"{LABEL}/source.json", f"{LABEL}/launcher.py",
]
payload = [{"path": n, "sha256": sha((ROOT / n).read_bytes()), "bytes": (ROOT / n).stat().st_size} for n in names]
zip_path = ROOT / "ACCOUNT4_REGISTRY_REUSE_ACTUAL_DELIVERY.zip"
with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as z:
    for n in names:
        z.write(ROOT / n, n)
with zipfile.ZipFile(zip_path) as z:
    assert z.testzip() is None and z.namelist() == names
    for n in names:
        assert z.read(n) == (ROOT / n).read_bytes()
delivery = {
    "format": "p7.account4.registry-reuse.actual-delivery.v1",
    "state": "TERMINAL_FUNCTIONAL_GREEN2_TARGET_NOT_MET_RETURNED",
    "tested_head": TESTED,
    "final_clean_pushed_head": head,
    "source_custody": custody,
    "static": "actual-path AST/Ruff/format/normal strict Mypy GREEN, original source preservation and frozen AST coverage held",
    "runtime": proof,
    "runtime_receipt": str(receipt),
    "runtime_result": str(ROOT / LABEL / "result.json"),
    "before_source_context_is_historical": "ACTUAL_SOURCE_CONTEXT planned/no-after fields describe the pre-run boundary; terminal result/proof supersede only runtime status",
    "sync": {"start": "terminalLOCK_HELD preserved", "claim": "terminalLOCK_HELD preserved before GO/write", "finish": finish},
    "causal_controls_mutants": "CACHE-only proposal prepared independently; UNRUN and not part of actual adopted source",
    "further_runtime_or_source_delegation": False,
    "whole_phase_or_qualifying_credit": False,
    "delivery_archive": {"path": str(zip_path), "sha256": sha(zip_path.read_bytes()), "CRC": "PASS", "byte_exact_members": len(names)},
    "payload": payload,
}
save_json("DELIVERY.json", delivery)
print(json.dumps({"DELIVERY": str(ROOT / "DELIVERY.json"), "sha256": sha((ROOT / "DELIVERY.json").read_bytes()), "final_head": head, "zip_sha256": sha(zip_path.read_bytes()), "members": len(names)}))
