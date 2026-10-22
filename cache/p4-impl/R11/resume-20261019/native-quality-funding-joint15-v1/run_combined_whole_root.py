"""One normal authoritative combined gate on the clean published actual980 epoch."""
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
git=lambda *a:subprocess.check_output(['git','-c','core.fsmonitor=false',*a],cwd=root).decode().strip()
head,=sys.argv[1:]
assert git('rev-parse','HEAD')==git('rev-parse','origin/main')==head and not git('status','--porcelain')
claim=load(here/'oracle-repair-published-claim.json')
assert sha(root/claim['repair_path'])==claim['repair_candidate_sha256']=='04c8f6beff39fd3c0dd46c63bca5f62b79f8d6362c46612c5e88aef565df0945'
assert all(sha(root/n)==d for n,d in claim['actual15_pins'].items() if n!=claim['repair_path'])
root7=here/'oracle7-completed-root-audit.json'; peer7=here/'oracle7-independent-completed-peer-r11-v1.json'
assert sha(root7)=='51338a150a85e0033c50b43d76114142163ee86c6e5ec470378e5ccecb32e5dd'
assert load(root7)['fresh7_pass'] and load(peer7)['fresh7_pass']
prior=root/'.cache/linux-gate/R11-GUARD-BINDING/run-0002/summary.json'; previous=load(prior)
assert previous['verdict']=='GREEN' and not previous['findings']
ledger=sha(root/'scripts/linux_ledger.json'); assert ledger==previous['ledger_sha256']=='0e2b85488931d7e807baaccea0b5aee5a41385072fa241c0f6e15efbd2ef59aa'
baseline=previous['baseline_sha256']; assert baseline=='41f3dfa99dda77dc2ccaedaa4a867903b062c316bddc6c01f3314d6caf733cdb'
assert sha(root/'scripts/linux_gate.py')==load(here/'actual15-adoption-and-freeze.json')['actual_expected980_pins']['scripts/linux_gate.py']
image=subprocess.check_output(['docker','image','inspect','--format','{{.Id}}',previous['image']['tag']],cwd=root).decode().strip()
assert image==previous['image']['id']=='sha256:b04f04597a1f5fc35beac8ef4b61a2d8080135fdaf3740d476cf50b22d3c70ba'
assert all(sha(root/n)==d for n,d in previous['locks'].items())
pins={n:sha(root/n) for n in git('ls-files').splitlines()}; assert len(pins)==980
inventory=runpy.run_path(str(here.parent/'native-configured-binding-v1/observe_whole_freeze_v1.py'),run_name='metadata_only')['inventory']
extras={'.claude/settings.local.json':sha(root/'.claude/settings.local.json')}
memory=Path('C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory')
shared={str(memory/n):sha(memory/n) for n in ['MEMORY.md','project_ai-trader-desktop.md']}
label='R11-QUALITY-FUNDING-CANONICAL'
freeze={'head':head,'label':label,'pins':pins,'shared_memory_pins':shared,'ignored_extra_file_pins_hash_only_no_config_content':extras,'expected_snapshot_regular_files':981,'image':image,'ledger_sha256':ledger,'baseline_sha256':baseline,'prior_green_summary_sha256':sha(prior),'root7_sha256':sha(root7),'peer7_sha256':sha(peer7),'focused_native_root_sha256':sha(here/'joint-focused-completed-root-audit.json'),'count_policy':'Observe actual raw counts; adding endpoint can expand existing parameterized tests. No fabricated additive exact count. Original known5FAIL+3collect/115skip each leg and6mypy remain original debt only.','scope':'Combined native-quality downward binding repair, canonical grounding/context and factual CM funding history acquisition only. FullR11/69/18P/ENTRY/UTC-dependent-consumers/nonflat/durableorders/protection/realproviderdelivery/learning/economics remain incomplete.'}
def stable():
    assert all(sha(root/n)==d for n,d in pins.items())
    assert all(sha(Path(n))==d for n,d in shared.items()) and all(sha(root/n)==d for n,d in extras.items())
    assert inventory()==set(pins)|set(extras) and len(inventory())==981
    assert git('rev-parse','HEAD')==git('rev-parse','origin/main')==head and not git('status','--porcelain')
stable()
before=here/'combined-whole-before.json'; assert not before.exists(); assert not (root/'.cache/linux-gate'/label/'run-0001').exists()
before.write_text(json.dumps(freeze,indent=2)+'\n',encoding='utf-8')
command=['C:/Python314/python.exe','-I','scripts/linux_gate.py','gate','--label',label]
print(json.dumps({'status':'COMBINED_NORMAL_WHOLE_RUNNING_SOURCE980_SAME2_981_FROZEN','label':label,'head':head,'freeze_sha256':sha(before)}),flush=True)
start=time.monotonic()
with (here/'combined-whole-host.stdout.txt').open('xb') as stdout,(here/'combined-whole-host.stderr.txt').open('xb') as stderr:
    done=subprocess.run(command,cwd=root,stdout=stdout,stderr=stderr)
stable()
out=here/'combined-whole-host-result.json'; assert not out.exists(); out.write_text(json.dumps({'exit':done.returncode,'command':command,'seconds':round(time.monotonic()-start,3),'freeze_sha256':sha(before),'all980_SAME2_inventory981_hashonly_HEAD_origin_cleanstatus_exact':True,'raw_root_and_independent_completed_audits_required_before_edits_or_acceptance':True},indent=2)+'\n',encoding='utf-8')
print(json.dumps({'receipt':str(out),'sha256':sha(out),'exit':done.returncode}),flush=True)
print((here/'combined-whole-host.stdout.txt').read_text(encoding='utf-8')[-5200:])
print((here/'combined-whole-host.stderr.txt').read_text(encoding='utf-8')[-1800:])
raise SystemExit(done.returncode)
