"""Package this one paired diagnostic with byte proofs; no product imports."""

import hashlib
import json
from pathlib import Path
import subprocess
import zipfile


AREA = Path(__file__).parent
WT = Path("C:/Users/NSDAA/CRYPTO/.claude/worktrees/p7-account4-reuse-control-01a20b62")
BRANCH = "codex/p7-account4-reuse-control-01a20b62"
BASE = "8f9a7780b2d09bc7bad648e8a878ffe777fed10e"
FINAL = "a5ae824bec200f701cb55526f30536a9f16b2afd"
CONTROL = "tests/unit/brain/test_account_registry_reuse_control.py"
PROPERTY = "tests/unit/brain/test_account_properties.py"
DOCS = ["docs/HANDOFF.md", "docs/spec/lessons.md", "docs/spec/mistakes-ledger.md"]
PACKET = AREA.parent / "b6-account-properties-registry-reuse-r9/paired-control"


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def git(*args: str) -> bytes:
    return subprocess.run(["git", *args], cwd=WT, check=True, capture_output=True).stdout


def save(path: str, data: bytes) -> None:
    target = AREA / path
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(data)


def save_json(path: str, value: object) -> None:
    save(path, (json.dumps(value, indent=2) + "\n").encode())


fixed = json.loads((AREA / "fixed_source.json").read_bytes())
mutant = json.loads((AREA / "mutant_source.json").read_bytes())
proofs = {mode: json.loads((AREA / (mode.upper() + "_RUNTIME_PROOF.json")).read_bytes()) for mode in ("fixed", "mutant")}
assert proofs["fixed"]["status"] == "FIXED_CONTROL_GREEN"
assert proofs["mutant"]["status"] == "EXPECTED_MUTANT_KILL"
assert proofs["mutant"]["official_exit"] == 1
assert git("rev-parse", "HEAD").decode().strip() == FINAL
assert git("branch", "--show-current").decode().strip() == BRANCH
assert not git("status", "--porcelain")
assert git("ls-remote", "origin", f"refs/heads/{BRANCH}").decode().split()[0] == FINAL
changed = git("diff", "--name-only", BASE, FINAL).decode().splitlines()
docs_only = git("diff", "--name-only", mutant["head"], FINAL).decode().splitlines()
assert set(changed) == {CONTROL, PROPERTY, *DOCS}
assert set(docs_only) == set(DOCS)
control = git("show", f"{FINAL}:{CONTROL}")
property_mutant = git("show", f"{FINAL}:{PROPERTY}")
property_fixed = git("show", f"{fixed['head']}:{PROPERTY}")
assert control == (WT / CONTROL).read_bytes() == (PACKET / "source" / CONTROL).read_bytes()
assert sha(control) == "237c2382d779948438fbaa111cf05762cdfe04b3dc6c94985a82911584f6b096"
assert property_mutant == (WT / PROPERTY).read_bytes() == (PACKET / "mutant/source" / PROPERTY).read_bytes()
assert sha(property_mutant) == "77b72ad41d18e87c583e0927e1996a22da90207c6c96af5df0596645a2d5efd9"
assert sha(property_fixed) == "c660c9301dbc97fb17fd0376f856cf763a4790b3f761dac9f452a531166b39e0"
assert not git("ls-files", "tests/unit/brain/account_property_cost_probe.py")
save("source/" + CONTROL, control)
save("fixed-source/" + PROPERTY, property_fixed)
save("mutant-source/" + PROPERTY, property_mutant)
for rel in DOCS:
    save("source/" + rel, git("show", f"{FINAL}:{rel}"))
