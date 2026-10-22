"""Justified authoritative rerun after dual-closed actual venue repair, published first."""
import hashlib
import json
from pathlib import Path
import runpy
import subprocess
import sys
import time

root=Path('C:/Users/NSDAA/CRYPTO'); here=Path(__file__).resolve().parent
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
load=lambda p:json.loads(p.read_bytes())
git=lambda *a:subprocess.check_output(['git','--no-optional-locks','-c','core.fsmonitor=false',*a],cwd=root).decode().strip()
head=git('rev-parse','HEAD'); assert head==git('rev-parse','origin/main') and head.startswith('ab15454a') and not git('status','--porcelain')
repair=here/'venue-guard-repair-v1'
assert sha(repair/'actual245-completed-root-audit-v1.json')=='80d8e3444e5d317f7e1fc45f66a74b1c4c40696c2732529a2c2519aeb120e8ef'
assert sha(repair/'actual-focused-independent-completed-peer-r11-v1.json')=='29a3159bb3457b3520dc8906d40bff1fff4fe93e5bef1da60191d695e6d8809f'
assert sha(repair/'fixed3-checkpoint-and-whole2-claim-root-v1.json')=='d18924c088345557a5801c0e47377f1276f46b53ebcd72538947fc02e676c0d9'
assert all(sha(root/n)==d for n,d in load(repair/'packet.json')['candidate_pins'].items())
prior=root/'.cache/linux-gate/R11-GUARD-BINDING/run-0002/summary.json'; previous=load(prior)
assert previous['verdict']=='GREEN' and not previous['findings']
old_red=root/'.cache/linux-gate/R11-QUALITY-FUNDING-CANONICAL/run-0001/summary.json'; assert load(old_red)['verdict']=='RED'
assert sha(here/'combined-whole-completed-root-audit.json')=='eb55880e607e36ce7f9ab6d45869595fc8009e1e62b09cd07e3f937672a34d69'
assert sha(here/'combined-whole-RED-independent-completed-peer-r11-v3.json')=='516aaf9db310ff7254eb82a18de4ab9eaf1a654561ba61982cd47f21b52f7173'
ledger=sha(root/'scripts/linux_ledger.json'); assert ledger==previous['ledger_sha256']=='0e2b85488931d7e807baaccea0b5aee5a41385072fa241c0f6e15efbd2ef59aa'
baseline=previous['baseline_sha256']; assert baseline=='41f3dfa99dda77dc2ccaedaa4a867903b062c316bddc6c01f3314d6caf733cdb'
assert all(sha(root/n)==d for n,d in previous['locks'].items())
image=subprocess.check_output(['docker','image','inspect','--format','{{.Id}}',previous['image']['tag']],cwd=root).decode().strip()
assert image==previous['image']['id']=='sha256:b04f04597a1f5fc35beac8ef4b61a2d8080135fdaf3740d476cf50b22d3c70ba'
pins={n:sha(root/n) for n in git('ls-files').splitlines()}; assert len(pins)==980
inventory=runpy.run_path(str(here.parent/'native-configured-binding-v1/observe_whole_freeze_v1.py'),run_name='metadata_only')['inventory']
extras={'.claude/settings.local.json':sha(root/'.claude/settings.local.json')}
memory=Path('C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory')
shared={str(memory/n):sha(memory/n) for n in ['MEMORY.md','project_ai-trader-desktop.md']}
label='R11-QUALITY-FUNDING-CANONICAL'
freeze={'head':head,'label':label,'run':'run-0002','pins':pins,'shared_memory_pins':shared,'ignored_extra_file_pins_hash_only_no_config_content':extras,'expected_snapshot_regular_files':981,'image':image,'ledger_sha256':ledger,'baseline_sha256':baseline,'prior_green_summary_sha256':sha(prior),'original_combined_RED_summary_sha256':sha(old_red),'focused245_root_sha256':sha(repair/'actual245-completed-root-audit-v1.json'),'focused245_peer_sha256':sha(repair/'actual-focused-independent-completed-peer-r11-v1.json'),'count_policy':'Observe actual raw counts; no successful individual IDs from nonverbose whole. Originalknown5FAIL+3collect/115skip and6mypy exact only. No forecast credited.','scope':'Only bounded native quality downward binding, canonical grounding/context, factual CM funding history and its explicit same-value venue guard/registration. FullR11/69/18P/ENTRY/UTC-dependentconsumers/actualSI3/B8/realproviderdelivery/learning/economics incomplete.'}
def stable():
    assert all(sha(root/n)==d for n,d in pins.items())
    assert all(sha(Path(n))==d for n,d in shared.items()) and all(sha(root/n)==d for n,d in extras.items())
    assert inventory()==set(pins)|set(extras) and len(inventory())==981
    assert git('rev-parse','HEAD')==git('rev-parse','origin/main')==head and not git('status','--porcelain')
stable()
before=here/'combined-whole2-before.json'; assert not before.exists() and not (root/'.cache/linux-gate'/label/'run-0002').exists()
before.write_text(json.dumps(freeze,indent=2)+'\n',encoding='utf-8')
command=['C:/Python314/python.exe','-I','scripts/linux_gate.py','gate','--label',label]
print(json.dumps({'status':'COMBINED_WHOLE2_RUNNING_SOURCE980_SAME2_981_FROZEN','head':head,'freeze_sha256':sha(before),'label':label,'run':'run-0002'}),flush=True)
started=time.monotonic()
with (here/'combined-whole2-host.stdout.txt').open('xb') as stdout,(here/'combined-whole2-host.stderr.txt').open('xb') as stderr:
    done=subprocess.run(command,cwd=root,stdout=stdout,stderr=stderr)
stable()
out=here/'combined-whole2-host-result.json'; assert not out.exists()
out.write_text(json.dumps({'exit':done.returncode,'command':command,'seconds':round(time.monotonic()-started,3),'freeze_sha256':sha(before),'all980_SAME2_inventory981_hashonly_HEAD_origin_cleanstatus_exact':True,'raw_root_and_independent_completed_audits_required_before_edits_or_acceptance':True},indent=2)+'\n',encoding='utf-8')
print(json.dumps({'receipt':str(out),'sha256':sha(out),'exit':done.returncode}),flush=True)
print((here/'combined-whole2-host.stdout.txt').read_text(encoding='utf-8')[-3000:])
print((here/'combined-whole2-host.stderr.txt').read_text(encoding='utf-8')[-1000:])
sys.exit(done.returncode)
