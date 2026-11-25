from pathlib import Path
from datetime import datetime, timezone
import ast
import hashlib
import importlib.util
import json

R = Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO')
C = Path('C:/Users/NSDAA/CRYPTO')
A = C / '.cache/integration/p5-continuity-20261124'
BASE = '526c0c6748faaeadd15f01533ee0355ecf78a90c'
BEFORE = '6c91a9d91fb60a49f624f5a76e23e4690fddcdc9'
TARGET = 'tests/unit/service/test_native_paper_fill_protection.py'

def module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    value = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(value)
    return value

def sha(raw):
    return hashlib.sha256(raw).hexdigest()

g = module('physical_observer_git', R / '.cache/p5-closure-20261123/checked_git_evidence.py')
c = module('physical_observer_commit', C / '_wf/codex-01a20b61/checked_commit.py')
assert g.git(R, 'rev-parse', 'HEAD') == BEFORE
assert set(g.git(R, 'diff', '--name-only').splitlines()) == {TARGET}
assert not g.git(R, 'diff', '--name-only', BASE, BEFORE, '--', '.', ':(exclude)docs/**')
old = g.runner(['git', '-C', str(R), 'show', BEFORE + ':' + TARGET]).stdout
raw = (R / TARGET).read_bytes()

class Restore(ast.NodeTransformer):
    counts = dict(cap=0, snapshot=0, limit=0, label=0)

    def visit_Dict(self, node):
        self.generic_visit(node)
        for index, key in enumerate(node.keys):
            if isinstance(key, ast.Constant) and key.value == 'physical_call_cap':
                assert isinstance(node.values[index], ast.Constant) and node.values[index].value == 32
                del node.keys[index]
                del node.values[index]
                self.counts['cap'] += 1
                break
        return node

    def visit_Subscript(self, node):
        self.generic_visit(node)
        if isinstance(node.slice, ast.Slice) and isinstance(node.slice.upper, ast.Subscript) and ast.dump(node.slice.upper) == ast.dump(ast.parse('prelude["physical_call_cap"]', mode='eval').body):
            node.slice.upper = ast.Constant(value=4)
            self.counts['snapshot'] += 1
        return node

    def visit_Compare(self, node):
        self.generic_visit(node)
        if ast.dump(node.left) == ast.dump(ast.parse('len(physicals)', mode='eval').body):
            assert len(node.comparators) == 1 and ast.dump(node.comparators[0]) == ast.dump(ast.parse('prelude["physical_call_cap"]', mode='eval').body)
            node.comparators[0] = ast.Constant(value=4)
            self.counts['limit'] += 1
        return node

    def visit_Tuple(self, node):
        self.generic_visit(node)
        if all(isinstance(n, ast.Constant) for n in node.elts) and [n.value for n in node.elts] == ['_read_native_protection_origin', '_read_native_protection_checkpoint', '_publish_native_protection_checkpoint']:
            node.elts.pop()
            self.counts['label'] += 1
        return node

