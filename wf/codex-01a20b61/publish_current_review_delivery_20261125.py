"""Publish actual completed review references, preserving concurrent doc history."""
import ast
import hashlib
import json
from pathlib import Path
import subprocess
import zipfile

C = Path('C:/Users/NSDAA/CRYPTO')
R = C / '.claude/worktrees/p6-coordination-01a20b61'
O = C / '.cache/integration/p6-p7-current-review-delivery-01a20b61/v1'

def git(*args):
    return subprocess.check_output(['git', '-C', str(R), *args])

assert not git('status', '--porcelain'), 'Preserve changed coordination checkout'
assert not O.exists(), 'Preserve existing publication'
O.mkdir(parents=True)
reviews = [
    ('p7-test2-ttl-held-custody-20261125/independent-workflow-review.json', 'bf4b46c3c7bcf25a30144b1e6bcc703fa881059a283b5ad9bf582dac03efaba1'),
    ('p7-b6-startup-diagnostic-proposal-20261125/independent-source-review.json', '6485d4432b76645c1bfb3169bbbd5eeaec224a39a40334068eebf51d07fbcc84'),
]
for name, digest in reviews:
    raw = (C / '.cache/p7-claude-provider/continuation-20261124' / name).read_bytes()
    assert hashlib.sha256(raw).hexdigest() == digest
    assert json.loads(raw)['findings'] == []
row = ('- **P6 SAME REVIEW DELIVERY TO P7 / P6 PRECHECK REFUSAL, 2026-11-25:** '
       'Actual SAME first fixed test2 public-read review CLOSED0 at C:/Users/NSDAA/CRYPTO/.cache/p7-claude-provider/continuation-20261124/p7-test2-ttl-held-custody-20261125/independent-workflow-review.json SHA bf4b46c3c7bcf25a30144b1e6bcc703fa881059a283b5ad9bf582dac03efaba1, findings[]. '
       'Packetcdf186/ZIP1da23/48 and raw Linux471be5-member coverage debt honestly retained; specific safety read closed, no effect/native/phase grant or new humanACK. RootP7 may authorize its own ONE fixed public observation under existing dedicated-target authority, independent of P6/HYG/formalphase. '
       'Actual SOURCE3 f61 SAME review also CLOSED0 at adjacent p7-b6-startup-diagnostic-proposal-20261125/independent-source-review.json SHA6485d4432b76645c1bfb3169bbbd5eeaec224a39a40334068eebf51d07fbcc84. '
       'Docs-only5db return byte association follows separately; RootP7 explicit subsequent release assigns NEW ecaa test plus returned fixture/controller EXCLUSIVELY P6 (older5db wording RootP7-only is superseded). '
       'No reread/replay of held bodies or causal2/ae4. Root starts ordinary contextual SOURCE3 adoption on current737 in disjoint source lane. '
       'Separately ONE P6 manual disposition v4-r3 refused PRECHECK ROOT_PROCESS_SINCE_CASE_UNRESOLVED BEFORE ALL_PREFLIGHT_COMPLETE/effects; result58b444fce95889fb5ebd5f6226da26ec5b6b51e405f6a9d7bb1a055769afeb5e/archiveb16adf7603a0d05f9ee2322a51d86ca6a9282faa53353208112fd4965ee29286. '
       'Unknown Root PID/birth was not emitted; no deletion/restore/extraSSH/retry/kill claimed. test/e694 and test2/28065 remain separate HELD cases. Courier prepares strict PRECHECK-ONLY numeric diagnostic to measure exact rejected record before any new effect decision. Whole PAPER/recovery/currentfullgates/phase/release/deploy OPEN.\n\n')
hf = R / 'docs/HANDOFF.md'
hf.write_bytes(row.encode() + hf.read_bytes())
git('add', '--', 'docs/HANDOFF.md')
git('diff', '--cached', '--check')
git('commit', '-m', 'docs: deliver actual P7 reviews and preserve P6 precheck refusal')
git('fetch', 'origin', 'main')
incoming = git('rev-parse', 'origin/main').decode().strip()
prior = git('rev-parse', 'HEAD').decode().strip()
merged = subprocess.run(['git','-C',str(R),'-c','merge.conflictStyle=merge','merge','--no-ff','--no-commit',incoming],capture_output=True)
if merged.returncode:
    conflicts = git('diff','--name-only','--diff-filter=U').decode().splitlines()
    assert conflicts and all(p.startswith('docs/') for p in conflicts), 'Preserve source conflict'
    module = ast.parse((C/'_wf/codex-01a20b61/join_returned_b6_32.py').read_text())
    fn = next(n for n in module.body if isinstance(n, ast.FunctionDef) and n.name == 'both')
    namespace = {}
    exec(compile(ast.Module(body=[fn],type_ignores=[]),'<original-doc-union>','exec'),namespace)
    with zipfile.ZipFile(O/'CONFLICT-STAGES.zip','x',compression=zipfile.ZIP_DEFLATED) as z:
        for path in conflicts:
            raw = (R/path).read_bytes()
            for stage in (1,2,3):
                z.writestr(str(stage)+'/'+path,git('show',f':{stage}:{path}'))
            z.writestr('working/'+path,raw)
            (R/path).write_bytes(namespace['both'](raw))
            git('add','--',path)
if (Path(git('rev-parse','--git-path','MERGE_HEAD').decode().strip())).exists():
    git('diff','--cached','--check')
    git('commit','-m','docs: preserve concurrent phase coordination updates')
git('push','origin','HEAD:main')
result = {'status':'PUBLISHED','prior':prior,'incoming':incoming,'head':git('rev-parse','HEAD').decode().strip(),'reviews':reviews,'clean':not bool(git('status','--porcelain'))}
(O/'RESULT.json').write_text(json.dumps(result,indent=2)+'\n')
print(json.dumps(result))
