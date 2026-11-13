"""Preserve held fixture1 and only its existing FILE digest, with current source/docs facts."""
from pathlib import Path
import copy
from datetime import UTC, datetime
import hashlib
import json
import os
import stat
import subprocess
import tomllib

R = Path("C:/Users/NSDAA/CRYPTO")
W = R / ".claude/worktrees/p6-current-status-startup"
B = R / ".cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1"
F = B / "safebox-author-v1/actual-remaining243-diagnosis-v1/repair-v1"
E = B / "root-manifest-fixture1-v1"
NAME = "tests/safebox/attestd/test_current_status_native_execution.py"
MF = "src/trader_safebox/data/MANIFEST.toml"
OLD = "22eaa9e0c9354c3d807c24933f47624c59583be733c6429f5fdb0263ad284a88"
NEW = "df3aaae28884f397fd7dd30848e0ddf1792303b35036d7731f7ad6d366a597cd"
PROTECTED = "deploy/router/bootstrap.toml"
sha = lambda raw: hashlib.sha256(raw).hexdigest()
env = dict(os.environ, GIT_OPTIONAL_LOCKS="0")
assert subprocess.check_output(["git", "-c", "core.fsmonitor=false", "rev-parse", "HEAD"], cwd=W, env=env).decode().strip() == "154f8165a63bfb4450a86c22b7f123cd9437efb0"
assert set(subprocess.check_output(["git", "-c", "core.fsmonitor=false", "diff", "--name-only"], cwd=W, env=env).decode().splitlines()) == {NAME}
assert not subprocess.check_output(["git", "-c", "core.fsmonitor=false", "diff", "--cached", "--name-only"], cwd=W, env=env).strip()
claim = B / "safebox-author-v1/actual-remaining243-diagnosis-v1/manifest-companion-claim-v1/CLAIM.json"
assert sha(claim.read_bytes()) == "e43d174b45b3ac7a801b90f07a77fe69bce81e153b9395044699d29aba74e14c"
cp_raw = (F / "CHECKPOINT.json").read_bytes()
assert sha(cp_raw) == "c93699d51e5bcf94ab8f855ff789dc32736f38395819031c014698d82062b4b6"
cp = json.loads(cp_raw)
static_raw = (F / "static-004/RESULT.json").read_bytes()
assert sha(static_raw) == cp["static_sha256"] == "f66e47b6cdb6e7d791228c1dd8b643a2fe6bdd50f22a8328fc0296654d8ca045"
static_result = json.loads(static_raw)
assert static_result["source_before_after_held"] and all(row["exit"] == 0 for row in static_result["checks"].values())
assert sha((F / "PROOF.json").read_bytes()) == cp["proof_sha256"] == "57237ce98108af37c3adb01e89bed741a51bfa11dd91c08337ebf29b5e6cea63"
review_raw = (B / "integrated-review-v1/DELTA_SAFEBOX_FIXTURE_SOURCE_REVIEW.json").read_bytes()
assert sha(review_raw) == "cafe84d4c4fa4293d842147a9d3940f10db5798bfc0b83fc848d344c18a568f4"
assert json.loads(review_raw)["status"] == "SOURCE_ONLY_C0"
native_raw, old_mf = (W / NAME).read_bytes(), (W / MF).read_bytes()
assert sha(native_raw) == NEW == cp["sources"][NAME]["sha256"]
assert sha(old_mf) == "e43c5fe38b26f5c7341c583e20375b97a7ca744e8f3fc1994714db889ac91798"
old_data = tomllib.loads(old_mf.decode("utf-8"))
rows = old_data["file"]
assert len(rows) == 321 and len({row["path"] for row in rows}) == 321
assert all(row["path"] != PROTECTED for row in rows)  # before path/stat/read/hash
row = next(row for row in rows if row["path"] == NAME)
assert row["kind"] == "FILE" and row["sha256"] == OLD
hf_before = (W / "docs/HANDOFF.md").read_bytes()
hf_text = hf_before.decode("utf-8")
assert "ROOTMF COMPANION CLAIM BEFOREEDIT" in hf_text
assert sum(p.startswith("ANSWER ") and "CURRENTSTARTUP" in p for p in hf_text.split("\n\n")) == 1
assert sum(line.startswith("| P6 genuine current-account STARTUP STATUS vertical |") for line in hf_text.splitlines()) == 1
assert sum(line.startswith("- اكتمل تصحيح تجهيزاتCore في ملف الاختبار") for line in hf_text.splitlines()) == 1
assert old_mf.count(OLD.encode("ascii")) == 1 and NEW.encode("ascii") not in old_mf
new_mf = old_mf.replace(OLD.encode("ascii"), NEW.encode("ascii"), 1)
assert new_mf.replace(NEW.encode("ascii"), OLD.encode("ascii"), 1) == old_mf
new_data = tomllib.loads(new_mf.decode("utf-8"))
restored = copy.deepcopy(new_data)
next(row for row in restored["file"] if row["path"] == NAME)["sha256"] = OLD
assert restored == old_data
assert [list(row) for row in rows] == [list(row) for row in new_data["file"]]


