from pathlib import Path
from datetime import datetime, timezone
import hashlib
import json
import os
import subprocess

R=Path('C:/Users/NSDAA/CRYPTO');T=R/'.cache/claude-85437152/p5-primary-receiver/root-takeover-20261113/s0b-replay-index-v1'
def sha(b):return hashlib.sha256(b).hexdigest()
old=(R/'_wf/codex-01a187fc/run_market_bounded_native5_2582_20261113.py').read_bytes()
new=(R/'_wf/codex-01a187fc/run_primary_bounded_2583_20261113.py').read_bytes()
assert sha(old)=='b9adc2a91753e93b3381d7d7216940d0b1511743563201329a76a9ff281115f2'
assert sha(new)=='f7197183712450099e8d1254f673cbda330125b48f1c9f5d178370b39e7d37af'
expected=old.replace(b'run_market_current_source_pregate_2582_20261113.py',b'run_s0b_current_source_pregate_2583_20261113.py').replace(b'f3448ae300ff865053c6609346fba5a70bc1798f6e226a2d505e7894ec1bd67a',b'c6bb970b84a89ff20c1f83b4faa401f38ad70eb332c31808ab16ef5c51fa4d6b')
assert new==expected
capture=(R/'_wf/codex-01a187fc/run_s0b_current_source_pregate_2583_20261113.py').read_bytes();assert sha(capture)=='c6bb970b84a89ff20c1f83b4faa401f38ad70eb332c31808ab16ef5c51fa4d6b'
prep=(T/'S0B5_NATIVE_PREPARATION.json').read_bytes();assert sha(prep)=='b93300e78f60aed6bd825605574cc3eeb5e16b978a62f99e91bee14c268474a9';v=json.loads(prep)
def long_path(path):
    p=Path(path);assert p.is_absolute() and p.is_relative_to(R/'.cache') and '..' not in p.parts
    return Path('\\\\?\\'+str(p))
pg=long_path(v['pg_result_path']).read_bytes();assert sha(pg)==v['pg_result_sha256'];data=json.loads(pg);assert data['exit']==0 and data['head']=='2fc0bfe05a221327ea49d705657b144997c86464'
assert sha(long_path(v['selectors_path']).read_bytes())==v['selectors_sha256']
stamp=datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')
proof={'utc':stamp,'reviewer':'Root01a187fc','result':'CLOSED0_SOURCE_ONLY_FOR_TWO_EXPLICIT_INVOCATIONS','old':sha(old),'new':sha(new),'inverse':'EXACT_TWO_CAPTURE_FILENAME_AND_SHA_SUBSTITUTIONS','capture':sha(capture),'pg':sha(pg),'authorized':['allocator4 original Linux A exact2fc','S0b5 first router A exact2fc'],'unchanged':'original845/3da9/all source checks/PG AFTER binding/terminal checks; existing unused PAGE branch not executed for these literal selectors'}
(T/'ROOT_2583_OUTER_REVIEW.json').write_text(json.dumps(proof,indent=2)+'\n',encoding='utf-8')
p=R/'docs/HANDOFF.md';raw=p.read_bytes();text=raw.decode('utf-8').replace('\r\n','\n');anchor='## Now (current entries only)\n';assert text.count(anchor)==1
note=f'ANSWER {stamp} TO ROOT: Root actual inverse review CLOSED0 of outerf719: EXACT b9adc except two fixed capture filename/SHA substitutions to qualifiedc6bb; fullhelperpins/PGAFTERhash/original845/source/terminal checks held. Actual PGda2883 GREEN on2fc verified. RELEASE FIRST S0b5 router A per prep b93300e7/selector52bdbe10 and already-authorized allocator4 Linux A per b4b483/selector0fc62a76 using SAME immutable outer; no extra runtime. S0b temporary .3 lease only until actual terminal/physical CLEAN. Different frozen2fc invocations and isolated resources, sourceprimaryfaec unqualified by them. All original failures preserved; no unbounded retry or broader phase claim.'
text=text.replace(anchor,anchor+'\n'+note+'\n',1);assert p.read_bytes()==raw;p.write_bytes(text.encode('utf-8'))
env=dict(os.environ,GIT_OPTIONAL_LOCKS='0')
for args in (['diff','--check','--','docs/HANDOFF.md'],['add','--','docs/HANDOFF.md'],['commit','-m','Release reviewed first S0b tests and allocator causal diagnostic'],['push','origin','main']):subprocess.run(['git','-c','core.fsmonitor=false',*args],cwd=R,env=env,check=True)
print(json.dumps(proof))
