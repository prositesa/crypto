"""Byte-package the completed P7-only pair; no product imports or execution."""

import hashlib
import json
from pathlib import Path
import subprocess
import zipfile


AREA = Path(__file__).parent
CANON = Path("C:/Users/NSDAA/CRYPTO")
sha = lambda raw: hashlib.sha256(raw).hexdigest()


def read(name: str) -> dict:
    return json.loads((AREA / name).read_bytes())


def save(name: str, value: object) -> None:
    (AREA / name).write_text(json.dumps(value, indent=2) + "\n")


pre = read("OWNED_WORKTREE_PRE_CLEANUP_SOURCE_CUSTODY.json")
cleanup = read("OWNED_WORKTREE_CLEANUP_DISPOSITION.json")
finish = read("SYNC_FINISH.json")
fixed = read("fixed_source.json")
mutant = read("mutant_source.json")
fp = read("FIXED_RUNTIME_PROOF.json")
mp = read("MUTANT_RUNTIME_PROOF.json")
counts = read("FIXED_ASSERTION_AND_DURATION_EVIDENCE.json")
assert fp["status"] == "FIXED_CONTROL_GREEN" and fp["outcomes"] == {"passed": 2}
assert mp["status"] == "EXPECTED_MUTANT_KILL" and mp["outcomes"] == {"failed": 1, "passed": 1}
assert mp["official_exit"] == 1
assert cleanup["disposition"] == "REMOVED_OWNED_CLEAN_WORKTREE"
assert cleanup["target_absent"] and cleanup["target_unregistered"]
assert not Path(cleanup["target"]).exists()
assert cleanup["local_branch_retained"] == cleanup["remote_branch_retained"] == pre["final_clean_pushed_head"]
assert finish["terminal"] is True
ref = "refs/heads/" + pre["branch"]
remote = subprocess.check_output(["git", "ls-remote", "origin", ref], cwd=CANON, text=True).split()[0]
assert remote == pre["final_clean_pushed_head"]
for name, row in pre["exported_bytes"].items():
    assert sha((AREA / name).read_bytes()) == row["sha256"]
with zipfile.ZipFile(AREA / "PRE_CLEANUP_SOURCE_AND_RUNTIME.zip") as z:
    assert z.testzip() is None and len(z.namelist()) == len(set(z.namelist())) == 18
    for name in z.namelist():
        assert z.read(name) == (AREA / name).read_bytes()
for mode, proof in (("fixed", fp), ("mutant", mp)):
    assert proof["identity"] == "PROVEN_CLEAN_AND_UNCHANGED"
    assert proof["index_held"] and proof["owned_freeze_absent"] and proof["owned_labeled_container_absent"]
    assert sha(Path(proof["archive"]).read_bytes()) == proof["archive_sha256"]
    with zipfile.ZipFile(Path(proof["archive"])) as z:
        assert z.testzip() is None
        for row in proof["byte_exact_members"]:
            assert sha(z.read(row["path"])) == row["sha256"]
control = "tests/unit/brain/test_account_bootstrap_control.py"
prop = "tests/unit/brain/test_account_properties.py"
assert sha((AREA / "source" / control).read_bytes()) == "9e41e98f414cb227dd3f2967b23fc1b7207e4ab079401ac63508463304ea441f"
assert sha((AREA / "fixed-source" / prop).read_bytes()) == "4a4e8d2045f99d9c3329cccb6544f8ce1f89da9cdcdfa4dab546ca26e983c86a"
assert sha((AREA / "mutant-source" / prop).read_bytes()) == "f0ceac60b0445b5127db81088a00884b73baa83df53a7787823faa974b1b8d90"
assert sha((AREA / "STATIC_RED_NOT_EXECUTED/source" / prop).read_bytes()) == "eb20a53554ddb22c8a749a4640c24f5613e176459f4a29fa06f02913e18e4f26"
assert read("MUTANT_STATIC_RUFF.json")["exit"] == 1
for prefix in ("FIXED", "MUTANT_VARIANT"):
    for check in ("RUFF", "FORMAT", "MYPY"):
        assert read(prefix + "_STATIC_" + check + ".json")["exit"] == 0
