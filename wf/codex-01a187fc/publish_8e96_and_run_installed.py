from pathlib import Path
import datetime
import hashlib
import importlib.util
import json
import os
import stat
import subprocess
import sys
import zipfile

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/run-si9-8e96-native'
B = R / '.cache/p6-full-closure/claude-si9-operating-inventory-20261109'
C = R / '.cache/p6-full-closure/sbox-role-installed-cohort-20261106'
head = '8e96edfe40701ad4d4504073d46d5d563a830023'
label = 'ROOT-SI9-ADV12-8E96-ARM-A'
def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()
proof = json.loads((B/'ROOT_8E96_FRESH_PACKET_PREPARATION.json').read_text(encoding='utf-8'))
assert proof['head'] == head and proof['packet_sha256'] == '56d85089e84934a597fa5bc34d630d526d2db119d1e5fbe2ea1e15c73b04219f'
review = json.loads((B/'RECON_SI9_8E96_COFACTOR_REVIEW.json').read_text(encoding='utf-8'))
assert review['disposition'] == 'CLOSED0_SOURCE_ONLY' and review['head'] == head and not review['findings']
assert not subprocess.check_output(['git','-c','core.fsmonitor=false','status','--porcelain'],cwd=W)
assert subprocess.check_output(['git','-c','core.fsmonitor=false','rev-parse','HEAD'],cwd=W).decode().strip() == head
new = C/'packet-8e96-route-a-v1'
current = C/'packet-arm-namespace-current-v1'
new_meta = (new/'ARTIFACT_PACKET.json').read_bytes()
old_meta = (current/'ARTIFACT_PACKET.json').read_bytes()
new_record, old_record = json.loads(new_meta), json.loads(old_meta)
assert sha(new_meta) == proof['packet_sha256']
assert old_record['source_head'] == 'd85690a4d2616d9f32f6f43169dc632eb55cfcda'
assert set(new_record['files']) == set(old_record['files']) and len(new_record['files']) == 7
names = sorted(new_record['files'])
new_data: dict[str, bytes] = {}
old_data: dict[str, bytes] = {}
for folder, data in [(new,new_data),(current,old_data)]:
    for name in [*names,'ARTIFACT_PACKET.json']:
        path = folder/name
        meta = path.lstat()
        assert stat.S_ISREG(meta.st_mode) and meta.st_nlink == 1 and not path.is_symlink()
        data[name] = path.read_bytes()
for record,data in [(new_record,new_data),(old_record,old_data)]:
    for name in names:
        assert len(data[name]) == record['files'][name]['size'] and sha(data[name]) == record['files'][name]['sha256']
saved = B/'packet-d856-before-8e96'
assert not saved.exists()
saved.mkdir()
for name,data in old_data.items():
    (saved/name).write_bytes(data)
assert all((saved/name).read_bytes() == data == (current/name).read_bytes() for name,data in old_data.items())
# All old bytes are retained before any replacement; publish the packet record last.
for name in [*names,'ARTIFACT_PACKET.json']:
    data = new_data[name]
    temp = current/(name+'.root-8e96-tmp')
    assert not temp.exists()
    temp.write_bytes(data)
    assert temp.read_bytes() == data
    os.replace(temp,current/name)
assert all((current/name).read_bytes() == data for name,data in new_data.items())
spec = importlib.util.spec_from_file_location('_root_published_8e96_gate',W/'scripts/linux_gate.py')
assert spec and spec.loader
gate = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = gate
spec.loader.exec_module(gate)
with zipfile.ZipFile(Path(proof['archive'])/'source.zip') as archive:
    source = {item.filename:archive.read(item) for item in archive.infolist()
              if not item.is_dir() and gate.snapshot_refusal(item.filename) is None}
artifacts = gate._role_fresh_artifacts(source,R/'.cache')
assert artifacts == {name:new_data[name] for name in names}
assert not (W/'.cache/sync-router/manifest.json').exists()
link = gate.RouterLink.default()
assert link.target.host == 'root@172.31.0.3' and type(link.target.port) is int and link.target.port == 22
args = ['router-pytest','--leg','A','--root-control','sbox-installed-adv12','--label',label]
parsed = gate._parser().parse_args(args)
assert parsed.leg == 'A' and parsed.root_control == 'sbox-installed-adv12'
(B/'ROOT_8E96_CURRENT_PACKET_PUBLISHED.json').write_text(json.dumps({
    'grade':'ORIGINAL_CURRENT_SOURCE_SEVEN_ARTIFACT_PREFLIGHT_GREEN_NATIVE_UNRUN',
    'head':head,'packet_sha256':sha(new_meta),'prior_packet_preserved':str(saved),
    'prior_packet_sha256':sha(old_meta),'all7_official_current_source_distribution_checks':True,
    'producer484_review_reused_current_source_and_all_data_qualified':True,
    'source_cofactor_independent_review':'RECON_SI9_8E96_COFACTOR_REVIEW.json',
    'no_ARM4_download_rebuild_retest':True,'actual_target':'root@172.31.0.3:22',
    'native_or_RouteB_or_phase_acceptance':False},indent=2)+'\n',encoding='utf-8')
