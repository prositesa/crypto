from pathlib import Path
import hashlib
import json
import subprocess

ROOT=Path('C:/Users/NSDAA/CRYPTO')
Q=Path(__file__).resolve().parent
WORK=ROOT/'.claude/worktrees/p5-native-protection-adjustment-lineage'
LEAF=ROOT/'.cache/prot-adj5d6'
HEAD='5d6f58ad9ed25f53d2f791b83a4480e9384acbc8'
LABEL='P5-PROTECTION-ADJUST15-5D6-X86'
HELPER=ROOT/'.cache/p6-full-closure/frozen_native.py'
helper_sha='367ed6085bece8d8a01c89fabc2280d7f437d56a7c3cc57e2dea4b0bf1d05f7b'
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
assert sha(HELPER)==helper_sha
assert subprocess.check_output(['git','rev-parse','HEAD'],cwd=WORK,text=True).strip()==HEAD
assert subprocess.check_output(['git','status','--porcelain'],cwd=WORK)==b''
if not LEAF.exists():
    LEAF.mkdir()
else:
    assert not (LEAF/'caller.py').exists() and not (LEAF/'RUN_STARTED.json').exists()
selectors=json.loads((Q/'SELECTORS.json').read_text(encoding='utf-8'))['selectors']
assert len(selectors)==12
runner=HELPER.read_text(encoding='utf-8')
runner=runner.replace('def preflight(source, selectors):\n','def preflight(source, selectors):\n    assert tuple(selectors) == '+repr(tuple(selectors))+'\n',1)
assert runner.count("outcomes['passed']>0")==1
runner=runner.replace("outcomes['passed']>0","outcomes['passed']==15",1)
(LEAF/'runner.py').write_text(runner,encoding='utf-8',newline='\n')
if not (LEAF/'frozen-source').exists():
    subprocess.run(['C:/Python314/python.exe','-I','-B','-X','utf8',str(LEAF/'runner.py'),'freeze',str(WORK),str(LEAF/'frozen-source')],cwd=ROOT,check=True)
else:
    retained=json.loads((LEAF/'frozen-source/manifest.json').read_text(encoding='utf-8'))
    assert retained['head']==HEAD and sha(LEAF/'frozen-source/frozen.zip')==retained['archive_sha256']
    assert all(sha(LEAF/'frozen-source/source'/n)==pin for n,pin in retained['files'].items())
base=ROOT/'.cache/p6-full-closure/native-execution-prerequisites-20261107/guard-work-supplier-v1/dedup-remedy-v2/native-first32/caller.py'
caller=base.read_text(encoding='utf-8')
replacements={
 "WORK=ROOT/'.claude/worktrees/p5-live-runtime-inputs'":"WORK=ROOT/'.claude/worktrees/p5-native-protection-adjustment-lineage'",
 "RUNNER_SHA='54ee7fa0d3338a915d52fc6e2111ca43025c6438ec3ee265289236bd5cb30b00'":"RUNNER_SHA="+repr(sha(LEAF/'runner.py')),
 "HEAD='6f43d1e13c1c46787077a51ba2045fcacea062ae'":"HEAD="+repr(HEAD),
 "LABEL='P5-GUARD-WORK-32-6F43-B-20261107'":"LABEL="+repr(LABEL),
 "\nSELECTORS=('tests/unit/execution/test_guard_jobs.py', 'tests/hardening/h3/test_write_paths.py::test_guard_kill_cancel_reaches_the_keyless_client_and_never_sbox_without_live_lock', 'tests/hardening/h5/test_protect_kills.py::test_due_jobs_run_by_protective_priority_not_by_due_time')":"\nSELECTORS="+repr(tuple(selectors)),
 "\nEXPECTED_SELECTORS=('tests/unit/execution/test_guard_jobs.py', 'tests/hardening/h3/test_write_paths.py::test_guard_kill_cancel_reaches_the_keyless_client_and_never_sbox_without_live_lock', 'tests/hardening/h5/test_protect_kills.py::test_due_jobs_run_by_protective_priority_not_by_due_time')":"\nEXPECTED_SELECTORS="+repr(tuple(selectors)),
 "'literal_test_cases':32":"'literal_test_cases':15",
 "report['outcomes']['passed']==32":"report['outcomes']['passed']==15",
 "exit_code==0 and raw.get('qualified') is True and not after and not remaining":"exit_code==0 and raw.get('qualified') is True and not after and not remaining and not monitor_errors and bool(observed)",
}
for old,new in replacements.items():
    count=caller.count(old)
    assert count==1 if not old.startswith("'literal_test_cases'") else count==2,(old,count)
    caller=caller.replace(old,new)
(LEAF/'SELECTORS.txt').write_text('\n'.join(selectors)+'\n',encoding='utf-8')
(LEAF/'caller.py').write_text(caller,encoding='utf-8',newline='\n')
manifest=json.loads((LEAF/'frozen-source/manifest.json').read_text(encoding='utf-8'))
proof={'source':HEAD,'leaf':str(LEAF),'label':LABEL,'literal_functions':12,'literal_cases':15,'files':manifest['file_count'],'zip':manifest['archive_sha256'],'caller_sha256':sha(LEAF/'caller.py'),'runner_sha256':sha(LEAF/'runner.py'),'common_original_sha256':helper_sha,'source_ready':True,'native':'UNRUN','qualified_scope':'Original E12/Sim DATA protocol and affected path only; no native Store/replay/default acceptance'}
(Q/'NATIVE_FIRST15_PREPARATION.json').write_text(json.dumps(proof,indent=2)+'\n',encoding='utf-8')
(LEAF/'PREPARATION.json').write_text(json.dumps(proof,indent=2)+'\n',encoding='utf-8')
print(json.dumps(proof,indent=2))
