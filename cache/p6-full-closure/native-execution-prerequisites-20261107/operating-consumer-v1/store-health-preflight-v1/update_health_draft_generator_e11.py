from pathlib import Path
import hashlib
import json
import subprocess

R=Path('C:/Users/NSDAA/CRYPTO')
W=R/'.claude/worktrees/p5-store-health'
Q=R/'.cache/p6-full-closure/native-execution-prerequisites-20261107/operating-consumer-v1/store-health-preflight-v1'
D=Q/'generator-donor-remedy-v1'
GH='C:/Program Files/GitHub CLI/gh.exe'
HEAD='a1178a6c3fcac0d6257eaba312c39afad5c2bc77'
def run(args):
    return subprocess.check_output(args,cwd=W,encoding='utf-8').strip()
assert run(['git','rev-parse','HEAD'])==HEAD and not run(['git','status','--porcelain'])
body=Q/'PR_BODY.md'
old=body.read_text(encoding='utf-8')
(D/'PR_BODY_BEFORE_GENERATOR_RESULT.md').write_bytes(body.read_bytes())
start=old.index('Validation on frozen')
end=old.index('Dependency base is')
validation='''Validation and preserved outcomes:

- All seven product files remain byte-exact to `4da330f45aa9f31a61938276ac22e4f02f9303e7`. Current fixture-only carrier is `a1178a6c3fcac0d6257eaba312c39afad5c2bc77`.
- The actual ARM/Python 3.14.8 run completed CLEAN with **17 PASS, 1 fixture FAIL and 20 uncollected**. The failed generator-body control stopped at Code assignment before its product subject: its plain-function donor triggered a generator-kind DeprecationWarning under warnings-as-errors. The complete 38-case run remains RED.
- The correction uses a matching generator donor and checks Code-kind bits plus the original closure count before assignment. It changes no product guard, warning policy, payload, oracle or budget. The complete test-module inverse preserves every other original body and input; the existing lesson records the measured fixture mistake.
- Changed-test Ruff, formatting and strict mypy pass. The original pre-gate on 4da was static GREEN171/CLEAN; the new current default pre-gate is running on the frozen fixture carrier. Root's integrated product review is reused only for the exact unchanged product source; the fixture delta/current native acceptance remains separate.
- The next Root-dispatched native scope is **only the failed case plus 20 uncollected cases (21)**. The 17 real passes are retained. The separately retained original S1 defect witness is not acceptance of this correction. No author-native dispatch, passed-scope replay, full gate or default/phase clearance is claimed.

'''
body.write_text(old[:start]+validation+old[end:],encoding='utf-8',newline='\n')
subprocess.run([GH,'pr','edit','165','--repo','prositesa/crypto','--body-file',str(body)],cwd=W,check=True)
view=json.loads(run([GH,'pr','view','165','--repo','prositesa/crypto','--json','headRefOid,isDraft,url,body']))
assert view['headRefOid']==HEAD and view['isDraft']
assert view['body'].replace('\r\n','\n').strip()==body.read_text(encoding='utf-8').replace('\r\n','\n').strip()
assert run(['git','rev-parse','HEAD'])==HEAD and not run(['git','status','--porcelain'])
out={'grade':'DRAFT_BODY_ACTUAL_RED_AND_TEST_REMEDY_RECORDED','head':HEAD,'isDraft':True,'url':view['url'],'body_sha256':hashlib.sha256(body.read_bytes()).hexdigest(),'native_after_fix':'UNRUN','tracked':'UNCHANGED_CLEAN'}
p=D/'DRAFT_BODY_UPDATE_RECEIPT.json'
p.write_text(json.dumps(out,indent=2)+'\n',encoding='utf-8')
print(json.dumps({'url':view['url'],'head':HEAD,'receipt_sha256':hashlib.sha256(p.read_bytes()).hexdigest()}))