save("ACTUAL_CONTROL.full-index.patch", git("diff", "--full-index", "--binary", BASE, FINAL, "--", CONTROL))
save("PREPARED_MANIFEST.json", (PACKET / "MANIFEST.json").read_bytes())
save("PREPARED_SCOPE.txt", (PACKET / "SCOPE.txt").read_bytes())
finish = json.loads((AREA / "SYNC_FINISH.json").read_bytes())
assert finish["terminal"] is True
custody = {
    "format": "p7.account4.paired-control.source-custody.v1",
    "base": BASE,
    "claim": "5b3f38ed1789829d53667a308f69556f0a3bb636",
    "fixed_tested_head": fixed["head"],
    "mutant_tested_head": mutant["head"],
    "final_clean_pushed_head": FINAL,
    "remote_head_verified": FINAL,
    "branch": BRANCH,
    "worktree": str(WT),
    "status_porcelain": [],
    "never_merge": True,
    "control_sha256": sha(control),
    "fixed_property_sha256": sha(property_fixed),
    "mutant_property_sha256": sha(property_mutant),
    "changed_paths_since_base": changed,
    "after_mutant_docs_only": docs_only,
    "all_other_tracked_product_shared_profile_tools_config_held": True,
    "original_property_WT_and_R10_edited": False,
    "profiling_plugin_absent": True,
    "source_worktree_retained_clean_for_evidence": True,
    "diagnostic_source_custody": "RETURN Root P7 ONLY; whole branch/control/mutant NEVER MERGE",
    "original_property_custody": "unchanged exclusive Root P7; no P6 grant",
    "further_write_or_runtime_delegation": False,
    "review_qualification_or_phase_grant": False,
}
save_json("SOURCE_CUSTODY.json", custody)
for mode, proof in proofs.items():
    assert proof["identity"] == "PROVEN_CLEAN_AND_UNCHANGED"
    assert proof["index_held"] and proof["owned_freeze_absent"] and proof["owned_labeled_container_absent"]
    archive_path = Path(proof["archive"])
    assert sha(archive_path.read_bytes()) == proof["archive_sha256"]
    save(f"runtime/{mode}-OFFICIAL.zip", archive_path.read_bytes())
    with zipfile.ZipFile(archive_path) as z:
        assert z.testzip() is None
        assert len(z.namelist()) == len(set(z.namelist())) == len(proof["byte_exact_members"])
        for row in proof["byte_exact_members"]:
            assert sha(z.read(row["path"])) == row["sha256"]
        raw_log = z.read("linux-gate/run-0001/pytest-B.log")
        assert sha(raw_log) == proof["raw_log_sha256"]
        save(f"runtime/{mode}-pytest-B.log", raw_log)
    save(f"runtime/{mode}-receipt.json", Path(proof["receipt"]).read_bytes())
save("ACTUAL_CAUSAL_RESULT.md", b"R9 causal control completed on a separate NEVER-MERGE branch.\n\nFixed control: 2 PASS in 6.33s on c6129b6a2c. Both normal/body-error paths completed real accepted settings, strict bool refusal, journal read, owner close, one native Registry construction and behavior-based restoration.\n\nExact one-line cost mutant: official RED exit1, 2 FAILED in 6.76s on 9b62a84647. Both unchanged control cases reached line90 after the closed-owner check, then observed 3 == 1. The later restoration assertion was not reached in mutant calls. The original RED/pass-floor findings remain in receipts and archives.\n\nOnly the new two-parameter control was selected. The original Hypothesis file was imported as a helper, not selected/rerun. No profiling, production/shared-source/profile/deadline/durability changes or R10 edits. The two selected cases prove narrow real schema reuse mechanics, not whole-property speed. The original54.10 and R9after34.14 timings are not isolated; about3s target remains NOT_MET.\n\nEach original receipt proves clean unchanged source/index; each byte-verified official archive precedes owned freeze cleanup, and each exact labeled container is absent. Preparation-only patch-header and Python3.14 AST-dump guard failures are preserved; no runtime retries.\n\nRETURN diagnostic source to Root P7 ONLY. Whole branch/control module/mutant NEVER MERGE. Original property custody remains exclusive Root P7; no P6 grant, qualification/phase credit or future runtime delegation.\n")

