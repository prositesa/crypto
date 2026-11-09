from pathlib import Path
import datetime
import hashlib
import importlib.util
import json
import os
import stat
import subprocess
import sys
R=Path('C:/Users/NSDAA/CRYPTO');W=R/'.claude/worktrees/c85-si9-d856'
B=R/'.cache/p6-full-closure/claude-si9-operating-inventory-20261109'
C=R/'.cache/p6-full-closure/sbox-role-installed-cohort-20261106'
head='d85690a4d2616d9f32f6f43169dc632eb55cfcda'
def sha(d):return hashlib.sha256(d).hexdigest()
review=json.loads((B/'RECON_D856_PACKET_REVIEW.json').read_text(encoding='utf-8'))
assert review['grade'].startswith('CLOSED0_') and not review['blocking_findings']
assert sha((R/'_wf/codex-01a187fc/prepare_adv12_d856_packet.py').read_bytes())==review['caller_sha256']
assert sha((B/'ROOT_D856_FRESH_PACKET_PREPARATION.json').read_bytes())==review['proof_sha256']
new=C/'packet-d856-route-a-v1';current=C/'packet-arm-namespace-current-v1'
old_meta=(current/'ARTIFACT_PACKET.json').read_bytes();old_record=json.loads(old_meta)
new_meta=(new/'ARTIFACT_PACKET.json').read_bytes();new_record=json.loads(new_meta)
assert sha(new_meta)==review['packet_sha256'] and new_record['source_head']==head
assert old_record['source_head']=='56dc0bb0edeed822e3e54732cf77e7acbd966e71'
assert set(old_record['files'])==set(new_record['files']) and len(new_record['files'])==7
names=sorted(new_record['files']);old_data={};new_data={}
for n in [*names,'ARTIFACT_PACKET.json']:
    for folder,store in ((current,old_data),(new,new_data)):
        p=folder/n;m=p.lstat();assert stat.S_ISREG(m.st_mode) and m.st_nlink==1 and not p.is_symlink()
        store[n]=p.read_bytes()
for n in names:
    for record,data in ((old_record,old_data),(new_record,new_data)):
        assert len(data[n])==record['files'][n]['size'] and sha(data[n])==record['files'][n]['sha256']
saved=B/'packet-56dc-before-d856';assert not saved.exists();saved.mkdir()
for n,d in old_data.items():(saved/n).write_bytes(d)
assert all((saved/n).read_bytes()==d==(current/n).read_bytes() for n,d in old_data.items())
for n,d in new_data.items():
    target=current/n;temporary=current/(n+'.root-d856-tmp');assert not temporary.exists()
    temporary.write_bytes(d);assert temporary.read_bytes()==d
    os.replace(temporary,target)
assert all((current/n).read_bytes()==d for n,d in new_data.items())
spec=importlib.util.spec_from_file_location('_root_adv12_published_gate',W/'scripts/linux_gate.py')
assert spec and spec.loader;gate=importlib.util.module_from_spec(spec);sys.modules[spec.name]=gate;spec.loader.exec_module(gate)
pack=R/'.cache/linux-gate/ROOT-SI9-ADV12-D856-ARM-A/run-0001/courier/router-pack.tar.gz'
source,_=gate._role_pack_inputs(pack);artifacts=gate._role_fresh_artifacts(source,R/'.cache')
assert artifacts=={n:new_data[n] for n in names}
(B/'ROOT_D856_CURRENT_PACKET_PUBLISHED.json').write_text(json.dumps({
    'grade':'CURRENT7_SOURCE_BOUND_HOST_PREFLIGHT_GREEN_NATIVE_UNRUN','head':head,
    'source_review':str(B/'RECON_D856_PACKET_REVIEW.json'),'packet_sha256':sha(new_meta),
    'prior_packet_preserved':str(saved),'prior_packet_sha256':sha(old_meta),
    'all7_original_official_current_source_distribution_checks_passed':True,
    'no_ARM4_redownload_rebuild_retest':True,'native_control_or_fullphase_accepted':False},indent=2)+'\n',encoding='utf-8')
