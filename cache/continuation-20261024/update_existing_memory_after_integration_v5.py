from pathlib import Path
import hashlib,json
root=Path(r"C:/Users/NSDAA/CRYPTO");p=Path(r"C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory/project_pr-workflow.md")
out=root/".cache/continuation-20261024/linux-runtime-reconciliation/shared-memory-after-integration-v5"
assert not out.exists();out.mkdir()
raw=p.read_bytes();(out/"project_pr-workflow.before.md").write_bytes(raw)
text=raw.decode("utf-8");start=text.index("## 2026-10-25 current handoff,");end=text.index("name: pr-workflow",start)
current="""## 2026-10-25 current handoff, router deferred and Linux L6 native proof

Use the ONE current HANDOFF summary/Now/board; commit each repair/result/review with those
updates. Canonical CRYPTO owns cache and this SAME memory, no alternate provider state.
Production Linux-only across CCR2116 vps/brain/sbox/workshop; laptop dev/build/Linux-test/sync/browser.

LATEST USER: laptop is on another network; defer everything synchronizing to router until later.
auto_deploy=false, complete prior manifest preserved under continuation-20261024/router-deferral-20261025.
No deploy/router write/re-enable before later user resume. Local Linux and GitHub/cache continue.
Manualsync9543 actually EXIT0 at25dd/up12/down0/conflicts0; router inventory unreachable is
honest separate status, not code/cache failure. Watch25 also up4. Prior watch timeout error
was auto-deploy after sync; transient DNS fetch failures were distinct. No breaklock/watchstop/
hook-as-fullsync/7697cache deletion propagation/bulkrestore.

PR17 documentation actually merged main1fec/headfad0 and propagated six branches. Phase4 CLOSED/
published/merged PR9bcdf, no R9/H4/R14/H3/KR12 gate replay. PublicCHECK REJECTED; no LIVE.

Same PR18draft/branch codex/linux-runtime-reconciliation in
C:/Users/NSDAA/.codex/worktrees/linux-runtime-reconciliation/CRYPTO, source3c80d8f28c0e00558c798eb3e501beeffe40774c;
canonical07790dfba. Read latest HANDOFF/Git for later checkpoints. A3/readme800-808 authorizes
CORE vault/KeyManager untilSI9 plus separateSI3, sharedformat/KAT DATA only; no cross-import/
TMP/LOCKED exception/copied credentials. PR18 not merged; required whole gates/ARM remain.

Native composition is FileVault/FIFO/guard/sharedMasker/originalmasterwipe; public market/risk
Vault-cold. Guard11PASS0ea/raw067709bf retained. CORE1190PASS/4obsoleteplacementFAIL2e89/raw59158804;
repaired4 PASS later; no whole1194 fresh claim/SI3 1429 donation. Original32IOkernels preserved.
CLI8fc133PASS12FAIL/rawdcfafc5c retained. ReviewedV4faf668a0/peer3b212 fixture+console fixes
actually13PASS74b/all1301pins/rawb3bf5000, no133 replay/productionvalidation relaxation.
Metadata167PASSaf5b/raw546ece5e retained; original22contracts/rawscope/exact1CREDgrant unchanged,
new23rddirectASTexact13scope/2prefix. No dynamic/transitive/universal-link enforcement claim.

Integration74b originalFileVaultcontract33PASS/100deselected/raw5322e1de; new63PASS2FAIL/raw5f2feff2.
V5ce4b3361/peer365ad9bd applied3c80: precise unchanged Masker.mask str.replace call exception,
not filename/unknownPath exemption; delete truly decrypts0. Actual2failed+6new native8PASS
3c80/all1301pins/raw9175e36b. Keep63/33/13/167, no rerun. FileVaultDOCONLY ownerA3/L6untilSI9/
72942d62 peerb692 executableASTexact.

Actual47mypy74b RED3/raw81e64474 alltest2. V4type27aae87c/peer8a4e includedV5; actual47on3c80
RED2/rawbeaa6d6b in test_private_half.py221/243 ReturningAny, likely identityassert narrowing
from vars(owner). Handoff_audit authorsV6test1typeddelta with exact consumeridentity/monkeypatch
and all assertions. No Any/cast/ignore/product relaxation. Need peer/apply/freshactualtype.

Ledgerexact2 scripts/linux_ledger.json + tests/unit/scaffold/test_linux_gate.py claim released
after actualsync9543, recorded3c80/07790. KR4candidate9d62ecbb hasledgerf415/testfb138,
ROOTpeer e70030be CLOSED conditionalfinaltypeGREEN. Retiresonly14L6pytest+2consolemypy;
retains2L7pytest/2mypy(count4)/skip113+2/allfingerprints/history/baseline/digest/resources/floor.
Generic_fixture now explicit historical L6/L7 literal, all old assertions/helpers ASTexact,
liveledger validation stilllive. Native11 directly affected scaffoldcases afterapply, no replay.
A/Bcollection74b each62same named nodes/3modules/innerpytest0, raw28db05e6/e5e8db7d; outerwrapperRED1
only zero functionalpasses/floor, explicitlynotfunctionalPASS. A4commandsPASSrawe6c7b5e0;
Bfirst2 fromgenuine13, second2 exactselectedsingleton/extensive133outcome accounting, ASTunchanged.
Apply ledger only after final actualtypeGREEN; candidate unimplemented. Then required L6 whole
gates/ARM; L7 orphanWindowsbackend/tests/markers/ledger removal OPEN, MVread-only inventory ongoing.
init--replace/exportcustody/fullmigration/deployment notclaimed, userrouterdeferral kept.

P5/P6 preserved: PR10 RED6StageA/raw02377b77; diagnostic6PASSda5b is nonreproduction only.
PR14 RED2R12/raw4b1b5beb/observereb93unapplied. PR13 server65LinuxPASS/1360pins plusprior
2327/145/97/70/149/8 retained; IMAGE/SF1/charter/attestation/authorityledger/toolobserver/context/fullP6OPEN.
PR15 qualifiedmodels148union143+5/IDs94/write426+2OP4x10k retained; UserEvent2c46eb815/a574dfb6
frozen/static/peer133expected/native0; STREAM78c4b21f/VenueEvents97534bb0unapplied/fullP5OPEN.
Accounts/subscriptions deferred; no login/paidcalls/fakecaptures/attestations/LIVE.

Writing in current readonly environment needs explicit approved require_escalated. Same files/
logical cache paths only. Merge ready actualscope after independent review/authoritativeGREEN
on expectedhead and actual GitHub verification; emptyCI/mergeable never acceptance.

NEXT: peer/apply preciseV6type1, actualWTtype; conditionally apply reviewedledger2 and verify11,
then unchanged authoritativeL6 gate/ARM on pinnedsource. Preserve original failures and new proofs,
update HANDOFF in same source/result commit and this memory in place. Router stays deferred.

"""
assert p.read_bytes()==raw
p.write_text(text[:start]+current+text[end:],encoding="utf-8",newline="\n")
receipt={"before_sha256":hashlib.sha256(raw).hexdigest(),"after_sha256":hashlib.sha256(p.read_bytes()).hexdigest(),"same_path":str(p),"task":"3c80d8f28","canonical":"07790dfba","router_deferred_by_user":True}
(out/"receipt.json").write_text(json.dumps(receipt,indent=2)+"\n",encoding="utf-8")
print(json.dumps(receipt))