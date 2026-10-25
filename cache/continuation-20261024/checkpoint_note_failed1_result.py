from pathlib import Path
import hashlib,json,subprocess
root=Path("C:/Users/NSDAA/CRYPTO");linux=Path("C:/Users/NSDAA/.codex/worktrees/linux-runtime-reconciliation/CRYPTO");p5=root/".claude/worktrees/codex-p5-e1-vocabulary"
base=root/".cache/continuation-20261024";b=base/"linux-runtime-reconciliation";out=b/"l6-note-failed1-result-checkpoint";assert not out.exists();out.mkdir()
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def git(t,*a):return subprocess.check_output(["git","-c","core.fsmonitor=false",*a],cwd=t,text=True,encoding="utf-8").strip()
r=json.loads((base/"linux-archives/L6-NOTE-LITERAL-SOURCE/L6-NOTE-FAILED1/result.json").read_text());assert r["exit"]==0 and r["source_unchanged"] and r["log_sha256"]=="1f852b51d447f461d40231fb7387e8c562303895c0020bb9ef620830747a5629"
assert all(not git(t,"status","--porcelain") for t in (linux,root,p5))
prepared=[]
for i,t in enumerate((linux,root,p5)):
 p=t/"docs/HANDOFF.md";raw=p.read_bytes();text=raw.decode();(out/(str(i)+".HANDOFF.before.md")).write_bytes(raw)
 text=text.replace("فحص إصلاحاتها7نجاح وحالة نصية واحدة صُححت بعد المراجعة وتنتظر التحقق.","فحص إصلاحاتها7نجاح ثم الحالة النصية المتبقية نجحت منفردة بعد التصحيح؛ أُغلقت الستة الحتمية في النطاق المركز.")
 a=text.index("## Now (");z=text.index("## Work board (",a);now=text[a:z]
 now=now.replace("actualARM no-skip still required.","actualARM1321f713PASS/0skip is recorded below.")
 now=now.replace("**L7 legacy backend cleanup exact21 paths CLAIMED for cache preparation only:**","**L7 legacy backend cleanup exact21 cache SOURCE PEER CLOSED:**")
 now=now.replace("**L7 strict gate exact3 paths CLAIMED for cache preparation only:**","**L7 strict gate exact3 cache FROZEN/source-peer CLOSED:**")
 now=now.replace("  coordination, independent KR4/MV review. Source AFTER claim sync; apply AFTER repairedL6","  coordination; ready72b6c5a0/KR4peer413ad5b6 CLOSED; Ruff2/format2/coherent-shadowmypy2 PASS.\n  Actualsync43e74fa2 released claim8e7f91e4; no trackedapply/native yet. Apply AFTER repairedL6")
 now=now.replace("  Native NEXT only that failed public-note node; seven passes retained, no test weakening.","""  Actual original failedpublic1 now PASS onb29c9524/all1301pins,
  raw1f852b51d447f461d40231fb7387e8c562303895c0020bb9ef620830747a5629; no errors/skips.
  Seven earlier passes retained: qualified7+1, not a replayed8 or whole-gate acceptance.""")
 now=now.replace("Only failed public-note node remains in this deterministic scope.","All six deterministic original causes now have focused repair proof; whole-gate acceptance remains open.")
 now=now.replace("  KR4 cache author/MV independentpeer, source AFTERclaimsync. Three exactSTREAM schema rows","  KR4 cache author/MV independentpeer, cache-source RELEASED by p5-scope-release.json\n  sync-statef7576e00/claimc07eb9f6 byteexact. Candidate authored/statics in progress; not tracked-applied.\n  Three exactSTREAM schema rows")
 now=now.replace("run only repaired publicSAFE09 node, collect running f713 full-gate disposition,","retain repaired publicSAFE09 PASS and collect running f713 full-gate disposition,")
 text=text[:a]+now+text[z:]
 text=text.replace("SAME PR15 currenthead7a163 (ROOT current checkpoint)","Historical componenthead7a163; current PR15 source checkpoints recorded above")
 text=text.replace("Whole E1 selection remainsRED due separate5test-fixture API mismatches; no runtime grants.","Original E1 selectionRED5test-fixtureAPI mismatches is historical: corrected5PASS4dc within qualified148. Current UserEvent scope/VenueEvents/mutations/fullgate remainOPEN; no runtime grants.")
 lines=text.splitlines()
 states={
 "Linux L6 924 deterministic integration failures":" BOUNDED repairCLOSED qualified7+1: STATIC8source59e7PASS1FAIL/raw39ee retained, reviewed NOTE5009/read4c50/peer0e299 appliedb29; only failedpublicnode now1PASS/raw1f852b51/all1301pins. Six originalcauses havefocusedrepairproof, alloldasserts unchanged. Type51/ARM1321 retainedqualified; no fullgateGREEN. ",
 "Linux L7 strict gate retirement":" FROZEN CACHE sourcepeerCLOSED ready72b6c5a0/KR4peer413ad5b6; Ruff2/format2/coherentshadowmypy2PASS. Exact3 claim8e7f91e4 releasedsync43e74fa2; no trackedapply/native beforeL6acceptance. Floor15800/nonledgeroracles/resources/slots/locks preserved; strictnoexceptions. ",
 "P5 UserEvent STREAM schema scope":" CACHE SOURCE RELEASED exact2 preimages400c6d92/3a7b1c8f, claimc07eb9f6 byteexactsync-statef7576e00/p5-scope-release.json. KR4authoring/statics thenMVpeer/ROOTapply; no trackedapply/nativeyet. Three exactschemaSTREAMrows; old5TRADE/scanner unchanged; rawsecretpayload/read/write staysRED. NoUserEvent133replay/VenueEvents/wholeE1claim. ",
 "Linux-only runtime reconciliation (Windows remnants)":" ACTIVE PR18: recovery70PASS/type51GREEN59e/ARM1321PASSf713. Old924RED13 retained; six deterministiccauses repaired withqualified7+1PASS (59e/b29), raw39ee/1f852b51. PAPER A1PASS NONREPRODUCTIONONLY/causeUNKNOWN. Fullf713gate14717pending; L7cachepeersCLOSED/routerDEFERRED. PR18body updatedactualstate; no merge. "
 }
 for task,state in states.items():
  ix=[j for j,x in enumerate(lines) if x.startswith("| "+task+" |")];assert len(ix)==1,task
  parts=lines[ix[0]].split("|");parts[3]=state;lines[ix[0]]="|".join(parts)
 text="\n".join(lines)+"\n";assert sum(x.startswith("## Now (") for x in lines)==1
 prepared.append((t,p,raw,text))