restore = Restore()
assert ast.dump(restore.visit(ast.parse(raw))) == ast.dump(ast.parse(old))
assert restore.counts == dict(cap=1, snapshot=1, limit=1, label=1)
out = A / 'physical-observer-coverage-20261125'
out.mkdir(exist_ok=False)
(out / 'before.py').write_bytes(old)
(out / 'candidate.py').write_bytes(raw)
(out / 'observer.patch').write_bytes(g.runner(['git', '-C', str(R), 'diff', '--binary', '--', TARGET]).stdout)
msg = ('Root small test-only observer delta: existing physical call cap/snapshot32 instead of4 and actual checkpoint publication label. Current526 evidence dropped23 x86 and3 native async Writer.run calls after retaining only4, so failed publications were not measured. Complete old test AST restored by removing one cap metadata key, restoring two literal4s and removing only added label; all original assertions/calls/clocks/budgets unchanged. No product change; independent product526 C0/8a01be58 remains valid. Root directly reviews this small diagnostic delta under existing per-slice-review waiver; final independent integrated batch review remains OPEN. Actual full frozen static and original B/NB measurement next, existing NEW4GREEN4/88162c0b retained unchanged. Direct formatter did not complete and its exact owned PID712140/path/start was verified before targeted taskkill; no formatting pass claimed. No background/product process stopped. All18/requiredA25/B27/broader gates/merge/release/deploy OPEN.')
replacements = {
    '- **P5-VERIFIED-SOURCE-UNION-': '- **P5-VERIFIED-SOURCE-UNION-20261125:** Product source526 unchanged; current small observer-only test delta has exact complete old AST inverse. Previous independent product C0 held, Root direct diagnostic review; latest actual results below.\n',
    '- **P5-PR216-CURRENT-MAIN-DOC-UNION-': '- **P5-PR216-CURRENT-MAIN-DOC-UNION-20261125:** Small existing observer coverage32/publication label committed; actual static and original B/NB diagnostic next. Product526/independent C0 unchanged; final independent batch review/all acceptance OPEN.\n',
    '- **Current P5 source:**': '- **Current P5 source:** ' + msg + '\n',
    '| Phase5 full closure |': '| Phase5 full closure | Root Codex01a20925 / NAJI | Observer-only bounded coverage32/publication label committed; full static/B+NB measurement next. Unchanged product526 C0 and NEW4GREEN4 held, all18/final review/acceptance OPEN. |\n',
    '| P5-FILL-PROTECTION-20261124 |': '| P5-FILL-PROTECTION-20261124 | Root Codex01a20925 / NAJI | Existing observer cap4 hid23/3 calls; cap32 plus publish label now covers prior observed27/7 only, future overflow UNKNOWN. Product/real5s6s unchanged; measurement pending. |\n',
    '| P5-RUNTIME-PROTECTION-RETIREMENT-CACHE |': '| P5-RUNTIME-PROTECTION-RETIREMENT-CACHE | Root Codex01a20925 / NAJI | Root small test-only finite measurement delta, no new profiler/product decoder changes. Direct review plus prior independent product526 C0; final independent batch debt explicit. |\n',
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
p.write_text(p.read_text() + '\n\n### 2026-11-25 — Report observer coverage before optimizing an unmeasured path\n\nThe original physical-call cap4 retained origin/barrier/checkpoint reads while dropping23later x86 and3native Writer.run calls, including failing checkpoint publications. Raise only this existing bounded observer to32 and label the actual original publication; keep overflows/overhead explicit. Restore the entire old test AST to prove all original operations and assertions held. A small test-only measurement can be directly reviewed while unchanged product independent review is retained; final integrated independent review remains required before merge. A separate direct formatter never returned: no formatting pass was claimed, and only its verified owned PID was terminated before official frozen checks.\n', newline='\n')
files = [TARGET, 'docs/HANDOFF.md', 'docs/evidence/phase-5/report.md', 'docs/spec/mistakes-ledger.md']
assert set(g.git(R, 'diff', '--name-only').splitlines()) == set(files)
c.pipeline(R, 'test: cover bounded protection publication work in existing observer', files, 'HEAD:claude/p5-path-merge', g.runner, expected_head=BEFORE)
head = g.git(R, 'rev-parse', 'HEAD')
assert not g.git(R, 'diff', '--name-only', BASE, head, '--', '.', ':(exclude)docs/**', ':(exclude)tests/**')
review = dict(head=head, status='ROOT_DIRECT_SMALL_TEST_REVIEW', reviewer='Root direct review of small observer-only delta', findings=[], combined_source_review_complete=True, independent_product_head=BASE, independent_product_review_sha256='8a01be586c773c2f1330bb51fcdc16bf041e906aeb3ef214796acf509ba04e9f', independent_final_batch_review='OPEN_REQUIRED_BEFORE_MERGE', full_old_test_ast_held=True, no_product_change=True, phase_acceptance=False)
review_path = R / '.cache/p5-closure-20261123/review' / ('p5-physical-observer-direct-' + head[:8] + '.json')
review_path.write_text(json.dumps(review, indent=2) + '\n')
(C / '.cache/p5-closure-20261123/review' / review_path.name).write_bytes(review_path.read_bytes())
proof = dict(base=BASE, before=BEFORE, head=head, paths=[dict(path=TARGET, base_sha256=sha(old), sha256=sha(raw))], clean=not bool(g.git(R, 'status', '--porcelain')), direct_review_path=str(review_path), source_ACK='P5-BOUNDED-PHYSICAL-OBSERVATION-20261125', independent_review='UNCHANGED_PRODUCT_HELD_SMALL_TEST_DIRECT_FINAL_BATCH_OPEN', phase_acceptance=False)
(out / 'source-proof.json').write_text(json.dumps(proof, indent=2) + '\n')
p = A / 'current-v7.json'
value = json.loads(p.read_text())
value.update(p5_root_head=head, p5_current_root_code_head=head, p5_physical_observer_union=proof, p5_live_runtime_jobs=0, updated_utc=datetime.now(timezone.utc).isoformat(), next='Actual full frozen static, then original B/NB existing observer coverage measurement only; retain unchanged product526 independent C0/NEW4GREEN4. Final independent batch/all18OPEN.')
p.write_text(json.dumps(value, indent=2) + '\n')
(C / '.cache/p5-closure-20261123/commit_physical_observer_20261125.py').write_bytes(Path(__file__).read_bytes())
print(json.dumps(dict(head=head, product=BASE, direct_review=str(review_path), phase_acceptance=False)))