def physical() -> dict[str, str]:
    result = {}
    for item in rows:
        name = item["path"]
        assert name != PROTECTED and not Path(name).is_absolute() and ".." not in Path(name).parts
        path = W / name
        assert path.resolve().is_relative_to(W.resolve()) and not path.is_symlink() and stat.S_ISREG(path.lstat().st_mode)
        result[name] = sha(path.read_bytes())
    return result


actual_before = physical()
assert [row["path"] for row in rows if row["sha256"] != actual_before[row["path"]]] == [NAME]
old_lock_proof = json.loads((B / "root-manifest-denied-v2/PROOF.json").read_bytes())
locks = {name: sha((W / name).read_bytes()) for name in old_lock_proof["all7_locks_exact"]}
assert len(locks) == 7 and locks == old_lock_proof["all7_locks_exact"]
rule = "2026-11-13 pipe-reader fixture cleanup: retire only the original untransferred stdin writer before awaiting its reader peer; the reader closes its own descriptor. Preserve the first subject failure through secondary cleanup and always join retained tasks. Fixture-induced EOF never proves native helper completion or clears production debt; prove this with a real-pipe control and keep original timeouts/assertions."
ledger = "### Current STATUS native fixture cleanup blocked the first exception (2026-11-13)\n\nThe original243 diagnostic was interrupted with four observed failure markers and an actual120s stack at read_input631/unconfirmed-cleanup1014. Its native fixture awaited the peer reading stdin before closing its own still-untransferred writer after a pre-grant exit. Root preserved raw/receipt2a4a/INFRA3+attach137/strictsummaryABSENT and used the original pinned cleanup3854; no complete243 outcomes were invented. Source-owner repairc936/df3/proof57237 retains all100 business assertions/payloads and adds one real-pipe primary/secondary/FD-owner control. It retires only the untransferred writer, preserves the first failure and joins the actual reader; no product/50ms/slot/debt/lint waiver. Static1f66 and independent Root sourceC0cafe84 are reused. This same commit updates only the existing MF FILE digest for that test; all321 rows/kinds/PIN/INVARIANT/7locks and byte/deepTOML inverse are checked. Newpipe1 then original unconfirmed-cleanup2 expose the original hidden exception; actual runtime/remaining/full54/native/default/phase acceptance remain open.\n"
docs = {}
for path_name, addition in {"AGENTS.md": rule, "docs/spec/mistakes-ledger.md": ledger}.items():
    raw = (W / path_name).read_bytes()
    assert addition.split("\n", 1)[0] not in raw.decode("utf-8")
    docs[path_name] = (raw, addition)
