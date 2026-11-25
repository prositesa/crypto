from pathlib import Path
from datetime import datetime, timezone
import ast
import copy
import hashlib
import importlib.util
import json
import re
import sys

R = Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO')
C = Path('C:/Users/NSDAA/CRYPTO')
A = C / '.cache/integration/p5-continuity-20261124'
BASE = 'f808ca3d8984d5fab41b70da134597673d59ca99'
BEFORE = '66acae2b7b32ac023fa0edad739db3120ac1d60e'
assert len(sys.argv) == 3 and all(re.fullmatch('[a-f0-9]{64}', value) for value in sys.argv[1:])
candidate_sha, patch_sha = sys.argv[1:]

def sha(raw):
    return hashlib.sha256(raw).hexdigest()

def module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    value = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(value)
    return value

g = module('setting_model_git', R / '.cache/p5-closure-20261123/checked_git_evidence.py')
c = module('setting_model_commit', C / '_wf/codex-01a20b61/checked_commit.py')
assert g.git(R, 'rev-parse', 'HEAD') == BEFORE and not g.git(R, 'status', '--porcelain')
assert not g.git(R, 'diff', '--name-only', BASE, BEFORE, '--', '.', ':(exclude)docs/**')
core = R / '.cache/p5-workers/runtime-retirement-test-20261125/.cache/setting-model-job-20261125'
target = 'src/trader/store/repos/paper_risk.py'
old = (R / target).read_bytes()
raw = (core / 'paper_risk.candidate.py').read_bytes()
patch = core / 'setting-model.patch'
assert sha(old) == 'e10e0285b9122282260996b523e88968f11de28bfdb7e1f8a58291a823ede930'
assert old == (core / 'paper_risk.original.py').read_bytes() == g.runner(['git', '-C', str(R), 'show', BASE + ':' + target]).stdout
assert sha(raw) == candidate_sha and sha(patch.read_bytes()) == patch_sha
before_ast, after_ast = ast.parse(old), ast.parse(raw)

def function(tree, name):
    result, = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == name]
    return result

outer_old = function(before_ast, '_native_setting_origin')
outer_new = function(after_ast, '_native_setting_origin')
model_old = function(outer_old, 'model')
model_new = function(outer_new, 'model')
parse = function(model_new, 'parse')
detach = function(model_new, 'detach')
assert [ast.dump(n) for n in model_old.body[:2]] == [ast.dump(n) for n in model_new.body[:2]]
assert [ast.dump(n) for n in model_old.body[2:]] == [ast.dump(n) for n in parse.body]
expected_detach = ast.parse('def detach(value: T) -> T:\n    return value.model_copy(deep=True)\n').body[0]
assert ast.dump(detach) == ast.dump(expected_detach)
expected_return = ast.parse('once_by_bytes_detached(f"paper_risk.native_setting_origin.{name}", text, parse, detach)', mode='eval').body
assert isinstance(model_new.body[-1], ast.Return) and ast.dump(model_new.body[-1].value) == ast.dump(expected_return)
assert len(model_new.body) == 5
index = outer_new.body.index(model_new)
outer_new.body[index] = copy.deepcopy(model_old)
assert ast.dump(after_ast) == ast.dump(before_ast)
g.runner(['git', '-C', str(R), 'apply', '--check', str(patch)])
out = A / 'setting-model-data-20261125'
out.mkdir(exist_ok=False)
(out / 'supporting-packet').mkdir()
for file in core.iterdir():
    if file.is_file() and file.suffix in ('.py', '.json', '.patch', '.txt'):
        (out / 'supporting-packet' / file.name).write_bytes(file.read_bytes())
