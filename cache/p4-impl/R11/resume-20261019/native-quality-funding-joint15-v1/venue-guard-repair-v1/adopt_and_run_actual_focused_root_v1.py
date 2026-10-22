"""Adopt only the three published-claim candidates, freeze and run normal Linux focused tests."""
import hashlib
import json
from pathlib import Path
import runpy
import subprocess
import time

root=Path('C:/Users/NSDAA/CRYPTO'); here=Path(__file__).resolve().parent
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
load=lambda p:json.loads(p.read_bytes())
git=lambda *a:subprocess.check_output(['git','--no-optional-locks','-c','core.fsmonitor=false',*a],cwd=root).decode().strip()
head=git('rev-parse','HEAD'); assert head==git('rev-parse','origin/main') and head.startswith('d98efcac') and not git('status','--porcelain')
assert sha(here/'source-static-completed-root-review-v1.json')=='d762ce8f11cd045c532651042a839fd1045c2fc93a6689918fc92a8bc9e732e0'
assert sha(here/'source-static-completed-independent-peer-r11-v1.json')=='b0c4135edd51ca06e13a273b86394aed00898a672f06042f8394fc6995ae0106'
claim=here.parent/'venue-guard-repair-actual3-claim-root-v1.json'; assert sha(claim)=='d3d1e5f425960d825b9f8666909eef41a40ac4ac22a90d8dbace5d0c06e62f17'
packet=load(here/'packet.json'); before={n:sha(root/n) for n in git('ls-files').splitlines()}; assert len(before)==980
assert load(claim)['paths_preimages']==packet['preimage_pins']
assert all(sha(root/n)==d for n,d in packet['preimage_pins'].items())
assert all(sha(here/'candidate'/n)==d for n,d in packet['candidate_pins'].items())
expected=before|packet['candidate_pins']
for n in packet['candidate_pins']: (root/n).write_bytes((here/'candidate'/n).read_bytes())
assert all(sha(root/n)==d for n,d in expected.items())
assert set(git('diff','--name-only').splitlines())==set(packet['candidate_pins'])
status=git('status','--porcelain')
memory=Path('C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory')
shared={str(memory/n):sha(memory/n) for n in ['MEMORY.md','project_ai-trader-desktop.md']}
extras={'.claude/settings.local.json':sha(root/'.claude/settings.local.json')}
inventory=runpy.run_path(str(here.parent.parent/'native-configured-binding-v1/observe_whole_freeze_v1.py'),run_name='metadata_only')['inventory']
label='R11-FUNDING-VENUE-FOCUSED'
selectors=['tests/unit/domain/test_funding_history.py','tests/unit/binance_market/test_coin_m_funding_history.py','tests/architecture/test_venue_static.py','tests/architecture/test_import_contracts.py::test_the_real_tree_keeps_every_contract','tests/architecture/test_tripwires.py::test_no_import_time_side_effect_and_no_mutable_global_in_src','tests/architecture/test_tripwires.py::test_step_1b_scope_law_holds_in_src']
command=['C:/Python314/python.exe','-I','scripts/linux_gate.py','pytest','--label',label,'--leg','B','--','--tb=line','-vv',*selectors]
freeze={'label':label,'head':head,'expected980_pins':expected,'same2_pins':shared,'hash_only_extras':extras,'status':status,'claim_sha256':sha(claim),'candidate_packet_sha256':sha(here/'packet.json'),'original_ledger_sha256':sha(root/'scripts/linux_ledger.json'),'command':command,'count_policy':'Observe real raw counts and IDs; source forecast245 is not successful runtime evidence.','prior_combined_whole_RED_retained':True}
def stable():
    assert all(sha(root/n)==d for n,d in expected.items())
    assert all(sha(Path(n))==d for n,d in shared.items()) and all(sha(root/n)==d for n,d in extras.items())
    assert inventory()==set(expected)|set(extras) and len(inventory())==981
    assert git('rev-parse','HEAD')==git('rev-parse','origin/main')==head and git('status','--porcelain')==status
stable()
freeze_path=here/'actual-focused-before.json'; assert not freeze_path.exists()
freeze_path.write_text(json.dumps(freeze,indent=2)+'\n',encoding='utf-8')
print(json.dumps({'status':'ACTUAL3_ADOPTED_FOCUSED_RUNNING_FROZEN980_SAME2_981','label':label,'freeze_sha256':sha(freeze_path)}),flush=True)
started=time.monotonic()
with (here/'actual-focused-host.stdout.txt').open('xb') as stdout,(here/'actual-focused-host.stderr.txt').open('xb') as stderr:
    done=subprocess.run(command,cwd=root,stdout=stdout,stderr=stderr)
stable()
out=here/'actual-focused-host-result.json'; assert not out.exists()
out.write_text(json.dumps({'exit':done.returncode,'command':command,'seconds':round(time.monotonic()-started,3),'freeze_sha256':sha(freeze_path),'all980_SAME2_981_hashonly_HEAD_origin_status_exact':True,'root_peer_completed_audit_before_edits':True},indent=2)+'\n',encoding='utf-8')
print(json.dumps({'receipt':str(out),'sha256':sha(out),'exit':done.returncode}),flush=True)
print((here/'actual-focused-host.stdout.txt').read_text(encoding='utf-8')[-1800:])
raise SystemExit(done.returncode)
