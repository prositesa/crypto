from pathlib import Path
import hashlib
import json
import os
import subprocess

R=Path('C:/Users/NSDAA/CRYPTO');E=R/'.cache/claude-85437152/p5-primary-receiver/root-takeover-20261113'
sha=lambda b:hashlib.sha256(b).hexdigest()
old=R/'_wf/codex-01a187fc/run_s0b_current_source_pregate_2583_20261113.py';b=old.read_bytes();assert sha(b)=='c6bb970b84a89ff20c1f83b4faa401f38ad70eb332c31808ab16ef5c51fa4d6b'
src=b.decode('utf-8');assert src.count('2582, 2583}')==2
new=src.replace('2582, 2583}','2582, 2583, 2584}')
assert new.replace('2582, 2583, 2584}','2582, 2583}')==src
target=R/'_wf/codex-01a187fc/run_primary_current_source_pregate_2584_20261113.py';assert not target.exists();target.write_bytes(new.encode('utf-8'))
outer_old=R/'_wf/codex-01a187fc/run_primary_bounded_2583_20261113.py';ob=outer_old.read_bytes();assert sha(ob)=='f7197183712450099e8d1254f673cbda330125b48f1c9f5d178370b39e7d37af'
osrc=ob.decode('utf-8');newouter=osrc.replace(old.name,target.name).replace(sha(b),sha(target.read_bytes()))
assert newouter.replace(target.name,old.name).replace(sha(target.read_bytes()),sha(b))==osrc
ot=R/'_wf/codex-01a187fc/run_primary_bounded_2584_20261113.py';assert not ot.exists();ot.write_bytes(newouter.encode('utf-8'))
env=dict(os.environ,GIT_OPTIONAL_LOCKS='0');head='0ea636689eaad8a26fc6a57eca8d7cab006243fe'
def git(*args):return subprocess.run(['git','-c','core.fsmonitor=false',*args],cwd=R,env=env,check=True,capture_output=True).stdout
names=git('ls-tree','-r','--name-only',head).decode('utf-8').splitlines();assert len(names)==2584
diff=git('diff','--name-status','2fc0bfe05a221327ea49d705657b144997c86464',head,'--','.',':(exclude)deploy/router/bootstrap.toml').decode('utf-8').splitlines()
assert [s for s in diff if s.startswith('A\t')]==['A\ttests/unit/store/test_paper_protection_history.py']
proof={'status':'FAILED_COUNT_PREFLIGHT_ONLY_CORRECTED_NO_PRODUCT_TEST_OR_CANONICAL_PG_RAN','head':head,'actual_metadata_count':2584,'expected_wrong_count':2583,'cause':'Previously integrated historicalR5 adds tests/unit/store/test_paper_protection_history.py; no unexplained source difference','new_capture_sha256':sha(target.read_bytes()),'original_capture_sha256':sha(b),'exact_capture_delta':'Add2584 to two fixed count allowsets, all protected NAME/OID handling unchanged','new_outer_sha256':sha(ot.read_bytes()),'original_outer_sha256':sha(ob),'exact_outer_inverse':True,'failed_freeze_preserved':'.claude/worktrees/run-primary-0ea-current-pg','failed_evidence_directory':'.cache/p6-full-closure/native-execution-prerequisites-20261107/native-paper-entry-preflight-v1/nonempty-recovery-v1/s0b-replay-index-v1/current-default-pregate-0ea636','next':'Current default PG actual2584 with immutable unchanged0ea; no test repetition'}
(E/'CURRENT_2584_CAPTURE_REVIEW.json').write_text(json.dumps(proof,indent=2)+'\n',encoding='utf-8')
print(json.dumps(proof))
