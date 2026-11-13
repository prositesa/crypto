from pathlib import Path
from datetime import datetime, timezone
import ast
import difflib
import hashlib
import json
import os
import subprocess

R=Path('C:/Users/NSDAA/CRYPTO');W=R/'.claude/worktrees/wf_716d3a0b-6d1-1'
E=R/'.cache/claude-85437152/p5-primary-receiver/h5-cf02-fault-repair-v1'
env=dict(os.environ,GIT_OPTIONAL_LOCKS='0')
def git(*args):return subprocess.run(['git','-c','core.fsmonitor=false',*args],cwd=W,env=env,check=True,capture_output=True).stdout
def sha(b):return hashlib.sha256(b).hexdigest()
base=git('rev-parse','HEAD').decode().strip();assert base=='1f85c3b083ee9af5b69360888650b91690caeacd'
assert not git('diff','--name-only','--','.',':(exclude)deploy/router/bootstrap.toml')
assert not git('diff','--cached','--name-only')
name='tests/hardening/h5/rows/exec.json';p=W/name;before=p.read_bytes();rows=json.loads(before);modified=json.loads(before)
row=next(r for r in modified if r['id']=='NEW-E15-CF-02');old=next(r for r in rows if r['id']==row['id'])
assert row['kind']=='RUN' and row['module']=='trader.adapters.paper.venue'
assert row['replacement']=='            pass\n'
anchor='    async def submit_order(\n        self, token: DispatchToken, request: OrderRequest, *, deadline_ns: int\n    ) -> VenueResult[VenueOrder]:\n'
payload='        if request.envelope is not None:\n            request = OrderRequest.model_validate(\n                {**dict(request), "envelope": None}, strict=True\n            )\n'
source=(W/'src/trader/adapters/paper/venue.py').read_bytes();text=source.decode('utf-8');assert text.count(anchor)==1
mutant=text.replace(anchor,anchor+payload,1)
original_ast=ast.parse(text);mutant_ast=ast.parse(mutant)
kind=next(n for n in mutant_ast.body if isinstance(n,ast.ClassDef) and n.name=='PaperVenue')
method=next(n for n in kind.body if isinstance(n,ast.AsyncFunctionDef) and n.name=='submit_order')
inserted=method.body.pop(0)
assert isinstance(inserted,ast.If) and ast.dump(inserted,include_attributes=False)==ast.dump(ast.parse(payload.strip()).body[0],include_attributes=False)
assert ast.dump(mutant_ast,include_attributes=False)==ast.dump(original_ast,include_attributes=False)
compile(mutant,'<diagnostic-CF02-mutant-not-executed>','exec')
row['anchor']=anchor;row['replacement']=anchor+payload
row['note'] += ' Current PRIMARY integration repair: the former single-raise deletion now reaches a separate primary-envelope lookup and earns ZERO_CREDIT:other, not evidence of the advertised admission fault. The replacement corrupts the actual public submit_order input by stripping its non-null envelope through the original strict OrderRequest constructor before unchanged admission/Core/Store checks. The same genuine LIVE-enveloped call must now execute instead of raising; the original killing test and strict call-phase judge are unchanged. Runtime kill evidence is required; no credit from source review.'
assert [r for r in modified if r['id']!=row['id']]==[r for r in rows if r['id']!=row['id']]
after=(json.dumps(modified,indent=2,ensure_ascii=False)+'\n').encode('utf-8')
assert not E.exists();E.mkdir()
(E/'exec.before.json').write_bytes(before);(E/'exec.after.json').write_bytes(after)
(E/'original-row.json').write_text(json.dumps(old,indent=2)+'\n',encoding='utf-8')
(E/'mutant.py.txt').write_bytes(mutant.encode('utf-8'))
(E/'candidate.patch').write_bytes(''.join(difflib.unified_diff(before.decode('utf-8').splitlines(True),after.decode('utf-8').splitlines(True),fromfile='a/'+name,tofile='b/'+name)).encode('utf-8'))
proof={'base':base,'source_sha256':sha(source),'original_row':old,'new_row':row,'only_one_catalogue_row_changed':True,'mutant_restores_exact_whole_source_AST_after_removing_one_added_if':True,'original_killing_test_sha256':sha((W/'tests/unit/paper/test_venue.py').read_bytes()),'original_judge_sha256':sha((W/'tests/hardening/h5/runner.py').read_bytes()),'before_sha256':sha(before),'after_sha256':sha(after),'runtime':'UNRUN','review':'Root source review only; independent integrated review debt retained'}
(E/'SOURCE_PROOF.json').write_text(json.dumps(proof,indent=2)+'\n',encoding='utf-8')
assert p.read_bytes()==before;p.write_bytes(after)
paths=[W/'docs/HANDOFF.md',W/'AGENTS.md',W/'docs/spec/mistakes-ledger.md'];raw={f:f.read_bytes() for f in paths};texts={f:raw[f].decode('utf-8').replace('\r\n','\n') for f in paths};h,a,l=paths
stamp=datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')
note=f'ANSWER {stamp} TO ROOT: Actual H5 NEW-E15-CF-02 source mutation repaired in ONE exec.json row on PRIMARY1f85: public submit_order strips non-null envelope through original strict constructor, so the original LIVE-refusal control must kill the real advertised admission fault. Product/killer/judge unchanged and exact source-AST inverse held. Original H-A/B verdict is ZERO_CREDIT:other, NOT SURVIVED; the displayed1passed is final baseline (runner result describes runs[-1]), not mutant success. Root earlier survived shorthand is corrected here; old raw retained. Runtime call-phase kill/current qualification UNRUN, independent integrated review debt retained; no waived row/deadline/grant.'
anchor_h='## Now (current entries only)\n';assert texts[h].count(anchor_h)==1;texts[h]=texts[h].replace(anchor_h,anchor_h+'\n'+note+'\n',1)
marker='## 5. Before you stop (or when a usage limit is near)';assert texts[a].count(marker)==1
rule='- Revalidate a retained mutation against the current product path after integration: removing an old refusal is not the advertised fault if a later guard or unrelated lookup still fails. Preserve the actual ZERO_CREDIT classification and distinguish the mutant from the final baseline log. Repair only the concrete fault payload or its genuine control, then require the original strict call-phase kill; never relabel or waive the row.'
assert rule not in texts[a];texts[a]=texts[a].replace(marker,rule+'\n\n'+marker,1)
sep='|---|---|---|---|---|---|---|';assert sep in texts[l]
record='| 2026-11-13 | Root successor / H5 owner | Retained CF02 single-raise mutation no longer produces LIVE admission after native-primary integration | Original H-A/B ZERO_CREDIT:other, not a credited kill | A new downstream envelope path changes mutation behavior despite unchanged killer | Mutate actual public input envelope discard, retain original product/test/judge and require real call-phase kill; runtime pending | h5-cf02-fault-repair-v1/SOURCE_PROOF.json |'
texts[l]=texts[l].replace(sep,sep+'\n'+record,1)
for f in paths:assert f.read_bytes()==raw[f];f.write_bytes(texts[f].encode('utf-8'))
names=[name,'docs/HANDOFF.md','AGENTS.md','docs/spec/mistakes-ledger.md'];git('diff','--check','--',*names);git('add','--',*names);assert set(git('diff','--cached','--name-only').decode().splitlines())==set(names)
git('commit','-m','Restore the live-envelope admission fault in its original mutation row');head=git('rev-parse','HEAD').decode().strip();git('push','origin','claude/p5-primary-receiver');assert git('ls-remote','origin','refs/heads/claude/p5-primary-receiver').decode().split()[0]==head
result={'head':head,'tree':git('rev-parse','HEAD^{tree}').decode().strip(),'source_proof_sha256':sha((E/'SOURCE_PROOF.json').read_bytes()),'patch_sha256':sha((E/'candidate.patch').read_bytes()),'runtime':'UNRUN'}
(E/'ACTUAL_SOURCE_COMMIT.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8');print(json.dumps(result))
