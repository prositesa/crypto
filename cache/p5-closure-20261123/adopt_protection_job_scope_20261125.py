from pathlib import Path
from datetime import datetime, timezone
import ast
import hashlib
import importlib.util
import json
import sys

R = Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO')
C = Path('C:/Users/NSDAA/CRYPTO')
A = C / '.cache/integration/p5-continuity-20261124'
BASE = 'a3b670eee484d97024a89e825953a0ad656b950a'
BEFORE = '626baacb24f6a004bfb984ee002b4f81a2b261af'
assert len(sys.argv) in (1, 3)
packet_path = Path(sys.argv[1]).resolve(strict=True) if len(sys.argv) == 3 else None
packet_sha = sys.argv[2] if len(sys.argv) == 3 else None

def sha(value):
    return hashlib.sha256(value).hexdigest()

def module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    value = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(value)
    return value

g = module('protection_scope_git', R / '.cache/p5-closure-20261123/checked_git_evidence.py')
c = module('protection_scope_commit', C / '_wf/codex-01a20b61/checked_commit.py')
assert g.git(R, 'rev-parse', 'HEAD') == BEFORE and not g.git(R, 'status', '--porcelain')
assert not g.git(R, 'diff', '--name-only', BASE, BEFORE, '--', '.', ':(exclude)docs/**')
core = R / '.cache/p5-workers/runtime-retirement-test-20261125/.cache/protection-job-scope-20261125'
if packet_path is not None:
    assert packet_path.parent == core.resolve() and sha(packet_path.read_bytes()) == packet_sha
target = 'src/trader/store/repos/paper.py'
old = (R / target).read_bytes()
raw = (core / 'paper.candidate.py').read_bytes()
patch = core / 'scope.patch'
assert old == (core / 'paper.original.py').read_bytes() == g.runner(['git', '-C', str(R), 'show', BASE + ':' + target]).stdout
assert sha(raw) == 'f01b7c7b29d003750f07ed773ce653f77e6f29fef674dfa6b1c032a3ba532a2d'
assert sha(patch.read_bytes()) == '5f1f6a8d441475ad1a40a6db8cc6775f4a5e593d50a8ac8a7249bb200b12ee66'

class StripAddedScope(ast.NodeTransformer):
    count = 0
    imports = 0

    def visit_ImportFrom(self, node):
        if node.module == 'trader_domain.financial_job_scope':
            assert [n.name for n in node.names] == ['financial_job_scope']
            self.imports += 1
            return None
        return node

    def visit_With(self, node):
        self.generic_visit(node)
        keep = []
        for item in node.items:
            exp = item.context_expr
            if isinstance(exp, ast.Call) and isinstance(exp.func, ast.Name) and exp.func.id == 'financial_job_scope':
                assert not exp.args and not exp.keywords and item.optional_vars is None
                self.count += 1
            else:
                keep.append(item)
        if not keep:
            return node.body
        node.items = keep
        return node

strip = StripAddedScope()
normalized = strip.visit(ast.parse(raw))
assert strip.count == 4 and strip.imports == 1
assert ast.dump(normalized) == ast.dump(ast.parse(old))
g.runner(['git', '-C', str(R), 'apply', '--check', str(patch)])
out = A / 'protection-job-scope-20261125'
out.mkdir(exist_ok=False)
if packet_path is not None:
    json.loads(packet_path.read_text())
(out / 'supporting-packet').mkdir()
# Preserve available immutable delivery files. The source ACK below is Root's
# complete byte/AST equation; an optional author narrative never blocks it.
for name in core.iterdir():
    if name.is_file() and name.suffix in ('.json', '.py', '.patch', '.txt'):
        (out / 'supporting-packet' / name.name).write_bytes(name.read_bytes())