assert not E.exists()
E.mkdir()
(E / "MANIFEST.before.toml").write_bytes(old_mf)
(E / "NativeTest.source.py").write_bytes(native_raw)
(E / "HANDOFF.before.md").write_bytes(hf_before)
assert (W / MF).read_bytes() == old_mf and (W / NAME).read_bytes() == native_raw
(W / MF).write_bytes(new_mf)
actual_after = physical()
assert actual_before == actual_after and all(row["sha256"] == actual_after[row["path"]] for row in new_data["file"])
assert locks == {name: sha((W / name).read_bytes()) for name in locks}
proof = {"before_sha256": sha(old_mf), "after_sha256": sha(new_mf), "path": MF,
         "only_FILE_hash_change": {NAME: {"before": OLD, "after": NEW}}, "row_count": 321,
         "whole_byte_inverse_exact": True, "deep_TOML_inverse_exact": True, "row_order_and_field_order_exact": True,
         "all_other_fields_kinds_PIN_INVARIANT_bindings_fixed": True, "all321_physical_hashes_before_after_held": True,
         "all321_after_hashes_match": True, "physical_hashes": actual_after, "all7_locks_exact": locks,
         "claim_sha256": sha(claim.read_bytes()), "fixture_checkpoint_sha256": sha(cp_raw), "static1_sha256": sha(static_raw),
         "independent_fixture_review_sha256": sha(review_raw), "scope": "ONE_EXISTING_FILE_HASH_COMPANION_NO_RUNTIME_OR_PHASE_ACCEPTANCE",
         "read_only_lookup_refusals": "Initial abbreviated relative claim/proof paths absent; actual canonical paths discovered before any source edit."}
(E / "PROOF.json").write_bytes((json.dumps(proof, indent=2) + "\n").encode("utf-8"))
for path_name, (raw, addition) in docs.items():
    saved = E / "DOCS_BEFORE" / path_name
    saved.parent.mkdir(parents=True, exist_ok=True)
    saved.write_bytes(raw)
    assert (W / path_name).read_bytes() == raw
    (W / path_name).write_bytes(raw.rstrip(b"\n") + b"\n\n" + addition.encode("utf-8") + b"\n")
