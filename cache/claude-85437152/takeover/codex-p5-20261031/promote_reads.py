from pathlib import Path
import hashlib
import json
import subprocess

ROOT=Path('C:/Users/NSDAA/CRYPTO');WORK=ROOT/'.claude/worktrees/project-status-remaining-dd262f';HERE=Path(__file__).resolve().parent;READS=HERE/'e17-reads-20261031'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def git(*a):return subprocess.check_output(['git',*a],cwd=WORK,encoding='utf-8').strip()
assert git('branch','--show-current')=='claude/p5-e17-compose' and not git('status','--porcelain')
arm=ROOT/'.cache/p5-e17-arm1/P5-E17-AUDIT-ARM-CAPTURE-router-result.json';r=json.loads(arm.read_text(encoding='utf-8'))
assert r['qualified'] and not r['after'] and r['pack_exact_frozen_Git_tree']
assert r['summary']['steps']['pytest-B']['report']['outcomes']=={'passed':116} and r['summary']['router']['removed'] is True
receipt=dict(format='p5.e17-audit-actual-ARM-result.v1',source=r['head'],files=r['file_count'],ZIP=r['archive_sha256'],result_sha256=sha(arm),raw_sha256=r['log_sha256'],source_pack_sha256=r['packet']['sha256'],passed=116,actual_aarch64_Python3148=True,all_source_ZIP_transport_pack_before_after_held=True,remote_run_removed=True,original_first='116actualpasses preservedUNQUALIFIEDbecauseephemeralpackwasnotcaptured; dedicatedpacketproof rerun nowqualified; no retrospectiveupgrade or newskip.',full_x86_gate='RUNNING on445d Gitfrozen source; auditproductbytes unchanged since445d',phase_closed=False)
(HERE/'AUDIT-ARM-RESULT.json').write_text(json.dumps(receipt,indent=2)+'\n',encoding='utf-8')
p=WORK/'docs/HANDOFF.md';before=p.read_bytes();lines=before.decode('utf-8').splitlines()
for i,line in enumerate(lines):
    if line.startswith('- **Phase5 CURRENT FULL CLOSURE'):lines[i]+=' AuditactualARM116PASS on6c143a9d3/2024/ZIPa25075a4/raw99f52e63 viaofficialroot@trader-test runner/testsUID1000, strictno-skip/sourceZIP/actualtransportpackexact/cleanupheld. Originalfirst116passremainsUNQUALIFIEDpacketnotretained; newcapturewrapperonlykeepscompletedofficialpackintaskTEMP/noGatehook. Fullx86Gate445D RUNNING(source445dproductbytesheld); audit-onlyPR76 waitsactualwholeverdictbeforeverifiedmerge. NewReads3filespromotioninSAMEWT/disjointbranch, ownPRafterauditdependencymerge.'
    if line.startswith('| P5 E17 audit ports and service composition |'):lines[i]='| P5 E17 audit ports and service composition | ROOT01a187fc / win-naji; PR76 audit-only | Qualifiedsource445d/2024 first1502x86PASS plusactualARM116PASS6c143/2024/ZIPa250/raw99f52e63/transportpackheld/remotejobremoved; statics5GREEN/directauditreview0finding. Fullx86Gate445D RUNNING, mergeonlyafterverdict/exactdocbridge/expectedhead/tree. E17actualservice/controller/portal/mutations/fullphaseOPEN. |'
