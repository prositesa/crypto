from pathlib import Path
import hashlib
import json
import subprocess

root = Path("C:/Users/NSDAA/CRYPTO")
repo = root / ".claude/worktrees/wf_9d669769-6a3-9"
base = root / ".cache/p6-full-closure/account-custody-v1"
expected = (("P6-ACCOUNT-ARCH-FIRST-ec1", 9, "a7f9344d164fb750dd061e87c138cb607111c4607a749cd022257059356dc150"), ("P6-ACCOUNT-NEW-FIRST-ec1", 139, "ae62e01ab11c23b437503f3e23064644fdb2378edd1f021739abdb6c75fa91b8"), ("P6-ACCOUNT-AFFECTED-CORE-ec1", 23, "268cf62996b25bccfb86b8c84b3a61f0f6fe783c1f0fd33eb23015812ebaa422"))
for label, count, raw in expected:
    result = json.loads((base / "native-first" / (label + "-result.json")).read_text(encoding="utf-8"))
    assert result["qualified"] and result["log_sha256"] == raw
    assert result["summary"]["steps"]["pytest-B"]["report"]["outcomes"] == {"passed": count}
native = json.loads((base / "native-first/P6-ACCOUNT-HOMES-ROOT-FIRST-ec1/result.json").read_text(encoding="utf-8"))
assert native["qualified"] and native["log_sha256"] == "f0b31432dbedffa557bb382663d3314f6d13c3c2498fb154dd3aaa5717712d9a"
claim = {"owner": "ROOT01a187fc / same integrated reviewer / win-naji", "path": "tests/unit/brain/test_account_context_cleanup.py", "scope": "TEST ONLY real synthetic two-provider Runtime/channel lifecycle: providerA retirement genuinely fails and latches global admission, providerB pending signin must still be cancelable/relay its actual CANCEL. No getuid/proc/production flag mock or clearing _broken to hide refusal. New concern first demonstrate native baseline before any runtime fix. Root production BrainAdmin glue must not precheck retirement to block cleanup; no fakeAPPLIED reply after debt.", "source_runtime": "ae99c29801a90cb406f018d605b818f127cdae08f447760791f3c4a140f96469", "native": "UNRUN"}
(base / "cleanup-test-ownership.json").write_text(json.dumps(claim, indent=2) + "\n", encoding="utf-8", newline="\n")
now = "- **P6 integrated startup CURRENT CLAIM (ROOT01a187fc / win-naji):** Whole6 OPEN before7then8. AccountSOURCE11 ec1365ec8/1956/ZIPc69f6365 FIRST actualarchitectureB9PASSa7f9344d, newB139PASSae62e01a, affectedoldCoreB23PASS268cf629; strictsource/ZIP/imageheld/nootheroutcomes. RootHOME5runs/14controls actualPASSf0b31432 withrealroot/CLIUID/custody/alias/fsync/rename/SIGKILL/durable-restart/cleanup; contextDATAexplicitlysynthetic, notCoreRO/nativeclock/provider/P0/targetproof. Source11 genuineCorejournalfsync->raw6context/LOGIN12/retirement, IMAGEleasedrootcatalog/HOME, SBoxRObinding/privatev2; productionglue stillWIPRootbrain.py/brain_admin.py, no fakeREADY. IR01-13samebatch40889 CLOSED at00e/1950/ZIPbcbc includingIR13B4PASS57c9776e/originalB1FAIL15fc preserved; olderqualifiedproofs retained. NEW samegoalCLOCKcontract401bea active3workers: fixednativeIMAGEpeerobserver2, metadata-noCLI13fieldRootdispatcher4, purestdlibSBoxidentity+codec5; actualRoot/peercurrentdomain mustequal beforeRootmono, noTW2/INVARIANT/MATRIX/publicwire waiver/nativeescape; postcredentialconnectcacheonly<=existingframe avoidsnestedRPC, worker/CLIcapacity unchanged. Nativebefore/afterpidfd/start/descriptorchecks andclientactualownPID/start/anchors/nonce required; connect-timebirthcannotbeclaimedfromSO_PEERCRED3tuple alone, explicitlimit. ExtraRootcleanupconcern TESTONLYclaimed: realretirefailureA latchesglobaladmission, muststillallowactualcancelB; pendingnativecausalproof, runtimeae99readonlyuntilproof. ActualARM82eattemptwasINFRA_BUSYPR52/notests/ownrunremoved; noRootUID1001/1120/P0/RO/targetacceptance. IMAGEHUMANselectioncaller/helperbarrier/approvedbaseline/SI9/STATUS/canary/logout/currentartifact/fullauthoritativegates/mutations/wholeintegratedreview/verifiedmainmerges/release/deploy remainOPEN. PR48draft/unready/noauto-merge; sync81866LOCK_BUSY respected, directpushes succeeded; no productiondeployment/Kimi message."
summary = "- 2026-10-30 (ROOT الحالي): نجح أول فحص لربط الحسابات في139حالة، و23متأثرة، و9معمارية؛ وفحصRootنجح14تحكمًا معحفظحدوده. يستمرCLOCKوالربط الإنتاجي بالتوازي، ونضيف شاهدًا لإلغاءجلسةمزودآخرعندفشلإذنقديم. السادسة كاملة مفتوحة."
rows = {
    "| Phase 6 full closure (": "| Phase 6 full closure (ChatGPT provider and shared harness) | ROOT01a187fc / win-naji; PR48sourceec1365ec8 | Whole6OPEN. Source11 firstB139/affected23/arch9 andRootHOME14 PASS withexplicitDATA/targetlimits. IR01-13reviewclosedat00e, newcleanupconcern testpending. CLOCKsource3workers/Rootproductionglue, actualmount/P0/IMAGEcaller/SI9/STATUS/baseline/currentartifact/fullgate/review/merge/release/deploy remainOPEN. |",
    "| P6 real account context and per-account HOME |": "| P6 real account context and per-account HOME | ROOT01a187fc / three workers / win-naji | Source11ec136/1956/ZIPc69f firstnewB139PASSae62e/affectedCore23PASS268c/architecture9PASSa7f9, sourceZIPimageheld. ActualRootHOME5runs14controlsPASSf0b3 withcleanup andsyntheticContextDATAonly; no CoreRO/namespace/auth/P0 claim. Core3/IMAGE4/SBox4 implemented, currentCLOCK/productionglue/mounts andgenuineSTATUS/canary/logout/fullacceptance OPEN. |",
    "| P6 native peer CLOCK and Frozen boundary |": "| P6 native peer CLOCK and Frozen boundary | ROOT01a187fc / three workers / win-naji | ACTIVE contract401bea; nativeIMAGEobserver2 +Rootmetadata13fielddispatcher4 +purestdlibidentity/helpercodec5, source/staticpreparing/nativeUNRUN. Rootpeer derivedfromactualsocket/current-domain equality beforemono; clientactualPID/start/boot/descriptoranchors+nonce. CachepostconnectONLY<=existingframe/no nestedCLOCK/noCLI/workercountchange. TW2/INVARIANT/MATRIX unchanged; native/rightsdenialHELD; SOPEERCREDalone notfullconnect-timebirthproof. |",
}
newrow = "| P6 cross-provider context cleanup | ROOT01a187fc / same batch reviewer / win-naji | NEWTESTONLY test_account_context_cleanup.py claim; nativebaselineUNRUN. Concrete concern: globalretirefailureA mayblockpendingproviderB SIGNIN_CANCEL through availability/precheck. Sourceae99runtimeREADONLYuntilcausalproof; no clearingdebt/mockauthority/skip. Rootproductionglue mustscheduleactualcleanupbeforetypeddebtrefusal. |"
for checkout, prefix in ((repo, "- **P6 integrated startup CURRENT CLAIM"), (root, "- **Phase 6 CURRENT FULL CLOSURE")):
    path = checkout / "docs/HANDOFF.md"
    original = path.read_bytes()
    lines = original.decode("utf-8").splitlines()
    i = next(i for i, line in enumerate(lines) if line.startswith(prefix))
    lines[i] = now if checkout == repo else now.replace("- **P6 integrated startup CURRENT CLAIM", "- **Phase 6 CURRENT FULL CLOSURE", 1) + " Canonical pointer only; actualcode PR48."
    for key, value in rows.items():
        i = next(i for i, line in enumerate(lines) if line.startswith(key))
        lines[i] = value
    assert not any(line.startswith("| P6 cross-provider context cleanup |") for line in lines)
    i = next(i for i, line in enumerate(lines) if line.startswith("| Phase 6 full closure ("))
    lines.insert(i + 1, newrow)
    i = next(i for i, line in enumerate(lines) if line.startswith("- 2026-10-30 (ROOT الحالي):"))
    lines[i] = summary
    assert path.read_bytes() == original
    path.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    branch = "claude/p6-attestd-runkinds" if checkout == repo else "main"
    for command in (["git", "add", "docs/HANDOFF.md"], ["git", "commit", "-m", "docs(p6): record qualified account mechanics and claim cross-provider cleanup control"], ["git", "push", "origin", branch]):
        subprocess.run(command, cwd=checkout, check=True)
memory = Path("C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory/project_pr-workflow.md")
original = memory.read_bytes()
lines = original.decode("utf-8").splitlines()
i = next(i for i, line in enumerate(lines) if line.startswith("CURRENT2026-10-30 user transfer:"))
lines[i] = "CURRENT2026-10-30 user transfer: " + now.split("):** ", 1)[1]
assert memory.read_bytes() == original
memory.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