names = ["source/" + CONTROL, "fixed-source/" + PROPERTY, "mutant-source/" + PROPERTY, *["source/" + p for p in DOCS]]
names += ["ACTUAL_CONTROL.full-index.patch", "ACTUAL_ONE_LINE_MUTANT.patch", "PREPARED_MANIFEST.json", "PREPARED_SCOPE.txt", "ACTUAL_CAUSAL_RESULT.md", "SOURCE_CUSTODY.json", "CLAIM_COMMANDS.json", "SYNC_CLAIM.json", "SYNC_FINISH.json", "fixed_source.json", "mutant_source.json", "MUTANT_SINGLE_LINE_PROOF.json", "ACTUAL_PATCH_CONTEXT_PROOF.json", "FIRST_POSTCOMMIT_PATCH_GUARD_FAILURE.json", "FIRST_AST_PROOF_GUARD_FAILURE.json", "FIXED_RUNTIME_PROOF.json", "MUTANT_RUNTIME_PROOF.json", "run_paired_control_diag.py", "verify_terminal.py", "build_delivery.py"]
for prefix in ("FIXED", "MUTANT"):
    names += [prefix + "_STATIC_" + suffix + ".json" for suffix in ("AST", "RUFF", "FORMAT", "MYPY")]
    names += [prefix + "_COMMIT_STEP" + str(i) + ".json" for i in range(3)]
names += ["FINAL_DOCS_STEP" + str(i) + ".json" for i in range(3)]
for mode, cfg in (("fixed", fixed), ("mutant", mutant)):
    names += [f"runtime/{mode}-OFFICIAL.zip", f"runtime/{mode}-pytest-B.log", f"runtime/{mode}-receipt.json"]
    names += [cfg["label"] + "/" + n for n in ("source.json", "result.json", "launcher.py")]
assert len(names) == len(set(names))
payload = [{"path": n, "sha256": sha((AREA / n).read_bytes()), "bytes": (AREA / n).stat().st_size} for n in names]
zip_path = AREA / "ACCOUNT4_PAIRED_REGISTRY_CONTROL_ACTUAL_DELIVERY.zip"
with zipfile.ZipFile(zip_path, "x", compression=zipfile.ZIP_DEFLATED) as z:
    for n in names:
        z.write(AREA / n, n)
with zipfile.ZipFile(zip_path) as z:
    assert z.testzip() is None and z.namelist() == names
    for n in names:
        assert z.read(n) == (AREA / n).read_bytes()
delivery = {
    "format": "p7.account4.paired-registry-control.actual-delivery.v1",
    "state": "TERMINAL_FIXED_GREEN2_AND_INTENDED_MUTANT_RED2_RETURNED_NEVER_MERGE",
    "source_custody": custody,
    "static": "actual-path AST/Ruff/format/normal strict Mypy2 GREEN for each changed source state; exact prepared bytes and whole AST single-return proof",
    "fixed": proofs["fixed"],
    "mutant": proofs["mutant"],
    "narrow_causal_result": "one schema construction fixed versus three actual schema constructions mutant; both mutant calls fail ONLY post-cleanup line90",
    "official_mutant_exit_preserved": 1,
    "official_RED_pass_floor_findings_preserved": True,
    "runtime_retries_original_Hypothesis_rerun_profiling": False,
    "prepared_manifest_status_historical": "frozen proposal UNRUN fields precede this actual evidence; source237/77 unchanged",
    "timing_speed_or_phase_acceptance_claim": False,
    "original_about3s_target": "NOT_MET; original unprofiled54.10 and R9after34.14 retained, traces/load NOT_ISOLATED",
    "sync": {"claim": "one normal sync terminalLOCK_HELD before source writes, no retry/bypass", "finish": finish},
    "further_source_or_runtime_delegation": False,
    "delivery_archive": {"path": str(zip_path), "sha256": sha(zip_path.read_bytes()), "CRC": "PASS", "byte_exact_members": len(names)},
    "payload": payload,
}
save_json("DELIVERY.json", delivery)
print(json.dumps({"path": str(AREA / "DELIVERY.json"), "sha256": sha((AREA / "DELIVERY.json").read_bytes()), "final_head": FINAL, "zip_sha256": sha(zip_path.read_bytes()), "payload_members": len(names)}))
