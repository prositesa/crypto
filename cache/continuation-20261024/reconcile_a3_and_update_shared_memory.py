from pathlib import Path
import hashlib
import json
import subprocess

root=Path('C:/Users/NSDAA/CRYPTO');base=root/'.cache/continuation-20261024';task=Path('C:/Users/NSDAA/.codex/worktrees/linux-runtime-reconciliation/CRYPTO');out=base/'linux-runtime-reconciliation/a3-authority'
def git(t,*a):return subprocess.check_output(['git','-c','core.fsmonitor=false',*a],cwd=t,text=True,encoding='utf-8').strip()
assert not out.exists();out.mkdir(parents=True)
records=[]
for t in (task,root):
    assert not git(t,'status','--porcelain')
    paths=[t/'AGENTS.md',t/'docs/spec/readme-answers.md',t/'docs/HANDOFF.md']
    raws={p:p.read_bytes() for p in paths};texts={p:raw.decode('utf-8') for p,raw in raws.items()}
    p=paths[0];old='Win32 packages on Linux, create a duplicate core vault or copy/read existing credentials.'
    assert old in texts[p]
    texts[p]=texts[p].replace(old,'''Win32 packages on Linux or copy/read existing credentials. Honor the later Q-SI3-1/A3
  decision (readme-answers800-808): the program keeps its own Linux vault/KeyManager until
  SI9 alongside the separate safe-box vault, with a shared known-answer format fixture and
  no cross-import/TMP-SB-L6/LOCKED assertion change. Reuse retained vault work; this authorized
  interim duplication is not a reason to invent another vault design or block L6.''',1)
    p=paths[1];texts[p]+='''

### Q-SI3-1 remains binding during the Linux runtime correction (2026-10-25)

The preceding Windows-remnant reaffirmation does NOT revoke the user's 2026-10-23 A3
choice in Q-SI3-1 (above): L6 builds the program-side Linux vault and retains KeyManager
until SI9, separately from SI3's safe-box vault. The two code copies are explicitly
authorized until SI9 and share a known-answer file-format fixture, with no cross-import,
TMP-SB-L6 shim or LOCKED boundary-test amendment. SI9 migrates the data and deletes the
core vault. The preceding instruction against duplication means unnecessary reimplementation,
not cancellation of this authorized interim. Reuse recovered Linux vault source/evidence.
'''
    p=paths[2];texts[p]=texts[p].replace('no new crypto implementation. handoff_audit prepares secondarydoc/CLI seam proposals only.','honor Q-SI3-1/A3: program-sideLinuxvault+KeyManager untilSI9, separateSBvault with sharedKAT/no crossimports. handoff_audit prepares secondarydoc/CLI proposals only.',1)
    texts[p]=texts[p].replace('No credential access/duplicatevault/placeholder completion; exactsource claims follow recovery.','No credential access or placeholder completion; honor authorizedA3temporarydual-vault/sharedKAT; exactsource claims follow recovery.',1)
    marker=next(x for x in texts[p].splitlines() if x.startswith('## Now ('))+'\n'
    texts[p]=texts[p].replace(marker,marker+'''
- **Linux vault authority correction:** Q-SI3-1/readme800-808 and existingSI3decisions179-199
  explicitly authorize the program's Linux vault/KeyManager untilSI9 plus the separateSB
  vault, sharedformatKAT/no crossimports. ROOT's initial broad duplication ban was corrected
  before any implementation; no new user approval needed. Candidate filevault is currently
  authenticatedREAD-ONLY; atomic-writer mechanics evidence is not a complete production
  writer. KR4 recovers exact unfinished source/reviews/evidence before source claims.
''',1)
    for p in paths:
        (out/(t.name+'-'+p.name+'.before')).write_bytes(raws[p]);assert p.read_bytes()==raws[p]
        p.write_text(texts[p],encoding='utf-8',newline='\n')
    subprocess.run(['git','-c','core.fsmonitor=false','add','--','AGENTS.md','docs/spec/readme-answers.md','docs/HANDOFF.md'],cwd=t,check=True)
    subprocess.run(['git','-c','core.fsmonitor=false','commit','-m','docs: preserve approved interim Linux vault ownership during runtime correction'],cwd=t,check=True)
    head=git(t,'rev-parse','HEAD');branch=git(t,'branch','--show-current');subprocess.run(['git','-c','core.fsmonitor=false','push','origin',branch],cwd=t,check=True);records.append({'branch':branch,'head':head})
