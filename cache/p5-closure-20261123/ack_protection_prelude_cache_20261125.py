"""Exact CACHE proposal review and finite source lease; no source mutation."""
from datetime import datetime, timezone
from pathlib import Path
import ast
import hashlib
import importlib.util
import json

ROOT = Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO')
CANON = Path('C:/Users/NSDAA/CRYPTO')
PACKET = ROOT / '.cache/p5-workers/plan-return-verify-20261125/.cache/protection-prelude-ca81'
def module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    value = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(value)
    return value
g = module('prelude_ack_git', ROOT / '.cache/p5-closure-20261123/checked_git_evidence.py')
c = module('prelude_ack_commit', CANON / '_wf/codex-01a20b61/checked_commit.py')
head = g.git(ROOT, 'rev-parse', 'HEAD')
assert head == 'c20ca4983891492297b0d911a620f4b4cf6518bf' and not g.git(ROOT, 'status', '--porcelain')
proof_raw = (PACKET / 'proposal-proof.json').read_bytes()
candidate = (PACKET / 'candidate_test.py').read_bytes()
patch = (PACKET / 'observer.patch').read_bytes()
assert hashlib.sha256(proof_raw).hexdigest() == 'fbe7f33453c502389a6f85eeaf542578280d46041400dd7e24467d43f1ca00d0'
assert hashlib.sha256(candidate).hexdigest() == 'ca2aaa0ea64240644c64dd40ac854f3e92e2700b39f419e56cf779035a7368a7'
assert hashlib.sha256(patch).hexdigest() == 'f00f8ae1368101ec62937193db3d152c32900166ea966edd2ee6bc9fe5259bc0'
source_path = 'tests/unit/service/test_native_paper_fill_protection.py'
base = (ROOT / source_path).read_bytes()
assert hashlib.sha256(base).hexdigest() == '3f493fa9daa82d576838814a5107947704e5a273982ff91a0c85b558c2b968bd'
def definitions(raw):
    return {node.name:ast.dump(node, include_attributes=False) for node in ast.parse(raw).body if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef)}
old, new = definitions(base), definitions(candidate)
held = {name:body == new.get(name) for name, body in old.items() if name != 'protection_cause'}
assert len(held) == 17 and all(held.values())
g.git(ROOT, 'apply', '--check', str(PACKET / 'observer.patch'))
proof = json.loads(proof_raw)
assert proof['original_control_query_calls'] == proof['candidate_control_query_calls']
assert all(value == 0 for key, value in proof['static'].items() if key in {'ruff','mypy','format-check','imports'})
claim = ('ROOT SOURCE ACK P5-PROTECTION-PRELUDE-ca81: reviewed exact finite CACHE candidateca2aaa0e/'
    'patchf00f8ae1/prooffbe7f334. All17 old non-observer definitions/permanent assertions held; '
    'one genuine TRADE scope, original commit/read_origin/checkpoint, unchanged four Runtime jobs '
    'plus four direct Writer.run operations,32 decode records TOTAL, two calls per six async labels. '
    'Actual Writer-thread wall/CPU only; async CPU/purequeue/pre-reception/entrynow and cap overflow '
    'UNKNOWN, inclusive/nonadditive/overheadNOT_ISOLATED. Deferred exact-byte/anchor grouping only '
    'after horizon; no raw financial bodies. Same original30s watchdog/max3 already-held Tasks/'
    'six await frames, no new Task/timer/SQL/controlClock/business predicate or self-tamper fence. '
    'Core sole source lease ONLY fill_protection test plus own coordination/lesson docs; new '
    'isolated branch/worktree from this Root claim, preserving old workers/branches/evidence and '
    'all other ca81 code/e9 fixture/functional submit. Source claim+normal sync before writes; '
    'actual current static/fullPG/SAME review and Root-owned changed diagnostic+load remain required. '
    'Root only docs while lease active; no author runtime. Original5s6s/all18 remain OPEN.')
path = ROOT / 'docs/HANDOFF.md'
raw = path.read_bytes()
rows = raw.decode('utf-8').splitlines(keepends=True)
for prefix in ('- **Current P5 source:**', '| P5-FILL-PROTECTION-20261124 |'):
    index, = [i for i, row in enumerate(rows) if row.startswith(prefix)]
    if prefix.startswith('|'):
        rows[index] = '| P5-FILL-PROTECTION-20261124 | Core p5_waveb_core under Root Codex01a20925 / win-naji | ' + claim + ' |\n'
    else:
        rows[index] = rows[index].rstrip('\n') + ' ' + claim + '\n'
assert path.read_bytes() == raw
path.write_text(''.join(rows), encoding='utf-8', newline='\n')
c.pipeline(ROOT, 'docs: authorize finite current protection-prelude observer source', ['docs/HANDOFF.md'], 'HEAD:claude/p5-path-merge', g.runner, expected_head=head)
new_head = g.git(ROOT, 'rev-parse', 'HEAD')
path = CANON / '.cache/integration/p5-continuity-20261124/current-v7.json'
value = json.loads(path.read_text())
value.update(p5_root_head=new_head, p5_prelude_observer={'status':'FINITE_SOURCE_ACK_BEFORE_AUTHOR_CLAIM_SYNC', 'owner':'p5_waveb_core', 'base':new_head, 'source_path':source_path, 'candidate_sha256':proof['candidate_test_sha256'], 'patch_sha256':proof['patch_sha256'], 'all17_definitions_held':True, 'author_runtime':False}, updated_utc=datetime.now(timezone.utc).isoformat())
path.write_text(json.dumps(value, indent=2) + '\n', encoding='utf-8')
area = CANON / '.cache/integration/p5-continuity-20261124/protection-prelude-ca81'
area.mkdir(exist_ok=False)
(area / 'root-source-ack.json').write_text(json.dumps({'root_claim':new_head, 'base_before_claim':head, 'candidate_sha256':proof['candidate_test_sha256'], 'patch_sha256':proof['patch_sha256'], 'outside_observer_defs_held':held, 'scope':claim, 'runtime':False}, indent=2)+'\n', encoding='utf-8')
for name in ('candidate_test.py', 'observer.patch', 'proposal-proof.json'):
    (area / name).write_bytes((PACKET / name).read_bytes())
(CANON / '.cache/p5-closure-20261123/ack_protection_prelude_cache_20261125.py').write_bytes(Path(__file__).read_bytes())
print(json.dumps({'root_claim':new_head, 'source_lease':'CORE_ONLY_FILL_PROTECTION', 'candidate':proof['candidate_test_sha256'], 'runtime':False}))
