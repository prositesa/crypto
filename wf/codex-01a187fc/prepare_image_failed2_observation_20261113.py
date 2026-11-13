from pathlib import Path
from datetime import datetime, timezone
import ast
import hashlib
import json
import os
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
B = R / '.cache/p6-full-closure/si9-native-image-transport-v1/review-repair-v1/utf8-reuse-v1/failed-two-observation-v1'
S = B / 'static-repair-v1'
O = B / 'root-utf8-v1'
W = R / '.claude/worktrees/si9-failed2-observation'
BASE = '87f50ba019a0009a2b7a22f5ccf69b3fd6954cc9'
branch = 'codex/p6-si9-failed2-observation'
sha = lambda raw: hashlib.sha256(raw).hexdigest()
env = dict(os.environ, GIT_OPTIONAL_LOCKS='0')
def git(root, *args):
    return subprocess.run(['git','-c','core.fsmonitor=false',*args],cwd=root,env=env,check=True,capture_output=True).stdout
assert not O.exists() and not W.exists()
candidate_raw = (B / 'CURRENT_CANDIDATE.json').read_bytes()
candidate = json.loads(candidate_raw)
assert candidate['base'] == BASE
assert sha((S / 'OBSERVATION_CANDIDATE.patch').read_bytes()) == '3af3e6ddb813ef5570c29116e9f63b1c8c0e50415f4711fe84fc54b2ad6c2ae1'
inputs = {}
for row in candidate['source_rows']:
    name = row['path']
    assert name.startswith('tests/') and '..' not in name.split('/')
    old = git(R, 'show', BASE + ':' + name)
    new = (S / (name.replace('/','__') + '.txt')).read_bytes()
    assert sha(old) == row['original_sha256'] and sha(new) == row['proposed_sha256']
    if name.endswith('test_brain_helper_barrier.py'):
        assert new.count(b'.decode("ascii")') == 2
        changed = new.replace(b'.decode("ascii")', b'.decode("utf-8")')
        assert changed.replace(b'.decode("utf-8")',b'.decode("ascii")') == new
        new = changed
    compile(new, name, 'exec')
    tree = ast.parse(new.decode('utf-8'))
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == 'parametrize' and node.args and isinstance(node.args[0], ast.Constant) and isinstance(node.args[0].value, str):
            assert 'request' not in [v.strip() for v in node.args[0].value.split(',')]
    inputs[name] = (old,new)
# Claim the diagnostic before editing it; PR178 itself remains frozen and unchanged.
stamp = datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')
h = R / 'docs/HANDOFF.md'; original = h.read_bytes(); text = original.decode('utf-8').replace('\r\n','\n')
anchor = '## Now (current entries only)\n'; assert text.count(anchor) == 1
note = f'ANSWER {stamp} TO ROOT: SoleRoot claims existing PR178 failed-two diagnostic in isolated codex/p6-si9-failed2-observation, NEVER_MERGE_DIAGNOSTIC_ONLY on base87f. Retained candidate3af3 reviewed, original assertions/deadlines/markers/cleanup unchanged; fix ONLY two new ascii decodes to explicit UTF8 before qualifying. Original full67 result750d remains RED; native54/66 and7785 passes reused. Prior exact CID36c64039 was observed absent by successful read-only docker ps exact-ID query (empty output), no new cleanup. Next current defaultPG then exactly two original failed leaf selectors on Linux A with observation; no H5 parameter caller or extra original pass replay. PR178 physical product unchanged; no native/image/RouterOS effect.\n'
text = text.replace(anchor, anchor + '\n' + note, 1)
prefix='| P6 native image derivative transport |'
rows=[x for x in text.splitlines() if x.startswith(prefix)]; assert len(rows)==1
text=text.replace(rows[0], '| P6 native image derivative transport | SoleRoot / win-naji; PR17887f held, isolated diagnostic branch claimed | Native54/66 retained; full67 remains RED7785P2F+1 native-only skip/CLEAN750d. Root reviewed diagnostic3af3; correct two UTF8 literals before currentPG and failed-two observation. | Original two failed leafs only; actual derivative image/roles/lifecycle/deploy/phase remain OPEN. |',1)
assert not git(R,'diff','--cached','--name-only') and h.read_bytes()==original
h.write_bytes(text.encode('utf-8'));git(R,'diff','--check','--','docs/HANDOFF.md');git(R,'add','--','docs/HANDOFF.md');git(R,'commit','-m','Claim original image failures for bounded causal observation');git(R,'push','origin','main')
git(R,'worktree','add','-b',branch,str(W),BASE)
O.mkdir()
for name,(old,new) in inputs.items():
    target=W/name; assert target.read_bytes()==old
    target.write_bytes(new)
    (O/(name.replace('/','__')+'.txt')).write_bytes(new)