custody = {
    "format": "p7.r10.p7-only-paired-source-custody-final.v1",
    "base": pre["base"],
    "claim": pre["claim"],
    "fixed_tested_head": pre["fixed_tested_head"],
    "mutant_tested_head": pre["mutant_tested_head"],
    "final_clean_pushed_head": pre["final_clean_pushed_head"],
    "remote_head_verified_after_cleanup": remote,
    "branch": pre["branch"],
    "never_merge": True,
    "control_sha256": fixed["control_sha256"],
    "fixed_property_sha256": fixed["property_sha256"],
    "executed_mutant_variant_sha256": mutant["property_sha256"],
    "shared_P6_fixture_sha256_held": fixed["shared_fixture_sha256"],
    "changed_paths_since_base": pre["changed_paths_since_base"],
    "after_test_docs_only": True,
    "all_other_tracked_product_shared_profile_tools_source_held": True,
    "diagnostic_source_custody": "RETURN Root P7 ONLY; whole branch/control/all mutants NEVER MERGE",
    "shared_fixture_custody": "unchanged exclusive P6, no new grant or edit",
    "original_P7_WT_and_R10_source_untouched": True,
    "owned_diagnostic_source_worktree": cleanup,
    "all_CACHE_receipts_reports_applyproof_and_branch_refs_retained": True,
    "future_source_runtime_review_phase_grant": False,
}
save("SOURCE_CUSTODY.json", custody)
(AREA / "ACTUAL_CAUSAL_RESULT.md").write_text(
    "R10 finite P7-only causal pair completed, NEVER MERGE.\n\n"
    "Fixed649cf616:2PASS/6.53s (fresh0.48/seeded0.23). The unchanged control's real journal/admin fsync counters increment only after native fsync returns. Its two-case assertions passed: freshN2=22, seededN2=17. Native HUMAN8-record prefix, deterministic original account IDs, distinct private inodes/UID/modes, directory flock release, omitted/explicit None and original recovery/closed owners were checked. These are setup-call counts at those two module boundaries, not a whole-property speed result.\n\n"
    "Initial exact eb20 mutant was STATIC_RED_NOT_EXECUTED: first normal Ruff ARG failure retained, format/Mypy2 passed. Root approved a new local Delete plus None forwarding variant f0ceac60, preserving the public argument and every other assertion/source byte. Normal Ruff/format/strictMypy2 passed with no noqa or rule suppression; shared test_admin.py stayed d721 exact.\n\n"
    "Executed variant85d2c086:officialRED exit1, 1PASS/1FAIL in6.67s (fresh0.61/seeded0.21). Fresh case passed; only seeded recovery failed native journal.replay empty prefix len0vs8 at control line50. Original runtime/owner finally paths remain; the failed clone's later closed-owner/count assertions were not reached. Original RED/findings remain preserved. No retry, fixed rerun, original Hypothesis, B19, profiling or native run.\n\n"
    "Each terminal receipt proves exact clean unchanged source/index. Official archives were byte/CRC-verified before owned freeze cleanup; labeled containers absent. The clean pushed final1b61b448 docs-only head and full source/runtime evidence were archived before ordinary non-force cleanup of only this new NEVER-MERGE WT; local/remote refs and every CACHE/report/old rejected apply-proof retained.\n\n"
    "RETURN diagnostic custody Root P7 ONLY. Shared fixture stays exclusively P6. No phase qualification, timing credit or further runtime/source grant. Prior SOURCE2 property17.17s remains the actual property observation; about3s target still NOT_MET and timing comparison not isolated.\n"
)
names = list(pre["exported_bytes"])
names += ["PRE_CLEANUP_SOURCE_AND_RUNTIME.zip", "OWNED_WORKTREE_PRE_CLEANUP_SOURCE_CUSTODY.json", "OWNED_WORKTREE_CLEANUP_DISPOSITION.json", "SOURCE_CUSTODY.json", "ACTUAL_CAUSAL_RESULT.md", "BASE_SOURCE_PINS.json", "PREPARATION_PIN.json", "CLAIM_COMMANDS.json", "SYNC_CLAIM.json", "SYNC_FINISH.json", "fixed_source.json", "mutant_source.json", "final_source.json", "FIXED_RUNTIME_PROOF.json", "MUTANT_RUNTIME_PROOF.json", "FIXED_ASSERTION_AND_DURATION_EVIDENCE.json", "MUTANT_SINGLE_LINE_PROOF.json", "MUTANT_VARIANT_PROOF.json", "MUTANT_PRE_RUNTIME_BLOCKER.json", "ACTUAL_MUTANT_VARIANT.full-index.patch", "STATIC_RED_NOT_EXECUTED/source/" + prop, "MUTANT_STATIC_RUFF.json", "MUTANT_STATIC_FORMAT.json", "MUTANT_STATIC_MYPY.json", "run_bootstrap_pair_diag.py", "verify_terminal.py", "build_delivery.py"]
for prefix in ("FIXED", "MUTANT_VARIANT"):
    names += [prefix + "_STATIC_" + check + ".json" for check in ("AST", "RUFF", "FORMAT", "MYPY")]
