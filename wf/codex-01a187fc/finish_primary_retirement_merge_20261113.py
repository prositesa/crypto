from pathlib import Path
from datetime import datetime, timezone
import hashlib
import json
import os
import re
import subprocess

R=Path('C:/Users/NSDAA/CRYPTO')
W=R/'.claude/worktrees/wf_716d3a0b-6d1-1'
E=R/'.cache/claude-85437152/p5-primary-receiver/root-takeover-20261113/actual-integration-v1'
env=dict(os.environ,GIT_OPTIONAL_LOCKS='0')
def git(*args):
    return subprocess.run(['git','-c','core.fsmonitor=false',*args],cwd=W,env=env,check=True,capture_output=True).stdout
def sha(b): return hashlib.sha256(b).hexdigest()
assert git('rev-parse','HEAD').decode().strip()=='291b7b63155a1c3f712f971143338560910e66e3'
assert git('rev-parse','MERGE_HEAD').decode().strip()=='49adb1e5ba89aaffc9e6b2fc0dc9151a8952e3a9'
assert git('diff','--name-only','--diff-filter=U').decode().splitlines()==['docs/HANDOFF.md']
p=W/'docs/HANDOFF.md'; raw=p.read_bytes()
(E/'HANDOFF_RETIREMENT_MERGE_CONFLICT.original').write_bytes(raw)
t=raw.decode('utf-8').replace('\r\n','\n')
pattern=re.compile(r'(?ms)^<<<<<<< [^\n]*\n(.*?)^=======\n(.*?)^>>>>>>> [^\n]*\n?')
assert len(list(pattern.finditer(t)))==1
t=pattern.sub(lambda m:m.group(1)+'\nHistorical supplier checkpoint (actual terminal result supersedes pending language):\n'+m.group(2),t)
stamp=datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')
note=f'ANSWER {stamp} TO ROOT/CLAUDE: SAME PRIMARY ordinary integration291b+49adb completed as source. Whole non-doc Git tree equals49adb except EXACT existing Source shimd1ec15de/db7; protection94dd/newtest85c616 held. Actual native5 ea1c PASS/CLEAN and staticPG2d7e are supplier evidence reused, no fresh current full-gate claim. Only HANDOFF conflicted; original preserved. Root owns Source/runtime integration, S9 owns disjoint S0b candidate pending physical release, final_train_prepare cold-import candidate, anyio_maintenance image67 terminal diagnosis. Existing H1-H5 on1b8 is not repeated; original focused RED/R6 obligations and full5/6 remain OPEN.'
anchor='## Now (current entries only)\n'; assert t.count(anchor)==1
t=t.replace(anchor,anchor+'\n'+note+'\n',1)
t=t.replace('- **CURRENT PR174 protection source WIP:** Retirement source repair94dd/test8968 reviewed CLOSED0 cdb40ada and static2 PASS; five new cases UNRUN. Prior Q2/Q7 supplier121a and its27 unrun cases retained. Actual shared producers, history split, native runtime and full5/6 acceptance OPEN.', '- **CURRENT PRIMARY integrated protection:** service94dd/newtest85c616 exact49adb, native5 PASS/CLEAN ea1c and current supplier staticPG2d7e retained. Pure Source terminal-delivery delegate d1ec integrated. Prior Q2/Q7 tests and actual callback/history/V2/runtime/full5/6 remain OPEN.')
prefix='| Phase 5 full closure |'; row=next(x for x in t.splitlines() if x.startswith(prefix))
t=t.replace(row,'| Phase 5 full closure | Root01a187fc / win-naji; actual Claude successor | OPEN. PRIMARY ordinary integration of49adb into291b keeps exact reviewed shim and native5/39/20 evidence. Original focused RED and H running; source repairs and R6 integration incomplete. | Apply reviewed S0b under disjoint ownership; actual boot/QUERY/completion/recovery/default composition, required gates/review/verified merges/deploy/acceptance. |',1)
assert p.read_bytes()==raw; p.write_bytes(t.encode('utf-8')); git('add','--','docs/HANDOFF.md')
assert not git('ls-files','-u')
def entries(ref):
    out={}
    for item in git('ls-tree','-r','-z',ref).split(b'\0'):
        if not item: continue
        meta,name=item.split(b'\t',1); mode,kind,oid=meta.decode().split(); assert kind=='blob';out[name.decode()]=(mode,oid)
    return out
expected=entries('49adb1e5ba89aaffc9e6b2fc0dc9151a8952e3a9')
expected['src/trader/sys/service/paper_financial_source.py']=entries('HEAD')['src/trader/sys/service/paper_financial_source.py']
actual={}
for item in git('ls-files','--stage','-z').split(b'\0'):
    if not item: continue
    meta,name=item.split(b'\t',1); mode,oid,stage=meta.decode().split();assert stage=='0';actual[name.decode()]=(mode,oid)
def code(x):return {k:v for k,v in x.items() if k!='AGENTS.md' and not k.startswith('docs/')}
assert code(actual)==code(expected)
assert actual['deploy/router/bootstrap.toml'][1]=='007735c8c2f6a76bc7e5788597dbf8b32228b47f'
git('diff','--cached','--check')
git('commit','-m','Merge reviewed protection retirement into primary receiver')
head=git('rev-parse','HEAD').decode().strip(); tree=git('rev-parse','HEAD^{tree}').decode().strip()
git('push','origin','claude/p5-primary-receiver')
remote=git('ls-remote','origin','refs/heads/claude/p5-primary-receiver').decode().split()[0];assert remote==head
proof={'utc':stamp,'head':head,'tree':tree,'parents':['291b7b63155a1c3f712f971143338560910e66e3','49adb1e5ba89aaffc9e6b2fc0dc9151a8952e3a9'],'non_doc_inverse':'EXACT_49ADB_PLUS_PRESERVED_SOURCE_SHIM','metadata_count':len(actual),'protected':'NAME/OID_ONLY_UNREAD','conflict_sha256':sha(raw),'qualification':'SUPPLIER_BOUNDED_RESULTS_REUSED; CURRENT_INTEGRATION_UNQUALIFIED'}
(E/'RETIREMENT_MERGE_PROOF.json').write_text(json.dumps(proof,indent=2)+'\n',encoding='utf-8')
print(json.dumps(proof))
