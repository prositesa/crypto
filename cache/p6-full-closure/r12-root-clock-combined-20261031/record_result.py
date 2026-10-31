from pathlib import Path
import hashlib
import json
import subprocess

ROOT=Path('C:/Users/NSDAA/CRYPTO')
WORK=ROOT/'.claude/worktrees/wf_9d669769-6a3-9'
HERE=Path(__file__).resolve().parent
run=ROOT/'.cache/p6-clock-r12-p/bound/P6-CLOCK-ROOT-R12-COMBINED-positive'
result=run/'result.json'
data=json.loads(result.read_text(encoding='utf-8'))
assert hashlib.sha256(result.read_bytes()).hexdigest()=='4d068b193ba0f5946b7cbed315d46e4332a85f8eb433e4392c47b3c1929d16fb'
assert data['qualified'] and not data['phase_ready'] and data['exit']==0
assert all(data[k] is True for k in ('resources_held','driver_held','authored_proof_held','instrumentation_before_after_held','source_zip_manifest_before_after_held'))
assert data['owned_container']['cleanup_completed'] and data['owned_container']['removed'] and data['owned_container']['foreign_touches']==0
receipt=dict(format='p6.combined-clock-actual-result.v1',claim_sha256=hashlib.sha256((HERE/'CLAIM.json').read_bytes()).hexdigest(),preflight_sha256=hashlib.sha256((HERE/'READY.json').read_bytes()).hexdigest(),result_path=str(result),result_sha256=hashlib.sha256(result.read_bytes()).hexdigest(),raw_sha256=data['log_sha256'],source=data['binding'],state=data['state'],source_ZIP_image_instrumentation_brackets_held=True,default_caps_own_CID_cleanup=True,bounded_only=True,full_factory_or_ARM_or_P0_or_phase_acceptance=False)
path=HERE/'NATIVE-RESULT.json'
assert not path.exists()
path.write_text(json.dumps(receipt,indent=2)+'\n',encoding='utf-8')
p=WORK/'docs/HANDOFF.md';before=p.read_bytes();lines=before.decode('utf-8').splitlines()
current=next(x for x in lines if x.startswith('- **P6 integrated startup CURRENT CLAIM'))
new=current.replace('NEW boundedCLOCK combined-source claimcf8905e24d824f12c06662060c4e03975c8259ebbd37b76838c3f81063a904a6 BEFOREwork: reuseexistingstrictV5 positive-only engine/judges/resources afterexactfunction-AST/Gate12/constants/provenanceproof; currentRoot3+client86ad requireactualinteractioncheck. No oldnativeverdict inherited.','CombinedCLOCK claimcf8905e24: actualstrictV5 positivePASS on387396026/2173/ZIPde1cad7d, result4d068b193ba0f594/raw1d9d93b5. Exactrunner18/driver29functionAST, Gate12API/constants/nativecontrols/typedjudges/resources held; currentRoot3+client86ad actuallyexercised, Root0/peer1120/nativeACK/raw0/observerEOF/ECHILD/peerAlive/6files7dirsheldFD-postunlink/cleanupcomplete, ownCIDremoved/foreign0. AllsourceZIP/image/instrumentationbeforeafterheld. BoundedengineDATAadapterONLY, noinstalledfactory/ARM/P0/provider/signature/phaseclaim; oldnegative4823 remainsoriginaldeadworker/adoptionfalse, noreplaywithoutcause.')
assert new!=current
updates={
    '- **P6 integrated startup CURRENT CLAIM':new,
    '| P6 CLOCK ephemeral observer lifetime |':'| P6 CLOCK ephemeral observer lifetime | ROOT01a187fc / win-naji; PR48 DRAFT | BOUNDEDcombinedCLOCKpositiveactualPASS on387396026/2173/ZIPde1cad7d, result4d068b193ba0f594/raw1d9d93b5; RootSTATUS3+client86ad, allstrictV5/sourceZIP/image/custody/FD/process/ownCIDcleanupheld. Fullinstalledfactory/roles/ARM/P0/liveRootgap/phase remainsOPEN; old4823provesdeadworker/adoptionfalseonly. NEXT SBoxSTATUSsourceCAS/newactualLinuxcontrols andsameintegratedreview. Evidence .cache/p6-full-closure/r12-root-clock-combined-20261031/NATIVE-RESULT.json. |',
    '- 2026-10-30 (ROOT ':'- 2026-10-30 (ROOT current2026-10-31): Phase6 OPEN. ActualPR48runtimeintegration305cf9be0 complete/pushed; combinedRootSTATUS3+client86ad CLOCKpositive nowactualboundedPASS on3873/2173/ZIPde1cad7d/result4d068b19. SourceZIP/image/strictV5/resources/custody/ownedcleanupheld. OriginalRoot62/imageONE/R121678+repairedONE preserved; no wholephaseinheritance. SBoxauthorcompleted8sourcefiles/statics8, immutablepackagingpending/cacheonly; measuredidentity/factory/Runner/portal/accounts/P0/ARM/wholegates/release/deploy/SI9remain. No7/8 expansion.',
}
for prefix,value in updates.items():
    at=[i for i,line in enumerate(lines) if line.startswith(prefix)]
    assert len(at)==1,prefix
    lines[at[0]]=value
assert p.read_bytes()==before
p.write_text('\n'.join(lines)+'\n',encoding='utf-8',newline='\n')
for argv in (['git','add','docs/HANDOFF.md'],['git','commit','-m','docs(p6): record combined Root CLOCK native pass'],['git','push','origin','claude/p6-attestd-runkinds']):
    subprocess.run(argv,cwd=WORK,check=True)
print('Recorded actual bounded CLOCK; full phase stays OPEN.',flush=True)