for label,work,rawname in (
    ('ROOT-H1H5-BASE6CF-X86-A',R/'.claude/worktrees/p5-native-reconciliation-runtime','pytest-A.log'),
    ('ROOT-PRICE-SRCPROF-C67-ARM',R/'.claude/worktrees/p5-native-contract-price','router-pytest-A.log')):
    receipt=json.loads((R/'.cache/integration/receipts'/(label+'.json')).read_text(encoding='utf-8'))
    assert receipt['exit']!=0 and receipt['identity']=='PROVEN_CLEAN_AND_UNCHANGED'
    raw=(work/'.cache/linux-gate'/label/'run-0001'/rawname).read_bytes()
    (R/'.cache/integration/receipts'/(label+'.raw.log')).write_bytes(raw)
    result={'label':label,'head':receipt['before']['head'],'receipt':receipt['identity'],'raw_sha256':sha(raw)}
    if 'H1H5' in label:
        result.update(grade='RED1_PASS325_CLEAN_BASELINE_PARTIAL',failed='h3/test_tripwire_mutations.py::test_m04_code_plus_its_grant_silences_the_scope_test_but_not_the_pin',cause='same3 lexical new_system_order_snapshots findings',remaining='later H3/H4/H5 UNRUN; no rename authorized before baseline completion')
    else:
        diag=[]
        for line in raw.decode('utf-8').splitlines():
            for tag in ('NATIVE_BOOK_WAIT_DIAG ','NATIVE_SOURCE_COMPLETION_PROFILE '):
                if line.startswith(tag):diag.append({'tag':tag.strip(),'metadata':json.loads(line[len(tag):])})
        result.update(grade='NATIVE_ARM_RED_CALL_AND_TEARDOWN_CLEAN',actual='book remainsBUFFERING; correctorigin connect2s timeout, 0HTTPdepthrequests; originalAnyIOunclosed',diagnostics=diag,limits='16syncwindows/overheadunqualified; totals overlap and do not attribute entire1.288slooplag or TCPcause. No performance/data/deadline waiver.')
    (R/'.cache/integration/receipts'/(label+'.RESULT.json')).write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
p=R/'docs/HANDOFF.md';b=p.read_bytes();s=b.decode('utf-8');stamp=datetime.datetime.now(datetime.UTC).strftime('%Y-%m-%d %H:%M UTC')
entry='ANSWER '+stamp+' TO CLAUDE/ROOT/RECON: SI9freshcurrentd8567artifactpacket preparedbyUNCHANGEDreviewedproducer484056; independentRECON_D856_PACKET_REVIEW CLOSED0, actual2504Gitblobs/archive/physicalSource+all7SHAqualified. Prior56dc packet8files fullypreserved B/packet-56dc-before-d856; publishednew09ef2a159847ecb35c42d354fdf735789d5882919c22680fab8ea4b14458414a. Official _role_fresh_artifacts CURRENTsource/distributions/full7 beforedispatch NOWGREEN; originalRootparse2/courierINFRA3 remainUNRUNreceipts, no nativeadoption/cleanup needed. STARTONLY ROOT-SI9-ADV12-D856-R2-ARM-A --legA/closedcase/.3 serial exactd856frozen. Nativepricec67 terminalREDcall+teardown/CLEAN:106depthBUFFERING, connect2s deadline/0HTTPdepth,p99looplag1287.58ms; profile16syncwindows _clone.553s/get_type_hints.189s overlappingmetadataonly, cannotattributeentireTCPcauseorperformanceacceptance. H1baseline6cf x86actualRED1+325PASS/CLEAN atH3m04 SAME3factoryscopefindings; laterH3/H4/H5UNRUN, runremainingbaselinebeforeanyrename, no GREENreplay. Actualraw/resultscanonicalreceipts/LABEL.raw.log+.RESULT.json. SYSTEM8bcoherentfixeswritten/static7GREEN/currentPGrunning/reviewdeltaactive; all69casesUNRUN. Full5/6/default/finaltrain/deployOPEN.\n'
s=s.replace('## Now (current entries only)\n','## Now (current entries only)\n\n'+entry,1)
s=s.replace('H1-H5actualx86baselineRUNNING6cf BEFOREanyrename; ARMqueued.','H1-H5x86baselineRED1+325PASS; laterH3/H4/H5unrun BEFOREanyrename, ARMqueued.')
s=s.replace('actualARMprofileRUNNING c67, diagnosticONLY.','actualARMprofileREDcall+teardown/CLEAN c67, diagnosticONLY; connect2s/0HTTPdepth/p99lag1287.58ms persists.')
s=s.replace('Root parse2/ARM-A localcourierINFRA3 UNRUN retained; freshcurrentartifactpacket required BEFOREnativecontrol;','Root parse2/courierINFRA3 UNRUN retained; current09efpacket sourcequalified/preservedold8bytes, actualR2ARM-A STARTONLY;')
assert p.read_bytes()==b;p.write_bytes(s.encode('utf-8'))
subprocess.run(['git','add','docs/HANDOFF.md'],cwd=R,check=True);subprocess.run(['git','commit','-m','Publish source-bound SI9 artifacts and resume native control'],cwd=R,check=True);subprocess.run(['git','push','origin','main'],cwd=R,check=True)
label='ROOT-SI9-ADV12-D856-R2-ARM-A'
raise SystemExit(subprocess.run([sys.executable,'-I','-B','-X','utf8',str(R/'_wf/claude-85437152/run_with_receipt.py'),str(W),label,'router-pytest','--leg','A','--root-control','sbox-installed-adv12','--label',label],cwd=R).returncode)
