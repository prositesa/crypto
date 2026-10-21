from pathlib import Path
import hashlib,json,subprocess
root=Path('C:/Users/NSDAA/CRYPTO'); here=root/'.cache/p4-impl/R11/resume-20261019/minimum-feasibility-v1'
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
freeze=json.loads((here/'focused-before.json').read_text()); assert sha(here/'focused-before.json')=='47d2d63d7ec4fba917b9886ffd09c415e06bec543fb0a026086884f2f38189c8'
assert all(sha(root/p)==v for p,v in freeze['pins'].items()) and all(sha(Path(p))==v for p,v in freeze['shared_memory_pins'].items())
git=lambda *a:subprocess.check_output(['git','-c','core.fsmonitor=false',*a],cwd=root).decode().strip()
assert git('rev-parse','HEAD')==git('rev-parse','origin/main')==freeze['head']=='54ea5db4ce17b84b04dad1ace275ea90a4469858'
assert git('status','--porcelain')==freeze['status']
peer=here/'r11-minimum-red-peer-01a16039.json'; review=json.loads(peer.read_text()); assert review['status']=='OLD_EPOCH_CLOSED_RED_FIXTURE_ONLY_REPAIR_PERMITTED'
assert review['epoch']['freeze_sha256']==sha(here/'focused-before.json') and review['permitted_fixture_adjustment']['candidate_sha256']=='4c98cddd7b546324a95971f158a5d8b1fbe9e424a7cad16ab108615a87e5f1b3'
old=json.loads((here/'actual-adoption-v1.json').read_text()); name='tests/unit/risk/test_engine_feasibility.py'; target=root/name; candidate=here/'test-candidates-v4'/name
assert sha(target)==old['paths'][name]['after']=='08305dcfc94f62788286e1555b45e1444c9bbbf4be1a7a62f6556771b2e453e1'; assert sha(candidate)==review['permitted_fixture_adjustment']['candidate_sha256']
assert all(sha(root/p)==v['after'] for p,v in old['paths'].items())
out=here/'actual-adoption-v4-testfix.json'; before=here/'actual-testfix-v4-before.py'; assert not out.exists() and not before.exists()
before.write_bytes(target.read_bytes()); target.write_bytes(candidate.read_bytes()); assert sha(target)==sha(candidate)
paths={p:dict(v) for p,v in old['paths'].items()}; paths[name]={'before':sha(before),'after':sha(target),'candidate':str(candidate)}
assert all(sha(root/p)==v for p,v in freeze['pins'].items() if p!=name) and all(sha(Path(p))==v for p,v in freeze['shared_memory_pins'].items())
out.write_text(json.dumps({'schema':'same-r11-minimum-v4-test-only-invariant-repair-adoption','published_claim_head':freeze['head'],'old_adoption_sha256':sha(here/'actual-adoption-v1.json'),'old_red_root_sha256':sha(here/'focused-root-audit-run0001.json'),'old_red_peer_sha256':sha(peer),'authorization':'Root release after peer oldepoch closure; same claimed four paths, exact test-only repair.','paths':paths,'only_test_changed':name,'all_other966_pin_bytes_and_same2_memory_unchanged':True,'runtime_claim':False,'no_unchanged_68_compat_rerun':True},indent=2)+'\n')
print(json.dumps({'receipt':str(out),'sha256':sha(out),'peer_sha256':sha(peer),'test_after':sha(target),'source3_unchanged':True}))