row = dict(path=target, base_sha256=sha(old), sha256=candidate_sha, patch_sha256=patch_sha)
proof = dict(base=BASE, before=BEFORE, paths=[row], source_ACK='P5-SETTING-MODEL-DATA-20261125', root_claim='Root01a20925/NAJI', phase_acceptance=False, independent_review='PENDING_ACTUAL_SOURCE', normalized_old_full_ast_identical=True, original_full_parser_ast_held=True, no_outer_checks_moved=True, ordinary_mutable_models_detached_every_scoped_return=True)
(out / 'source-ack-before-write.json').write_text(json.dumps(proof, indent=2) + '\n')
(out / 'before.py').write_bytes(old)
(out / 'candidate.py').write_bytes(raw)
(out / 'setting-model.patch').write_bytes(patch.read_bytes())
(R / target).write_bytes(raw)
g.runner(['git', '-C', str(R), 'apply', '--reverse', '--check', str(patch)])
msg = ('Source ACK P5-SETTING-MODEL-DATA-20261125: only paper_risk.py nested setting model parser changes over f808ca3d. Existing once_by_bytes_detached uses exact text and each fixed private field/type namespace, original strict/canonical parser verbatim, model_copy(deep=True) every scoped return. Root actual AST proof: replace only that nested helper with its old definition and the complete old file AST is identical; all outer approval/H5/phase/binding/wire/SQL/current/FULL/parent/5s6s checks remain executed. Actual source holds one _SystemStage inputs across TX1/TX2 and serializes original intent/answer/inputs/limits and same projected request; same physical origin/checkpoint scan reaches their durable rows. Not all15equal or measured savings. Current full frozen static/source review pending, then changed NEW4 and original Fill x86/test3 diagnostics. Prior primary GREEN4 remains source-bound a3b; current Fill f808 x86/native RED remains. Automatic normal sync continuation38436 runs separately on real lock-only retries, original reports explicit. All18/full affected/Linux/native/hardening/mutations/final integrated review/verifiedmerge/release/deploy OPEN.')
replacements = {
    '- **P5-VERIFIED-SOURCE-UNION-': '- **P5-VERIFIED-SOURCE-UNION-20261125:** Exact source layers through f808 plus current setting pure-model decoder; original full parser/outer full-file AST held, exact bytes and detached models only. Latest actual results below.\n',
    '- **P5-PR216-CURRENT-MAIN-DOC-UNION-': '- **P5-PR216-CURRENT-MAIN-DOC-UNION-20261125:** Current setting pure-model decoder adopted; actual static/source review then changed original diagnostics pending. Prior Fill x86/native RED, all final integration/acceptance/merge/release/deploy OPEN.\n',
    '- **Current P5 source:**': '- **Current P5 source:** ' + msg + '\n',
    '| Phase5 full closure |': '| Phase5 full closure | Root Codex01a20925 / NAJI | Setting strict-model exact-data reuse adopted; current full static/source review and changed original diagnostics next. Prior Fill x86/native RED; all18/final acceptance OPEN. |\n',
    '| P5-FILL-PROTECTION-20261124 |': '| P5-FILL-PROTECTION-20261124 | Root Codex01a20925 / NAJI | Current setting-model exact-data reuse preserves every outer check and real5s6s; no current runtime/savings yet. Original changed NEW4/Fill x86/native next after actual source gates. |\n',
    '| P5-RUNTIME-PROTECTION-RETIREMENT-CACHE |': '| P5-RUNTIME-PROTECTION-RETIREMENT-CACHE | Root Codex01a20925 / NAJI | Core setting parser candidate adopted; original strict/canonical parser and all outer AST held, detached fresh models by existing helper. Source author lease returned, Root gates/runtime. |\n',
}
p = R / 'docs/HANDOFF.md'
lines = p.read_text().splitlines(keepends=True)
for prefix, replacement in replacements.items():
    index, = [i for i, line in enumerate(lines) if line.startswith(prefix)]
    lines[index] = replacement
p.write_text(''.join(lines), newline='\n')
p = R / 'docs/evidence/phase-5/report.md'
lines = p.read_text().splitlines(keepends=True)
index, = [i for i, line in enumerate(lines) if line.startswith('Current checkpoint (2026-11-24):')]
lines[index] = 'Current checkpoint (2026-11-24): ' + msg + '\n'
p.write_text(''.join(lines), newline='\n')
p = R / 'docs/spec/mistakes-ledger.md'
p.write_text(p.read_text() + '\n\n### 2026-11-25 — Reuse exact nested model DATA without skipping outer setting checks\n\nDifferent durable setting phases can carry identical model JSON while their full risk-event bodies differ. Whole-event reuse alone does not remove this repeated strict decoding. Prove the real held stage and same fixed field/type, then use the existing exact-text job helper with independent deep model copies; keep the original full parser verbatim and every outer phase, binding, approval, H5, wire, real authority and currentness check. A count of15model calls is not proof of15equal bodies or of current savings; validate actual runtime separately.\n', newline='\n')
files = [target, 'docs/HANDOFF.md', 'docs/evidence/phase-5/report.md', 'docs/spec/mistakes-ledger.md']
assert set(g.git(R, 'diff', '--name-only').splitlines()) == set(files)
c.pipeline(R, 'fix: reuse exact setting model data within each job', files, 'HEAD:claude/p5-path-merge', g.runner, expected_head=BEFORE)
head = g.git(R, 'rev-parse', 'HEAD')
proof.update(head=head, clean=not bool(g.git(R, 'status', '--porcelain')))
(out / 'source-proof.json').write_text(json.dumps(proof, indent=2) + '\n')
p = A / 'current-v7.json'
value = json.loads(p.read_text())
value.update(p5_root_head=head, p5_current_root_code_head=head, p5_setting_model_union=proof, p5_live_runtime_jobs=0, updated_utc=datetime.now(timezone.utc).isoformat(), next='Actual full frozen static plus same source review, then changed original NEW4/Fill x86/native test3 diagnostics; all18OPEN.')
p.write_text(json.dumps(value, indent=2) + '\n')
(C / '.cache/p5-closure-20261123/adopt_setting_model_data_20261125.py').write_bytes(Path(__file__).read_bytes())
print(json.dumps(dict(head=head, base=BASE, phase_acceptance=False)))
