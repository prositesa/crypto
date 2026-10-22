"""Apply the published exact test oracle and run only seven previously failed IDs."""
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
claimfile=here/'oracle-repair-published-claim.json'; claim=load(claimfile)
assert sha(root/'docs/HANDOFF.md')==claim['postclaim_handoff_sha256']
assert all(sha(Path(n))==d for n,d in claim['shared_memory_pins'].items())
assert all(sha(root/n)==d for n,d in claim['actual15_pins'].items())
candidate=root/claim['repair_candidate']; target=root/claim['repair_path']
assert sha(candidate)==claim['repair_candidate_sha256'] and sha(target)==claim['repair_preimage_sha256']
pins={n:sha(root/n) for n in git('ls-files').splitlines()}; assert len(pins)==980
assert all(pins[n]==d for n,d in claim['actual980_before_checkpoint'].items() if n!='docs/HANDOFF.md')
target.write_bytes(candidate.read_bytes()); pins[claim['repair_path']]=sha(target)
inventory=runpy.run_path(str(here.parent/'native-configured-binding-v1/observe_whole_freeze_v1.py'),run_name='metadata_only')['inventory']
extra={'.claude/settings.local.json':sha(root/'.claude/settings.local.json')}
status=git('status','--porcelain')
assert len(status.splitlines())==1 and claim['repair_path'] in status
freeze={'head':head,'claim_sha256':sha(claimfile),'pins':pins,'shared_memory_pins':claim['shared_memory_pins'],'ignored_extra_file_pins_hash_only_no_config_content':extra,'expected_snapshot_files':981,'status_porcelain':status,'only_test_oracle_changed':claim['repair_path'],'failed7':claim['failed7'],'reuse442_requires_inverseAST_and_disjoint_IDs':True}
def stable():
    assert all(sha(root/n)==d for n,d in pins.items())
    assert all(sha(Path(n))==d for n,d in claim['shared_memory_pins'].items())
    assert all(sha(root/n)==d for n,d in extra.items()) and inventory()==set(pins)|set(extra)
    assert git('rev-parse','HEAD')==git('rev-parse','origin/main')==head and git('status','--porcelain')==status
stable()
before=here/'oracle7-before.json'; assert not before.exists(); before.write_text(json.dumps(freeze,indent=2)+'\n',encoding='utf-8')
command=['C:/Python314/python.exe','-I','scripts/linux_gate.py','pytest','--label','R11-FUNDING-ORACLE7','--leg','B','--','--tb=line','-vv',*claim['failed7']]
start=time.monotonic()
with (here/'oracle7-host.stdout.txt').open('xb') as stdout,(here/'oracle7-host.stderr.txt').open('xb') as stderr:
    done=subprocess.run(command,cwd=root,stdout=stdout,stderr=stderr)
stable()
result=here/'oracle7-host-result.json'; assert not result.exists(); result.write_text(json.dumps({'exit':done.returncode,'command':command,'seconds':round(time.monotonic()-start,3),'freeze_sha256':sha(before),'all980_SAME2_inventory981_hashonly_HEAD_origin_status_exact':True,'requires_root_and_peer_completed_audits_before_edits':True,'component_or_whole_acceptance':False},indent=2)+'\n',encoding='utf-8')
print(json.dumps({'receipt':str(result),'sha256':sha(result),'exit':done.returncode}),flush=True)
print((here/'oracle7-host.stdout.txt').read_text(encoding='utf-8')[-3600:])
print((here/'oracle7-host.stderr.txt').read_text(encoding='utf-8')[-1200:])
raise SystemExit(done.returncode)