h3label = 'DIAG-H3-FUNDING-5567-X86-A'
folder = R/'.claude/worktrees/run-funding-provenance-5567-x86/.cache/linux-gate'/h3label/'run-0001'
for filename,suffix in [('pytest-A.log','.raw.log'),('summary.json','.RESULT.json')]:
    data = (folder/filename).read_bytes()
    target = R/'.cache/integration/receipts'/(h3label+suffix)
    if target.exists():
        assert target.read_bytes() == data
    else:
        target.write_bytes(data)
r = json.loads((R/'.cache/integration/receipts'/(h3label+'.json')).read_text(encoding='utf-8'))
result = json.loads((R/'.cache/integration/receipts'/(h3label+'.RESULT.json')).read_text(encoding='utf-8'))
assert r['identity'] == 'PROVEN_CLEAN_AND_UNCHANGED' and r['exit'] == 0
assert result['steps']['pytest-A']['report']['outcomes'] == {'passed':97}
p = R/'docs/HANDOFF.md'
before = p.read_bytes()
s = before.decode('utf-8')
stamp = datetime.datetime.now(datetime.UTC).strftime('%Y-%m-%d %H:%M UTC')
entry = f'ANSWER {stamp} TO CLAUDE/ROOT/UID/E11/RECON: ACTUAL {h3label}97PASS/CLEAN51.1s/source5567held, WHOLEnew16+wholefunding+wholeoriginalH3 executed. Originald3121329PASS1H3RED retained; measuredH3source defect nowboundedclosed, NOoldfailure relabel/no1329replay/current175/fullphasecredit. Raw/RESULT/receipt canonical; immutable5567 RELEASED for ordinary development integration into current PAPER/source service, no extraPR or unfinishedmerge. NewRule/formalledger included; no factory/H3/limits/math waiver.\n'
entry += f'\nANSWER {stamp} TO CLAUDE: Current8e96 fresh7artifact packet56d85089 prepared by UNCHANGED484056 reviewedproducer/current2506Gitblob+physicalSource before/after qualified; all7 SHA/sizes/ARM4locked bytes and ORIGINAL currentdistribution verifier held, no download/rebuild/retest. Previous09ef/d8568files preserved exact at packet-d856-before-8e96 BEFORE atomicpublication/recordLAST. Official _role_fresh_artifacts current8e96/whole7 NOWGREEN, exact literal .3/int22 preflight, ownfrozen {str(W).replace(chr(92), "/")}. Independentcofactorf044/no blockers and source-qualified2177each delta plusretainedfull60 reused; one finalbatchreview/release stillopen. STARTONLY {label} ORIGINAL governed installedADV12 actualnative, --legA/closedcase, .3 serial/max2total; no otherRootnativejob. Predictedkernel/capped/mount observations measurednext, contradictionstaysRED; no actualsuccess/RouteB/init/phaseclaimyet. Rootpaperfixturecadence correction staysTESTONLY/all61/unchangedprodguards, E11factory+UIDMARKET disjoint.\n'
s = s.replace('## Now (current entries only)\n','## Now (current entries only)\n\n'+entry,1)
lines = s.splitlines()
for i,line in enumerate(lines):
    if line.startswith('| P5 PAPER owned native funding facts |'):
        lines[i] = '| P5 PAPER owned native funding facts | Root01a187fc / PR162 finaltrain dependency | Actual5567 NEW16+wholefunding+wholeH3 97PASS/CLEAN, real previousH3defect boundedclosed; immutablecode released forordinary development integration. Fullaffected/currentdefault/ARM/finalgates/review/merge/deploy/phaseacceptance OPEN. |'
    elif line.startswith('| P6 SI9 authenticated initialization and recovery |'):
        lines[i] = '| P6 SI9 authenticated initialization and recovery | Root native/release / Claude source / PR166 DRAFT | Actual8768retirement complete. Current8e96 cofactor source-reviewed; newpacket56d85089/all7originalfreshchecks GREEN, prior09ef8files preserved. ROOT-SI9-ADV12-8E96-ARM-A actual installed retry RUNNING; predictedwords/RouteB/init/default/finalacceptance not yet proved. |'
s = '\n'.join(lines)+'\n'
assert p.read_bytes() == before
p.write_bytes(s.encode('utf-8'))
for cmd in (['add','--','docs/HANDOFF.md'],['commit','-m','Record transport controls and run source-bound native SI9 cofactor'],['push','origin','main']):
    subprocess.run(['git','-c','core.fsmonitor=false',*cmd],cwd=R,check=True)
raise SystemExit(subprocess.run([sys.executable,'-I','-B','-X','utf8',str(R/'_wf/claude-85437152/run_with_receipt.py'),str(W),label,*args],cwd=R).returncode)