memory=Path('C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory/project_pr-workflow.md')
before=memory.read_bytes();marker='## 2026-10-25 current handoff policy, Linux-only runtime defect and frozen continuation'
assert marker not in before.decode('utf-8');(out/'shared-memory.before.md').write_bytes(before)
note='''

## 2026-10-25 current handoff policy, Linux-only runtime defect and frozen continuation

This CURRENT note supersedes older dated checkpoint statuses below; read the single current
HANDOFF Now/work board after sync before coding. User explicitly wants all bots to use the
same receive/claim/commit/sync/evidence/NEXT handoff, with disjoint files and no passed replay.
PR16 actually MERGED main0d8f68d6e628ebb01eb3db890d1b0097cbca88b6: every meaningful repair,
terminal check, review or merge updates current summary/Now/row in SAMEcommit; historical
claims cannot remain current. Rule received all4sourcebranches with allnon-doc entries exact;
all3agents notified. No other active CRYPTO app thread found, no imaginary Claude/Kimi channel.

USER PRIORITY now: fix ALL misleading Windows runtime claims AND actual reachable dependency.
RULES-PRECEDENCE45-49/readme116 already require ALLproductruntime on LinuxCCR2116 (separate
vps/brain/sbox/workshop), Windowsdev/build/LinuxDocker-tests/sync/browseronly; laptopoff must
notstop deployedproduct. Fullproductdeployment is incomplete, not a Windowsarchitecture.
Audit a4761f4a confirms CLI entry.py/windows.py and vault/__main__.py hard WindowsVault/Win32
dependency (not just prose). Docs55b363b7 identify7ARCHclusters and originalmasterWindows;
deploy/locks c6d46092 Linuxactualtarget but not a cure. User explicitly authorizes correcting
operative master-prompt OSclauses too; preserve originals in Git/cache, no unrelated rule edits.
ROOTcreated/claimed codex/linux-runtime-reconciliation at managed reviewworktree
C:/Users/NSDAA/.codex/worktrees/linux-runtime-reconciliation/CRYPTO; originalCRYPTO owns cache/
coordination/THISsame memory. MV owns ONLY docs/spec/master-prompt.md+docs/ARCHITECTURE.md
AFTER successfulclaimsync (currently pending). Handoff_audit secondarydocs/CLI seam proposals
read-only; KR4 recovers existing SI3 vaultwork/evidence, no rebuild or adoption of stale copies.
CRITICAL lateruserdecision Q-SI3-1/readme800-808/decisions179-199: A3 explicitly authorizes
COREprogramLinuxvault+KeyManager untilSI9 AND separateSI3SBvault, sharedformatKAT/no crossimport,
noTMP-SB-L6/noLOCKEDboundaryassertionedit. SI9migrates/deletescorevault. ROOTcorrected its initial
over-broad duplicate-vault ban beforeimplementation. CurrentSBcandidatefilevault READ-ONLY;
atomicwriter mechanics evidence is not a complete production writer. Reuse recoveredsources,
keep remaining reviews/gates explicit, never read/migrate real credentials or installWin32onLinux.

Phase4 remains formallyCLOSED/PUBLISHED/MERGED PR9 mainbcdf167c2; retain source97e nativepair,
all40properties10k, H4/ARM source qualification, finalreviews/literalAPIpassed. No oldquicklist
or Phase4proof replay. Actual publicCHECK stillREJECTED documented, noLIVEauthority.
PR10 originalfullgate18911 TERMINALRED6newStageA/sourceb3dd/all1291unchanged/raw02377b77,
triage2fc2b6fa. Diagnostic-only5c918/all332production and alloldassertions exact: only6focused
nativePASS/all1291unchanged/rawda5b9e7a, NOTREPRODUCED/no failurecontext/no productfix/fullGREEN.
PR14 originalfullgate53913 TERMINALRED2uniqueR12/3legfindings/source1b1/all1283unchanged/raw4b1b5;
triagec6eb4864 has no proved clock/load cause. One-test failureobserver proposal eb93eddb in
phase5-continuation/E0/r12-diagnostic-proposal/v2 is CACHEONLY/unclaimed/notrun; preserve it.
PR13 source7083411d server65actualPASS(53new12affected)/1360unchanged/raw7d379cc0/peer39d5;
SI6Apure149/B5migration8/B6component70/Grok145+97/Codex2327 retained underoldlabels, no sum/replay.
FullIMAGE/SF1/charter/attestation/authorityledger/toolwatcherS09/contextadapter/Phase6 remainOPEN.
PR15 latest08e1bec48: IDs94/write426+2OP4x10k retained; models/ports qualified148union(132new16
affected)=143oldPASS3be+only5correctedfixturePASS4dc/raw6d85, both1292unchanged; no143replay.
Original5RED retained, fix onlyrepository-filepathinputs/message, prod/scanner/scopeunchanged.
UserEvent2 source-ready9c0276d9 frozen c46eb815/a574dfb6, peer58054ea2 CLOSED/staticGREEN,
133staticexpected/native0. ExacttypeSTREAMscope raw3a760cda =4occurrences/3details:
exportliteralListenKeyExpired, class+unionidentifierListenKeyExpired, kindliteral'listenKeyExpired'.
Rootmetadata3grantproposal78c4b21f and VenueEvents portproposal97534bb0/cachepatch01462588
remain UNAPPLIED; no hiddennames/Any/emptyProtocol. E1mutations/finalgate/fullPhase5 OPEN.

Accounts/subscriptions activation user-deferred untilend. No login/switch/paidcall/fakecapture/
releasepin/attestation/LOCKDOWN/LIVE. Router deploy only syncdeploy. Preserve refused7697cache
deletions/1338recoveryblobs, no lockbreak/bulkrestore. Allfrozen unfinished tasks/proofs stay
saved while Linuxruntimecorrection priority is handled, not restarted or called complete.
'''
parts=before.decode('utf-8').split('\n',1);updated=parts[0]+note+'\n'+(parts[1] if len(parts)>1 else '')
assert memory.read_bytes()==before;memory.write_text(updated,encoding='utf-8',newline='\n')
receipt={'updates':records,'existing_shared_memory_path':str(memory),'memory_before_sha256':hashlib.sha256(before).hexdigest(),'memory_after_sha256':hashlib.sha256(memory.read_bytes()).hexdigest(),'new_memory_created':False,'source_release':'WAIT_SUCCESSFUL_SYNC','product_edits':0}
(out/'receipt.json').write_text(json.dumps(receipt,indent=2),encoding='utf-8',newline='\n');print(json.dumps(receipt),flush=True)