assert p.read_bytes()==before;p.write_text('\n'.join(lines)+'\n',encoding='utf-8',newline='\n')
for a in (['git','add','docs/HANDOFF.md'],['git','commit','-m','docs(p5): bind native router audit result to the exact source pack'],['git','push','origin','claude/p5-e17-compose']):subprocess.run(a,cwd=WORK,check=True)
audit_head=git('rev-parse','HEAD');branch='codex/p5-e17-admin-reads'
assert subprocess.run(['git','show-ref','--verify','--quiet','refs/heads/'+branch],cwd=WORK).returncode==1
assert sha(READS/'READY.json')=='9e292e36b04d7b68a7027f35529cde8cc22ea233c1487c8e88f9fecc4a9b463c'
ready=json.loads((READS/'READY.json').read_text(encoding='utf-8'));claim=json.loads((READS/'CLAIM.json').read_text(encoding='utf-8'))
for name,pin in ready['evidence_sha256'].items():assert sha(READS/name)==pin,name
for name,pin in claim['readonly_pins'].items():assert sha(WORK/name)==pin,name
for name,pin in ready['source_pins'].items():assert not (WORK/name).exists() and sha(READS/'files'/name)==pin,name
subprocess.run(['git','switch','-c',branch],cwd=WORK,check=True)
adopt=dict(format='p5.e17-reads-parent-adoption.v1',owner='ROOT01a187fc/win-naji',audit_dependency_head=audit_head,readonly8_exact=True,all_new3_absent_before_CAS=True,source_pins=ready['source_pins'],ready_sha256=sha(READS/'READY.json'),scope='ActualStore readonly explicitprojections/trustedtimeout; no new authority/SQLoutsideStore/riskorotherbookfabrication. Actualproductioncomposition missing, phaseOPEN.',native='UNRUN',own_PR='Create into main afterauditdependencyverifiedmerged; neverqueueunfinished.' )
for name,pin in ready['source_pins'].items():
    target=WORK/name;target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes((READS/'files'/name).read_bytes());assert sha(target)==pin
(READS/'parent-adoption.json').write_text(json.dumps(adopt,indent=2)+'\n',encoding='utf-8')
p=WORK/'docs/HANDOFF.md';before=p.read_bytes();lines=before.decode('utf-8').splitlines()
for i,line in enumerate(lines):
    if line.startswith('- **Phase5 CURRENT FULL CLOSURE'):lines[i]+=' Reads3SOURCEADOPTED fromimmutable9e292e36/readonly8/absenceCAS/statics3held onindependentbranchcodex/p5-e17-admin-reads inSAMEWT; auditPR76ref'+audit_head+' frozenunmodified. FIRST38DATA nativeUNRUN, thenaffectedarchitecture/review; no fullE17/factoryclaim. NativeStoreCoreLIVEonly/optionaltypedrisk+authority/uncomposedverbsUNAVAILABLE/actualtrustedtimeoutrequired.'
    if line.startswith('| P5 E17 Store-backed admin reads |'):lines[i]='| P5 E17 Store-backed admin reads | ROOT01a187fc / win-naji; branchcodex/p5-e17-admin-reads inSAMEWT | ThreeNEWfilesSOURCEADOPTED fromREADY9e292e36/readonly8/absenceCAS/statics3held; first19functions38DATA nativeUNRUN. AuditPR76dependencyhead'+audit_head[:9]+' preserved/fullsGateRUNNING; ownreviewablePRintomainafterdependencyverifiedmerge. Actualservicebinding/risk/nonLIVE/account/subscription producers remainOPEN/UNAVAILABLE. |'
    if line.startswith('- 2026-10-30 (ROOT '):lines[i]+=' P5auditARM116qualified/raw99f52e63/actualpackheld; fullGate445D running. NewReads3adoptedownbranch/first38nativeUNRUN, dependencyPR76notmergedyet.'
assert p.read_bytes()==before;p.write_text('\n'.join(lines)+'\n',encoding='utf-8',newline='\n')
for a in (['git','add',*ready['source_pins'],'docs/HANDOFF.md'],['git','commit','-m','feat(p5): add bounded Store-backed admin read projections'],['git','push','-u','origin',branch]):subprocess.run(a,cwd=WORK,check=True)
print(json.dumps({'audit_PR76_head':audit_head,'reads_branch':branch,'reads_head':git('rev-parse','HEAD'),'new_source_files':3,'first_native':'UNRUN'}),flush=True)