pins = json.loads((B / "root-fixture1-failed1-orchestration-v1/pregate/AFTER.json").read_bytes())["files"]
source33 = json.loads((B / "root-homes-pin-repair-v1/fixture1-source-commit-v1/RESULT.json").read_bytes())["source_pins"]
source33["tests/unit/service/test_brain_current_status.py"] = "3a11d113259fb264501e48ca9c3b82ac7145b9dee97bb2c6b0e4203dc47b312b"
source33[NAME], source33[MF] = NEW, sha(new_mf)
assert len(source33) == 33 and all(sha((W / path).read_bytes()) == value for path, value in source33.items())
stamp = datetime.now(UTC).isoformat()
now = (
    "ANSWER " + stamp + " TO ROOT / CODEX-P5 / STARTUP AUTHORS: CURRENTSTARTUP THISCOMMIT preserves SafeBoxfixture1 c93699d5/sourceNativeTestdf3aaae2 "
    "with originalstatic1f66/proof57237 reused and independentRoot SOURCE_C0cafe84d4; allold100 businessassertions/payloads and old76 held, newrealpipe1 "
    "sentinel authored UNRUN. Only fixtureuntransferredstdinwriter retires before peerjoin, readerownsFD/firstprimary preserved, no product/50ms/slot/debt/lintwaiver. "
    "Rootserialized MF companion existingFILE row22eaa→df3 ONLY; beforeeditclaim e43d174b inheritedH154 verified, oldMF e43→new" + sha(new_mf) + ". "
    "All321 physicalfilehashes held/match, byteinverse/deepTOML/rowfieldsorder/kinds/PIN/INVARIANT/7locks exact, proof root-manifest-fixture1-v1/PROOF.json SHA" + sha((E / "PROOF.json").read_bytes()) + ". "
    "Source1+MF+Rule/ledger/HF samecommit, source33 onlyfixture/MF updates; allproduction/policy/sourceother31 unchanged, Coretest3a11 retained. "
    "Actual repairedCore4-only sourceH154 TERMINAL4PASS/CLEAN/all2513held/step9s ROOT98fd10a0/receipte498fab9/rawec8fa2c6, currentPG54GREEN77085; "
    "no old2orhealthy6 replay. OriginalCore4F2P9e25 and oldHEALTHY6RED/243INTERRUPTED_UNQUALIFIED/INFRA3+137/strictsummaryABSENT/receipt2a4a/cleanup3854 preserved. "
    "Hidden original SBox executeexception stillUNKNOWN. Newtotal250literal=SB101+Core87+Root62, no whole250/runtime cure. NEXT exact currentGitfreeze/push, "
    "original04a8/3da defaultPG then original845 DIAGNOSTIC ONLY test_pregrant_fixture_failure_preserves_primary_and_joins_actual_pipe_reader (onecase). "
    "ONLY actualnew1PASS/CLEAN permits original unchanged wholefunction test_actual_core_denial_never_substitutes_for_unconfirmed_native_cleanup "
    "(open-eof,failed-cleanup two native literalcases) to expose hiddenexception. AnyRED archive/record/reportstop, no product/timeout edits. "
    "No remaining237/235/formal54/native/default/cohort/portal/VERSION/release/finaltrain/verifiedmerge/deploy/full6acceptance; Rootrelease required after first3actual. "
    "Same delegated Root p6_gate_orchestrator exclusiveCurrentW Git/HF/index/MF; Core/SBox authorsHOLD, RootPortalW separate. DraftPR193OPEN/DRAFT/"
    "noautoMerge; latestsync/status99892LOCK_HELD/cachemirrorUNCONFIRMED/no break."
)
event = {"expected_head": "154f8165a63bfb4450a86c22b7f123cd9437efb0", "evidence_leaf": "safebox-fixture1-source-commit-v1",
         "stage_files": [NAME, MF, "AGENTS.md", "docs/spec/mistakes-ledger.md"], "source_pins": source33, "now": now,
         "summary_prefix": "- اكتمل تصحيح تجهيزاتCore في ملف الاختبار",
         "summary": "- نجحت الحالات الأربع المصححة علىLinux، وحُفظ إصلاح تنظيف تجهيز الخزنة مع تحديث بصمته وحدها وثبات الصفوف٣٢١ والأقفال. الحالة الجديدة لم تُشغّل بعد؛ يلي نجاحها حالتا التنظيف المحددتان لكشف الخطأ الأصلي. محاولة٢٤٣ غير مكتملة وباقي القبول الكامل للمرحلة٦ مفتوح.",
         "row": "| P6 genuine current-account STARTUP STATUS vertical | RootCodex01a1d35d-6f16 / delegated p6_gate_orchestrator WGit/HF/MF / win-naji; codex/p6-current-status-startup | THISCOMMIT SBoxfixture1c936/df3/static1f66+reviewcafe84 SOURCE_C0 reused, old100assertspayloadheld+new1UNRUN. ExistingMF FILEhash22e→df3 ONLY/newMF" + sha(new_mf) + "; all321physical/inverse/deepTOML/kinds/PIN/INVARIANT/order/7locks fixed, proof" + sha((E / "PROOF.json").read_bytes()) + ". Source1+MF+Rule/ledger/HF samecommit/allproductionunchanged/Core3a11held. ActualH154Core4PASS98fd/CLEAN/PG54GREEN77085, old4F2P9e25+243INTERRUPTED/summaryABSENT preserved. New5literal250. NEXT freshoriginalPG→newpipe1 ONLY; onlyPASS permits unconfirmedcleanup wholefn2cases, anyREDstop/archive/ownerreport. No remaining/formal54/native/default/portal/VERSION/release/finaltrain/merge/deploy/full6acceptance. Draft[#193](https://github.com/prositesa/crypto/pull/193) OPEN/DRAFT/noautoMerge; sync99892LOCK_HELD. |",
         "commit_message": "test: preserve native fixture cleanup and its exact SafeBox file digest",
         "scope": "TEST_FIXTURE1_AND_ONE_FILE_DIGEST_SOURCE_STATIC_ONLY_NO_RUNTIME_ACCEPTANCE"}
path = R / "_wf/codex-01a187fc/startup_safebox_fixture1_source_event_20261113.json"
assert not path.exists()
path.write_bytes((json.dumps(event, indent=2, ensure_ascii=False) + "\n").encode("utf-8"))
print(json.dumps({"manifest_sha256": sha(new_mf), "proof_sha256": sha((E / "PROOF.json").read_bytes()),
                  "event": str(path), "event_sha256": sha(path.read_bytes()), "source33_pins": len(source33)}))