lesson='Diagnostic test additions must obey the same UTF-8 text-open/decode rule as shipped tests. Preserve original fault assertions and wait budgets; retain original uninstrumented failures. Observers must preserve retained child birth/pidfd and the original consuming owner, and their timings are diagnostic only, never an acceptance pass.'
for name in ('AGENTS.md','docs/spec/mistakes-ledger.md'):
    path=W/name; raw=path.read_bytes(); content=raw.decode('utf-8'); assert lesson not in content
    path.write_bytes((content+'\n\n2026-11-13 Root image failed-two observation: '+lesson+'\n').encode('utf-8'))
dh=W/'docs/HANDOFF.md';raw=dh.read_bytes();content=raw.decode('utf-8').replace('\r\n','\n');assert content.count(anchor)==1
content=content.replace(anchor,anchor+'\n'+note,1);dh.write_bytes(content.encode('utf-8'))
git(W,'diff','--check','--',*inputs,'AGENTS.md','docs/spec/mistakes-ledger.md','docs/HANDOFF.md')
git(W,'add','--',*inputs,'AGENTS.md','docs/spec/mistakes-ledger.md','docs/HANDOFF.md');git(W,'commit','-m','Observe original image failures without changing acceptance assertions')
head=git(W,'rev-parse','HEAD').decode().strip();tree=git(W,'rev-parse','HEAD^{tree}').decode().strip()
git(W,'push','origin',branch);assert git(W,'ls-remote','origin','refs/heads/'+branch).decode().split()[0]==head
meta=git(W,'ls-tree','-r','-z',head).split(b'\0');count=sum(bool(x) for x in meta);assert count==2515
for entry in meta:
    if entry: assert entry.split(b'\t',1)[1] != b'deploy/router/bootstrap.toml'
pg=R/'_wf/codex-01a187fc/run_nohc_source_pregate_20261112.py';pgsha=sha(pg.read_bytes())
oldcaller=R/'_wf/codex-01a187fc/run_primary_bounded_2584_20261113.py';oldraw=oldcaller.read_bytes();assert sha(oldraw)=='c50fae5415ba25ca38d6413ff3de7d04f50d4415c46e47a238fb89d5faac71be'
oldname=b'run_primary_current_source_pregate_2584_20261113.py';oldsha=b'cf392f219dc57ec3591b8093fd7973cfc4c6de2944cb7a882da14e153608f25e'
assert oldraw.count(oldname)==oldraw.count(oldsha)==1
newraw=oldraw.replace(oldname,pg.name.encode()).replace(oldsha,pgsha.encode())
assert newraw.replace(pg.name.encode(),oldname).replace(pgsha.encode(),oldsha)==oldraw
caller=R/'_wf/codex-01a187fc/run_image_failed2_bounded_20261113.py';assert not caller.exists();caller.write_bytes(newraw)
report={'status':'DIAGNOSTIC_ONLY_SOURCE_FROZEN_RUNTIME_UNRUN','base':BASE,'head':head,'tree':tree,'metadata_count':count,'source_changes':{name:{'old':sha(old),'new':sha(new)} for name,(old,new) in inputs.items()},'original_3af3_preserved':True,'only_candidate_correction':'two ascii to utf-8 literals; exact inverse','source_review':'Root read all three-file diff; original numerical bounds, fault assertions and cleanup remain. Observed helper no data consumption, waitid WNOWAIT and child birth checks. Perturbed timing not accepted.', 'source_review_limits':['Independent integrated review still required before any product merge. This diagnostic never merges.'],'old_caller':sha(oldraw),'new_caller':sha(newraw),'caller_inverse_only_fixed_capture_name_and_sha':True,'pregate_sha256':pgsha,'original_receipt':'845695485b40e79b69cfa258260bb698f6058bab58610603cee364f03132d3db'}
(O/'SOURCE.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
print(json.dumps(report),flush=True)
cmd=['C:/Python314/python.exe','-I','-B','-X','utf8',str(pg),head,tree,str(count),str((O/'current-pregate').relative_to(R)).replace('\\','/'),'pg-image-failed2-observation']
print('CURRENT_PG_COMMAND',json.dumps(cmd),flush=True)
subprocess.run(cmd,cwd=R,env=env,check=True)