for prefix in ("FIXED", "MUTANT", "FINAL_DOCS"):
    names += [prefix + "_" + ("COMMIT_STEP" if prefix != "FINAL_DOCS" else "STEP") + str(i) + ".json" for i in range(3)]
for cfg in (fixed, mutant):
    names += [cfg["label"] + "/" + name for name in ("source.json", "result.json", "launcher.py")]
assert len(names) == len(set(names))
payload = [{"path": n, "sha256": sha((AREA / n).read_bytes()), "bytes": (AREA / n).stat().st_size} for n in names]
zp = AREA / "ACCOUNT4_BOOTSTRAP_P7_ONLY_CAUSAL_ACTUAL_DELIVERY.zip"
with zipfile.ZipFile(zp, "x", compression=zipfile.ZIP_DEFLATED) as z:
    for name in names:
        z.write(AREA / name, name)
with zipfile.ZipFile(zp) as z:
    assert z.testzip() is None and z.namelist() == names
    for name in names:
        assert z.read(name) == (AREA / name).read_bytes()
delivery = {
    "format": "p7.r10.p7-only-bootstrap-causal-actual-delivery.v1",
    "state": "TERMINAL_FIXED_GREEN2_EXECUTED_VARIANT_EXPECTED_RED1_PASS1_RETURNED_NEVER_MERGE",
    "source_custody": custody,
    "fixed": fp,
    "fixed_real_fsync_assertion_and_duration_evidence": counts,
    "initial_eb20": "STATIC_RED_NOT_EXECUTED, exact source and FIRST Ruff retained; no rule waiver",
    "executed_variant": read("MUTANT_VARIANT_PROOF.json"),
    "mutant": mp,
    "official_mutant_exit_preserved": 1,
    "runtime_total": "exactly2 original frozen x86 diagnostics; one fixed then one amended mutant",
    "fixed_Hypothesis_B19_profiling_native_or_runtime_retry": False,
    "shared_fixture_source_mutation": False,
    "original_property_seconds": 17.17,
    "about3s_target": "NOT_MET; no isolated timing credit",
    "sync": {"claim": read("SYNC_CLAIM.json"), "finish": finish},
    "qualifying_phase_or_future_write_runtime_grant": False,
    "delivery_archive": {"path": str(zp), "sha256": sha(zp.read_bytes()), "CRC": "PASS", "byte_exact_members": len(names)},
    "payload": payload,
}
save("DELIVERY.json", delivery)
print(json.dumps({"path": str(AREA / "DELIVERY.json"), "sha256": sha((AREA / "DELIVERY.json").read_bytes()), "head": pre["final_clean_pushed_head"], "zip_sha256": sha(zp.read_bytes()), "members": len(names)}))