row = dict(path=target, base_sha256=sha(old), sha256=sha(raw), patch_sha256=sha(patch.read_bytes()))
proof = dict(base=BASE, before=BEFORE, paths=[row], source_ACK='P5-PROTECTION-JOB-SCOPE-20261125', root_claim='Root01a20925/NAJI', phase_acceptance=False, runtime_after_actual_static_only=True, independent_review='PENDING_ACTUAL_SOURCE', packet_sha256=packet_sha, normalized_old_ast_identical=True, scope='four actual physical Writer callbacks, pure financial DATA only')
(out / 'source-ack-before-write.json').write_text(json.dumps(proof, indent=2) + '\n')
(out / 'before.py').write_bytes(old)
(out / 'candidate.py').write_bytes(raw)
(out / 'scope.patch').write_bytes(patch.read_bytes())
(R / target).write_bytes(raw)
g.runner(['git', '-C', str(R), 'apply', '--reverse', '--check', str(patch)])
msg = ('Source ACK P5-PROTECTION-JOB-SCOPE-20261125: adopted exact Core f01b7c7b/patch5f1f6a8d over a3b670ee in paper.py only. Four actual synchronous Writer callbacks now open the existing pure financial-data job scope: checkpoint read, delivery read, delivery receipt read, checkpoint publish. Reader budgets enter first; stripping only four scopes and one import yields the identical old full-file AST. All original checks, operations, I/O, read budgets, FULL/parent/currentness, replay and5s6s remain; no replay-authority cache or frame shared between jobs. Census/recheck already have outer job scopes and remain unchanged. Current static and same source review pending; original Fill x86/test3 diagnostics next. Primary a3b NEW4GREEN4/a8c78813 retained because these four callbacks are absent from that scenario; full affected scope remains tool-selected. Prior Fill x86/native RED remains until new actual outcomes. All18/wholeLinux/native/hardening/mutations/final integrated review/merge/release/deploy OPEN.')
replacements = {
    '- **P5-VERIFIED-SOURCE-UNION-': '- **P5-VERIFIED-SOURCE-UNION-20261125:** Layered exact source ends a3b plus current four pure-data protection callback scopes. Census/recheck outer scope preserved. Latest actual gates/results below.\n',
    '- **P5-PR216-CURRENT-MAIN-DOC-UNION-': '- **P5-PR216-CURRENT-MAIN-DOC-UNION-20261125:** Four protection Writer callback scopes adopted; current static/source review pending. Prior a3b boundedNEW4GREEN4 retained, protection RED until new outcomes. All final integration/acceptance/merge/release/deploy OPEN.\n',
    '- **Current P5 source:**': '- **Current P5 source:** ' + msg + '\n',
    '| Phase5 full closure |': '| Phase5 full closure | Root Codex01a20925 / NAJI | Four pure-data protection job scopes adopted, actual full static/source review and changed original Fill diagnostics next. Primary boundedGREEN4 retained; all18/final acceptance OPEN. |\n',
    '| P5-FILL-PROTECTION-20261124 |': '| P5-FILL-PROTECTION-20261124 | Root Codex01a20925 / NAJI | Existing pure financial scope now covers four actual Writer callbacks; real I/O/current/FULL/parent/read deadlines/5s6s unchanged. Current original x86/test3 outcomes pending. |\n',
    '| P5-RUNTIME-PROTECTION-RETIREMENT-CACHE |': '| P5-RUNTIME-PROTECTION-RETIREMENT-CACHE | Root Codex01a20925 / NAJI | Core immutable four-callback f01b7c7b/5f1f6a8d adopted; all former AST operations held. Author lease returned, Root owns current gates/runtime; no authority cache or redundant census frames. |\n',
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
p.write_text(p.read_text() + '\n\n### 2026-11-25 — Put pure-data reuse at the real protection Writer boundary\n\nThe checkpoint physical-read failures traversed repeated pure financial decoding without the existing job scope: observation/origin had it, four protection Writer callbacks did not. Add only the existing pure-data scope at each actual synchronous callback; preserve budget entry first and every original check, SQL operation, FULL/parent/currentness and deadline. Census/recheck already run under outer scopes, so adding a nested fresh frame there would discard reusable work. Verify actual callers and normalize away only the added scopes to prove the former complete AST unchanged; no authority cache, global nesting redesign or deadline increase.\n', newline='\n')
files = [target, 'docs/HANDOFF.md', 'docs/evidence/phase-5/report.md', 'docs/spec/mistakes-ledger.md']
assert set(g.git(R, 'diff', '--name-only').splitlines()) == set(files)
c.pipeline(R, 'fix: scope pure financial decoding to protection Writer jobs', files, 'HEAD:claude/p5-path-merge', g.runner, expected_head=BEFORE)
head = g.git(R, 'rev-parse', 'HEAD')
proof.update(head=head, clean=not bool(g.git(R, 'status', '--porcelain')))
(out / 'source-proof.json').write_text(json.dumps(proof, indent=2) + '\n')
p = A / 'current-v7.json'
value = json.loads(p.read_text())
value.update(p5_root_head=head, p5_current_root_code_head=head, p5_protection_job_scope_union=proof, p5_live_runtime_jobs=0, updated_utc=datetime.now(timezone.utc).isoformat(), next='Actual frozen full static plus same source review, then original Fill x86/native test3 diagnostics. Preserve unaffected primary GREEN4; all18OPEN.')
p.write_text(json.dumps(value, indent=2) + '\n')
(C / '.cache/p5-closure-20261123/adopt_protection_job_scope_20261125.py').write_bytes(Path(__file__).read_bytes())
print(json.dumps(dict(head=head, base=BASE, phase_acceptance=False)))