updates=[]
for t,p,raw,text in prepared:
 assert p.read_bytes()==raw;p.write_text(text,encoding="utf-8",newline="\n")
 for args in [("diff","--check","--","docs/HANDOFF.md"),("add","--","docs/HANDOFF.md"),("commit","-m","docs: record repaired Linux gate cases and preserve pending acceptance")]:subprocess.run(["git","-c","core.fsmonitor=false",*args],cwd=t,check=True)
 branch=git(t,"branch","--show-current");updates.append({"branch":branch,"head":git(t,"rev-parse","HEAD")})
 (out/"receipt.json").write_text(json.dumps({"updates":updates,"native1":r,"PR18":"GitHubbodyupdated/openDraft/mergedFalse","gate14717":"No terminalresult yet; frozenf713 hasold6 forms","audit":"handoff_audit fresh read ofthreecurrent docs"},indent=2)+"\n",encoding="utf-8")
 subprocess.run(["git","-c","core.fsmonitor=false","push","origin",branch],cwd=t,check=True)
mem=Path("C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory/project_pr-workflow.md");old=mem.read_bytes();txt=old.decode();idx=txt.index("name: pr-workflow");tail=txt[idx:];(out/"project_pr-workflow.before.md").write_bytes(old)
prefix="""---

## 2026-10-25 current handoff: recovery and deterministic repairs proved, whole acceptance open

Read latest ONE HANDOFF summary/Now/board aftersync; historical checkpoints are not new work.
Same canonical CRYPTO owns coordination/cache and this existing Claude memory. Each repair,
result/review/merge updates all3 HANDOFF sections in samecommit. No alternate project/memory.
Linux-only product on CCR2116 vps/brain/sbox/workshop; laptop dev/build/Linux-test/sync/browser.
User outside home network: ALL router file sync/deploy DEFERRED, auto_deploy=false/fulloriginal
manifest saved. No routerwrite/deploy/re-enable. Ordinarysync stillpublishes despite unreachable
inventory. Neverbreaklock/stopwatch/propagate7697refusedcachedeletions/bulkrestore.

PR17 actuallymerged main1fec/headfad0 and propagatedsixbranches. Phase4 CLOSED/published/merged
PR9bcdf; no R9/H4/R14/H3/KR12/gatereplay. Same PR18draft, taskworktree
C:/Users/NSDAA/.codex/worktrees/linux-runtime-reconciliation/CRYPTO; latestheads in receipt
linux-runtime-reconciliation/l6-note-failed1-result-checkpoint/receipt.json. Sourceb29c9524d3b033c7f9d89d9656b10f8a2b034eee.
A3/readme800-808: CORE Linuxvault/KeyManager untilSI9 plus separateSI3, sharedformat/KATDATA
only, no crossimport/TMP/shim/LOCKEDexception/oldcredentialread. NativeFileVault/FIFO/processguard/
sharedMasker/originalmasterswipe; publicmarket/risk Vault-cold. Guard11/CORE1190+4opaque repaired/
CLI13/contract33/metadata167/integration63+repair8/ledger11 proofs qualified and retained, no replay.

MandatoryL6 restoreconfirmation and reinitialize/lostarchive are ALREADY IMPLEMENTED/REVIEWED.
CLIready8c3e/ROOTpeera1d7 +ownerready1568/MVpeer06dc +typeV25dde/peerb521.
ExactinteractiveRESTORE/REPLACE precedesmutation; defaultcreateABI/nooverwrite exact. Separate
FileVault.reinitialize validatesdeliveredCURRENT and rawboundeduid/mode/nofollow<=1MiB ciphertext,
hardlinksoldcurrent/prev/all<=11managedbackups into exclusive lost/reinit.<16hex> durably before
authenticatedemptyg1, noolddecrypt/archiveunlink, sameflock5s, honestuncertain/cleanupfailure.
Actual70PASSd7/all1301pins/rawfac04f7f incl6SIGKILL; notphysicalpowerloss/H1proof.
Actual49f713GREEN/rawb1fd and actual51source59eGREEN/all51pins/raw918734ea. No70/type51 replay.
L6requires50kill; H1kill200 and crossUIDexport/custodyL9/H1 later. Unsafeoversize/symlink refusal
correct, boundedcorruptcurrentrestore alreadyproved, no missingrecoveryclaim.

ARM onrecoveryf713 FINISHED1321PASS0FAIL/ERROR/SKIP/all1301pins/raw610a50c0; session68444consumed.
OldARM1278source924/raw809a historicalpre-recovery. Official18moduleprofile/limits unchanged.
Original924wholegate L6-CLOSURE FINISHED RED/all1301pins/raw4a07e64d: A34968P8F/B34969P7F,
115knownWindowsskips each.13NEWlegfindings=6deterministicbothlegs+paperSIMULATIONA, besidesknownL7.
Session39133consumed; preserveallpasses/failures, noGREEN/ledgerwaiver.
Sixdeterministic causes all have boundedrepairproof:
ROOT5ready90fd/peer83a8 applied59e: SBfixtureexpectedpair(originalSB03+newprimitivecontract),
vectorUTF8,5falseOSmarkerson timewindowsGL4+SEC1, CLIPBOARD_NOTE optionalWindowsCLIENT safeguards.
Original STATIC8 on59e7PASS1FAIL/raw39ee; remainingpublicSAFE09-----BEGIN literal fixedNOTEonly
5009/read4c5063a8/independentpeer0e299e7f appliedb29. ONLYfailedoriginalpublicnode now1PASS0skip/
all1301pins/raw1f852b51, session76700consumed. Qualified7+1, not fresh8run or wholegateGREEN.
Functions/testsAST exactexceptNOTEvalue; retain51/ARM1321 withexplicitdata-onlydelta qualification.
PAPER failure-onlydiagnostic1a050bd/readya66d/peere761 applied59e. OriginalSIMULATION/A oncePASS/
all1301pins/raw178825fc is NONREPRODUCTION ONLY; oldCALC_FAILUREcauseUNKNOWN. No clock/risklimits/
successpredicate/productfix/automaticretry, no packet/localsdump/newclockcalls. Inspect original
notes/scalars iffuturefailure. Fullf713 L6-RECOVERY-FINAL gate session14717 stillhasnoterminalresult
atlastread; path linux-archives/L6-RECOVERY-FINAL-SOURCE, ZIP64eaa3f3/all1301pins. Containsold6forms,
neverpresumeGREEN. No stop/restart/duplicate. Need actual disposition then requiredcorrectsource
acceptance; PR18body updatedhonestly, stilldraft/unmerged.

L7SOURCE PEERS CLOSED cacheonly, no trackedapplyuntilL6acceptance: legacy21ready5aae+guardV2eed4/
777a+DOCONLYV3b1e7 ROOTpeer4d4c71fb; oldportableoracles and9commandleakflow preserved,24newcontrols
unexecuted. Strict3ready72b6/KR4peer413ad(gate4479/test16e9/ledgerDELETE), Ruff2/format2/shadowmypy2
PASS; floor15800/nonledgeroracles/resources/slots/limits/profiles remain, strictfail/collect/mypy/
skip/report/exit/infra rejection, explicitnonWindowsskipsetempty. Native/type/strictARM/two mutants
notdone. No reauthor/reviewreplay, no fakeWindowsaliasbackend. KeepWindowsdevtools/OpenSSH/client
encoding/banfixtures andalllocks, noPywin32reinstall.

P5 SAMEPR15 UserEvent2 c46eb815/a574dfb6 nowCOMMITTED971245a15804e0d414addecc3d1bdf4bf161debc/
pushedunchanged. ActualFIRSTnative133PASS0FAIL/ERROR/SKIP/DESELECTED/all1294pins/rawb8bbad93/
verification3a082637. Do not reauthor/review/replay133. SCOPE4occ3uniqueListenKeyExpired stillRED.
Exact2 scope.py400c6d92/test_tripwires3a7b1c8f claimc07eb9f6 RELEASEDbyteexactsync-statef7576e00
via p5-scope-release.json. KR4cacheauthorinprogress at phase5-continuation/E1-user-events-implementation/
scope-and-events-candidate; MVpeer thenROOTapply. Append3STREAMschema rows withold5TRADE/scanner/
regex/apply/unused unchanged; sorted8literalpins/count +canonicalclass/base/stamp/union/importbinding/
exact4ASTroles(__all__,ClassDef,kindLiteral,unionLoad), negativespayload/call/constructor/default/
extra/shadow/copyfile. ActualrawlistenKeyretrieval/store/payload/privateHTTP remainsRED. Classnotenum.
Producer2/native133 untouched; VenueEvents97534bb0separateunapplied. Models148qualified143+5,
IDs94/write426+2OP4x10k retained; fiveoldfixtureRED repaired4dc, notcurrentblock. FullP5OPEN.

PR10originalRED6StageA/raw02377; diagnostic6PASSda5b NONREPRODUCTION. KR4readonly:freshpools,
local20refusals/page notquota/clock_unusable mapsBUDGET_REFUSED; exactclockcauseunknown. No6/
wholegatereplay/limitsrelax. PR14RED2R12/raw4b1b5beb; existingobserverV2eb93/cachecandidate441fe334/
before68c11c35 notapplied/native0; MV doingREADONLYindependentsourcepeer, no designrewrite. Bounded
setprofile must restorefinally/onlyheldnativecodeidentities/scalars/no clocks/packetdump; observed
branch underprofiler cannotproveoriginalcause. PR13server65LinuxPASS/1360pins+2327/145/97/70/149/8
retained; IMAGE/SF1/charter/attestation/authorityledger/toolobserver/context/fullP6OPEN.

Accounts/subscriptionsdeferred: no login/paidcalls/fakecaptures/attestations/LIVE.
ReadyactualscopePRs mergeordinaryonlyafterindependentreview+requiredGREENonexpectedsource then
GitHubactualmergereadback; emptyCI/mergeable insufficient. No routineapprovalask. Everywriteuses
require_escalated inreadonlyenvironment. NEXT collect14717actualdisposition, finishP5scopepeer/
apply/affectedchecks, preserveLinuxrepairproofs and existingmemory. Automationupdatedcurrent.
Beforepause syncand leavepreciseHANDOFF; root/thread01a16a93, machinewin-naji.

"""
assert mem.read_bytes()==old;mem.write_text(prefix+tail,encoding="utf-8",newline="\n");assert mem.read_text().split("name: pr-workflow",1)[1]==tail.split("name: pr-workflow",1)[1]
record={"updates":updates,"native1":r,"memory_before":hashlib.sha256(old).hexdigest(),"memory_after":sha(mem),"oldmemory_preserved":str(out/"project_pr-workflow.before.md")}
(out/"receipt.json").write_text(json.dumps(record,indent=2)+"\n",encoding="utf-8")
print(json.dumps(record),flush=True)