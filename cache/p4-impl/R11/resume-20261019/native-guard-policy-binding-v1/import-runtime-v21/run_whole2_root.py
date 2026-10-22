"""Prepared once: normal whole gate only after actual216 audits and clean published checkpoint."""
import hashlib
import json
from pathlib import Path
import runpy
import subprocess
import sys
import time

root=Path('C:/Users/NSDAA/CRYPTO')
here=Path(__file__).resolve().parent
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
load=lambda p:json.loads(p.read_bytes())
git=lambda *a:subprocess.check_output(['git','-c','core.fsmonitor=false',*a],cwd=root).decode().strip()
expected_head,peer_audit_path=sys.argv[1:]
assert git('rev-parse','HEAD')==git('rev-parse','origin/main')==expected_head and git('status','--porcelain')==''
focus=load(here/'actual216-root-completed-audit.json')
peer_path=Path(peer_audit_path);peer=load(peer_path)
assert focus['actual216_pass'] and not focus['whole_or_full_R11_acceptance']
assert peer['actual216_pass'] and not peer['whole_or_full_R11_acceptance']
source_focus=load(here/'actual216-before.json')
assert all(sha(root/n)==d for n,d in source_focus['actual_expected969_pins'].items() if n!='docs/HANDOFF.md')
candidate=load(here/'candidate.json')
assert all(sha(root/n)==row['candidate_sha256'] for n,row in candidate['paths'].items())
assert sha(root/'scripts/linux_ledger.json')=='0e2b85488931d7e807baaccea0b5aee5a41385072fa241c0f6e15efbd2ef59aa'
old=load(root/'.cache/linux-gate/R11-GUARD-BINDING/run-0001/summary.json')
assert old['verdict']=='RED' and old['counts']['pytest-A']==old['counts']['pytest-B']=={'collect':3,'failed':6,'passed':24164,'skipped':115}
assert len(old['findings'])==2 and all('test_no_import_time_side_effect_and_no_mutable_global_in_src' in s for s in old['findings'])
paths=[n for n in subprocess.check_output(['git','ls-files','-z'],cwd=root).decode().split('\0') if n]
assert len(paths)==969
memory=Path('C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory')
freeze={'head':expected_head,'label':'R11-GUARD-BINDING','expected_run':'run-0002',
    'pins':{n:sha(root/n) for n in paths},
    'shared_memory_pins':{str(memory/n):sha(memory/n) for n in ('MEMORY.md','project_ai-trader-desktop.md')},
    'ignored_extra_file_pins_hash_only_no_config_content':{'.claude/settings.local.json':sha(root/'.claude/settings.local.json')},
    'image':'sha256:b04f04597a1f5fc35beac8ef4b61a2d8080135fdaf3740d476cf50b22d3c70ba',
    'expected_snapshot_regular_files':970,'expected_passes_per_leg':24169,
    'count_reason':'Original expected24165+new runtime-binding controls4; HYG originalfailure now repaired, original ledger unchanged.',
    'actual216_root_sha256':sha(here/'actual216-root-completed-audit.json'),
    'actual216_peer_path':str(peer_path),'actual216_peer_sha256':sha(peer_path),
    'prior_RED_retained':True,'scope':'Guard component import-purity/runtime metadata repair only; not whole R11/ENTRY/quality/vault/mail/economic completion.'}
meta=runpy.run_path(str(here.parent.parent/'native-configured-binding-v1/observe_whole_freeze_v1.py'),run_name='metadata_only')
assert meta['inventory']()==set(paths)|set(freeze['ignored_extra_file_pins_hash_only_no_config_content'])
before=here/'whole2-before.json'
assert not before.exists() and not (root/'.cache/linux-gate/R11-GUARD-BINDING/run-0002').exists()
before.write_text(json.dumps(freeze,indent=2)+'\n',encoding='utf-8')
command=['C:/Python314/python.exe','-I','scripts/linux_gate.py','gate','--label','R11-GUARD-BINDING']
started=time.monotonic()
with (here/'whole2-host.stdout.txt').open('xb') as stdout,(here/'whole2-host.stderr.txt').open('xb') as stderr:
    done=subprocess.run(command,cwd=root,stdout=stdout,stderr=stderr)
assert all(sha(root/n)==d for n,d in freeze['pins'].items())
assert all(sha(Path(n))==d for n,d in freeze['shared_memory_pins'].items())
assert all(sha(root/n)==d for n,d in freeze['ignored_extra_file_pins_hash_only_no_config_content'].items())
assert meta['inventory']()==set(freeze['pins'])|set(freeze['ignored_extra_file_pins_hash_only_no_config_content'])
assert git('rev-parse','HEAD')==git('rev-parse','origin/main')==expected_head and git('status','--porcelain')==''
out=here/'whole2-host-result.json';assert not out.exists()
out.write_text(json.dumps({'exit':done.returncode,'seconds':round(time.monotonic()-started,3),'command':command,
    'freeze_sha256':sha(before),'all969_same2_snapshot970_hashonly_head_status_exact':True,
    'raw_audits_required_before_acceptance':True},indent=2)+'\n',encoding='utf-8')
print(json.dumps({'receipt':str(out),'sha256':sha(out),'exit':done.returncode}))
print((here/'whole2-host.stdout.txt').read_text(encoding='utf-8')[-5000:])
print((here/'whole2-host.stderr.txt').read_text(encoding='utf-8')[-1500:])
raise SystemExit(done.returncode)
