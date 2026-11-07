from pathlib import Path
import hashlib
import json
import subprocess

ROOT=Path('C:/Users/NSDAA/CRYPTO')
Q=ROOT/'.cache/p6-full-closure/p5-paper-model-keys-20261107'
WORK=ROOT/'.claude/worktrees/p5-paper-model-keys'
BASE='edbad2cc14b509e300fb2944f93397ad73105a5f'
FILES=['src/trader/config/keys.py','src/trader/config/deferred.py','config/settings/defaults.export.toml',
       'tests/unit/config/test_deferred_keys.py','tests/unit/config/test_defaults.py','tests/unit/config/test_registry.py',
       'docs/evidence/step-1b/config-deferred-keys-and-bounds.md']
def run(*args):
    return subprocess.check_output(args,cwd=ROOT,encoding='utf-8').strip()
assert run('git','status','--porcelain')==''
assert hashlib.sha256((ROOT/'.cache/p5-design/PLAN.md').read_bytes()).hexdigest()=='a370c67987028d9a8b2e08a17c580e2bc5d9d95d45710ef2bfa88b895616f85d'
assert not WORK.exists()
Q.mkdir(exist_ok=True)
claim={'owner':'Root01a187fc / win-naji','branch':'codex/p5-paper-model-keys','base':BASE,
       'scope':FILES,'plan_sha256':'a370c67987028d9a8b2e08a17c580e2bc5d9d95d45710ef2bfa88b895616f85d',
       'goal':'Register exactly the five original E15 PAPER model settings, removing corresponding deferred rows and updating exact export/evidence/whole existing tests.',
       'defaults':{'paper.latency.source':'MEASURED_REST_RTT','paper.impact.coefficient':'0','paper.queue.ahead_factor':'1.0','paper.fault.rate':'0.002','paper.seed':1},
       'constraints':'Original H/NEVER namespace; no new financial pool, allocation, leverage, readiness, native issuer, KeyManager or LIVE authority. Reuse original PaperSettings v1 constraints.',
       'UID_confirmed_no_unfinished_edits':True,'integrates_into':'SAME existing PR134 continuation, no new PR',
       'extra_companion_discovered':'Existing deferred-key test asserts rendered evidence table exactly; the one original evidence file is required, not a new replacement.',
       'phase_accepted':False}
(Q/'CLAIM.json').write_text(json.dumps(claim,indent=2)+'\n',encoding='utf-8')
factory=('CLAIM BEFORE SOURCE: UID extends only original AdminServerFactory binding in src/trader/sys/service/admin_composition.py plus WHOLE tests/unit/service/test_admin_composition.py, '
 'within the same existing PR134 startup goal and after ordinary integration of delivered Claude d237cb335 read surface. '
 'Preserve exact delivered codec/read algorithms/compose_admin semantics and the Root factory body where both exist; preserve all conflict stages. '
 'Bind original same-Store AuthorityState/DurableRiskPublication and actual owned integrity reaction, never a new financial/authority object or nonexistent kwargs. '
 'Public read startup may precede optional execution, but no half-bound ENTRY/effect ports or readiness. '
 'Constructor/binding signatures and actual generation/retirement must be preflighted before implementation. '
 'Claude reader source is delivered; no concurrent edits to his completed read body. Source review/current meaningful integration checks and full acceptance remain open.')
keys=('CLAIM BEFORE SOURCE: Root01a187fc / win-naji exclusively owns the seven paths in .cache/p6-full-closure/p5-paper-model-keys-20261107/CLAIM.json, '
 'on temporary codex/p5-paper-model-keys from exact UID edbad2cc14, for original E15 five registered model defaults only. '
 'Actual plan hash a370c679, PaperSettings v1 types/constraints and deferred/default/evidence consumers read before claim; UID confirmed no unfinished edits. '
 'Defaults: MEASURED_REST_RTT, impact0, queue1.0, fault0.002, seed1. Keep original H/NEVER and unsupported-v1 refusal, no guessed capital/leverage/FX/clock or native issuer. '
 'This bounded producer ordinary-integrates SAME PR134, no new PR. Next: branch claim+sync, exact source/default/export/evidence and whole affected checks, independent review; no default-runtime/phase completion.')
path=ROOT/'docs/HANDOFF.md';before=path.read_bytes();text=before.decode('utf-8')
anchor='## Now (current entries only)\n\n'
assert text.count(anchor)==1
text=text.replace(anchor,anchor+'- **P5 actual Admin factory binding supplemental ownership CURRENT:** '+factory+'\n'+'- **P5 E15 PAPER model key producer CURRENT:** '+keys+'\n',1)
table='| PR | Exact head | Source status and dependency |\n|---|---|---|\n'
assert text.count(table)==1
text=text.replace(table,table+'| P5 actual Admin factory binding | UID author / Root review / win-naji | '+factory+' |\n'+'| P5 E15 PAPER model key producer | Root author / UID consumer / win-naji | '+keys+' |\n',1)
assert path.read_bytes()==before
path.write_text(text,encoding='utf-8',newline='\n')
subprocess.run(['git','diff','--check'],cwd=ROOT,check=True)
subprocess.run(['git','add','--','docs/HANDOFF.md'],cwd=ROOT,check=True)
subprocess.run(['git','commit','-m','docs: claim original PAPER defaults and actual admin factory binding'],cwd=ROOT,check=True)
subprocess.run(['git','push','origin','main'],cwd=ROOT,check=True)
coord=run('git','rev-parse','HEAD');assert run('git','ls-remote','origin','refs/heads/main').split()[0]==coord
subprocess.run(['git','worktree','add','-b',claim['branch'],str(WORK),BASE],cwd=ROOT,check=True)
handoff=WORK/'docs/HANDOFF.md';b=handoff.read_bytes();t=b.decode('utf-8')
assert t.count(anchor)==1 and t.count(table)==1
t=t.replace(anchor,anchor+'- **P5 E15 PAPER model key producer CURRENT:** '+keys+'\n',1)
t=t.replace(table,table+'| P5 E15 PAPER model key producer | Root author / UID consumer / win-naji | '+keys+' |\n',1)
handoff.write_text(t,encoding='utf-8',newline='\n')
subprocess.run(['git','add','--','docs/HANDOFF.md'],cwd=WORK,check=True)
subprocess.run(['git','commit','-m','docs: claim exact five E15 PAPER model settings before source'],cwd=WORK,check=True)
subprocess.run(['git','push','-u','origin',claim['branch']],cwd=WORK,check=True)
print(json.dumps({'coordination':coord,'worktree':str(WORK),'status':'CLAIM_COMMITTED_AND_PUSHED_SOURCE_NOT_EDITED'}),flush=True)
