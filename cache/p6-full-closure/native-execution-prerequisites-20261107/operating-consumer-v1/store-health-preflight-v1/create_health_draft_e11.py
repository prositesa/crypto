from pathlib import Path
import datetime
import hashlib
import json
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/p5-store-health'
Q = R / '.cache/p6-full-closure/native-execution-prerequisites-20261107/operating-consumer-v1/store-health-preflight-v1'
GH = 'C:/Program Files/GitHub CLI/gh.exe'
HEAD = '4da330f45aa9f31a61938276ac22e4f02f9303e7'
BRANCH = 'codex/p5-store-health'
def command(args):
    return subprocess.check_output(args, cwd=W, encoding='utf-8').strip()
def identity():
    index = subprocess.check_output(['git', 'ls-files', '-s'], cwd=W)
    return {'head':command(['git','rev-parse','HEAD']), 'status':command(['git','status','--porcelain']), 'index_sha256':hashlib.sha256(index).hexdigest()}
before = identity()
assert before['head'] == HEAD and not before['status']
remote = command(['git','ls-remote','origin','refs/heads/'+BRANCH])
assert remote.split()[0] == HEAD
old = json.loads(command([GH,'pr','list','--repo','prositesa/crypto','--state','open','--head',BRANCH,'--json','number,headRefOid,isDraft,url']))
assert not old, old
body = Q/'PR_BODY.md'
url = command([GH,'pr','create','--repo','prositesa/crypto','--base','main','--head',BRANCH,'--draft','--title','Observe native Store integrity and committed audit health','--body-file',str(body)])
view = json.loads(command([GH,'pr','view',url,'--repo','prositesa/crypto','--json','number,title,url,baseRefName,headRefName,headRefOid,isDraft,body']))
assert view['headRefOid'] == HEAD and view['headRefName'] == BRANCH and view['baseRefName'] == 'main' and view['isDraft']
assert view['body'].replace('\r\n','\n').strip() == body.read_text(encoding='utf-8').replace('\r\n','\n').strip()
after = identity()
assert before == after
out = {'grade':'VERIFIED_DRAFT_ONLY_NOT_READY_OR_NATIVE_ACCEPTANCE', 'utc':datetime.datetime.now(datetime.UTC).isoformat(), 'before':before,'after':after,'draft':view,'body_file_sha256':hashlib.sha256(body.read_bytes()).hexdigest(),'native':0,'limits':'No source/HEAD/HANDOFF/index change; no merge/auto-merge or ready claim. Root owns canonical pointer/result and native queue.'}
p = Q/'DRAFT_PR_RECEIPT_E11.json'
assert not p.exists()
p.write_text(json.dumps(out,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
print(json.dumps({'url':view['url'],'number':view['number'],'head':HEAD,'isDraft':True,'receipt_sha256':hashlib.sha256(p.read_bytes()).hexdigest()}))
