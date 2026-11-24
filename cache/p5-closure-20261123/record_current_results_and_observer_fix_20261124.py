"""Record terminal evidence and repair only its diagnostic serialization."""
from datetime import datetime, timezone
from pathlib import Path
import ast
import hashlib
import importlib.util
import json

ROOT = Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO')
CANON = Path('C:/Users/NSDAA/CRYPTO')
HEAD = 'f3ce3f5745ca217412a2c58c6e9a9eb92570ee2e'
AREA = CANON / '.cache/integration/p5-continuity-20261124/current-terminal-results'

def module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    value = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(value)
    return value

guard = module('g', ROOT / '.cache/p5-closure-20261123/checked_git_evidence.py')
commit = module('c', CANON / '_wf/codex-01a20b61/checked_commit.py')
assert guard.git(ROOT, 'rev-parse', 'HEAD') == HEAD
assert not guard.git(ROOT, 'status', '--porcelain')
AREA.mkdir(parents=True, exist_ok=True)

diagnostic = CANON / '.cache/integration/p5-closure-20261123/fill-protection-20261124/DIAG-P5-TX2-CURRENT-f3ce3f-B'
summary = json.loads((diagnostic / 'terminal-summary.json').read_text(encoding='utf-8'))
assert summary['head'] == HEAD and summary['verdict'] == 'RED'
assert json.loads((diagnostic / 'cleanup.json').read_text())['removed']
assert json.loads((diagnostic / 'archive.json').read_text())['sha256'] == 'b33221f3d687dd234f0bb3ccd16c82f3eaf2e71502ec05e96ad23965825830cc'
for leg, digest in [('B', 'b6f98f7e62e2a23dcff0b44b74fe3cdfc3f9961b7e73fed14f915261329073a7'),
                    ('A', 'f96e79bb89ca4734f25f39ac942e29b2c29ba6eac8c474d1bac905e634afdca3')]:
    path = CANON / '.cache/integration/p5-continuity-20261124/h3-current-qualification' / ('P5-H3-CURRENT-5cec6b-' + leg)
    assert json.loads((path / 'cleanup.json').read_text())['removed']
    assert json.loads((path / 'archive.json').read_text())['sha256'] == digest

note = ('- **P5-CURRENT-TERMINAL-RESULTS-AND-OBSERVER-REPAIR-20261124:** Root sole observer writer. Exact5cec H3 three-file qualification is terminal GREEN B180/86.85s/archiveb6f98f7e and A180/86.30s/archivef96e79bb; clean unchanged, owned containers absent and both freezes removed. Product/H3 inputs are identical in assembled2a44/f3ce; these are bounded H3 scanner/context controls, not whole H3/native/mutation/phase acceptance. Full integrated static2a44 GREEN0 selects66B65A/archive3ca0; f3ce test-only delta fullstatic GREEN0/B1/Aempty/archive1eef. SAME integrated review exactf3ce CLOSED0/SHA4b07e8ee; F3private950 and F4actualpublicABI fixed. Current f3ce original-consumer diagnostic naturally terminated RED1/31.7s, clean/archiveb33221f3/ownedcleanup done: PROTECT_STOP reached real write and returned INDETERMINATE paper:committed_reply_lost, then verified cover-or-flat still owed. Exact3 jobs have start budgets2.369811/1.372155/.341076s under original5s, submit-to-worker all below1ms. Actual Work association/cause of lost reply/CPU/Writer duration remain UNKNOWN. Diagnostic final report additionally failed serializing its new private RetainedJob handle; this is an observer defect, never a product cause. Root fixes ONLY final private-handle removal and emits immutable captured metadata after the original place call has already raised (or original30s watchdog); no new Clock/SQL/query/task/body decode or original call/deadline/return/predicate change. Full static delta/SAME review then ONE bounded changed diagnostic; no product fix guessed, no native or phase acceptance.\n\n')

def paragraph(text, prefix, replacement):
    parts = text.splitlines(keepends=True)
    matches = [i for i, part in enumerate(parts) if part.startswith(prefix)]
    assert len(matches) == 1, (prefix, matches)
    parts[matches[0]] = replacement + '\n'
    return ''.join(parts)

checkpoint = ('Current checkpoint (2026-11-24): Phase5 OPEN; all18 exits unaccepted. Current assembled f3ce product/source equals2a44; full integrated static GREEN0 selects66B65A/archive3ca0, association-only delta GREEN0/B1/Aempty/archive1eef and SAME integrated source review CLOSED0/4b07e8ee. Earlier30b public-boundary/static95 failures are preserved and repaired by exactpublicR3f501/private950 plus public17 closure; no private Brain adoption. Exact H3 three-file current-context qualification5cec GREEN180 on both B and A (b6f98f7e/f96e79bb), inputs match current assembly; bounded scanner/context completion only. Current f3ce protection diagnostic RED: genuine PROTECT_STOP write returned INDETERMINATE/committed_reply_lost, then verified cover-or-flat remained owed. Final diagnostic serialization additionally failed on its private RetainedJob handle; original outcome preserved, naturally terminal clean/archiveb33221f3/ownedcleanup done. Immutable Work association/cause and CPU/Writer duration remain UNKNOWN; observer-only repair and one bounded changed diagnostic next. Normal accepted stop/genuine emergency/FULL-money, full current affected x86/router/container/hardening/mutations, final review/verified merge/release/deploy/delegated approval and all18 remain OPEN. No passed scope is replayed without changed inputs.')

hp = ROOT / 'docs/HANDOFF.md'
text = hp.read_text(encoding='utf-8')
assert '**P5-CURRENT-TERMINAL-RESULTS-AND-OBSERVER-REPAIR-20261124:' not in text
text = paragraph(text, '- **Current P5 source:**', '- **Current P5 source:** Exact assembled f3ce, product/src/scripts equal2a44; full static GREEN66B65A/3ca0 plus test-only delta GREENB1/Aempty/1eef and SAME integrated source review CLOSED0/4b07. H3 current-context threefiles B180+A180 GREEN/b6f9+f96e/clean ownedcleanup. Current protection diagnostic naturally RED/31.7s/b332: real PROTECT_STOP returns INDETERMINATE committed_reply_lost, cover-or-flat remains owed. Separate observer JSON failure on private handle is being repaired; work association/cause/CPU/Writer duration still UNKNOWN. No Root job active, no native. Root sole observer writer; one bounded changed diagnostic after static/review. Normalcover/emergency/FULL-money/currentcohort/fullaffected/native/container/hardening/mutations/verifiedmerge/release/deploy/all18OPEN. DedicatedP5test3/P6test/P7test2 unchanged.')
text = paragraph(text, '- **P5-CURRENT-INTEGRATED-FULL-PG-GREEN-20261124:', '- **P5-CURRENT-INTEGRATED-FULL-PG-GREEN-20261124:** Actualclean detached2a44 fullsharedpreGate vsoriginalee057 GREEN0; B66/A65/archive3ca0, sourceunchanged/ownedfreeze removed. F3private950/F4actualpublicABI closed; SAME integrated review now CLOSED0 exactf3ce/4b07. Test-only f3ce delta fullstaticGREENB1/Aempty/1eef. H3 three-file currentcontext B180+A180 qualified on byte-equivalent5cec. Whole affected runtime/native/mutation/phase acceptance remain OPEN; do not dispatch known-unresolved protection consumer inside fullB66 before measured repair.')
text = paragraph(text, '- **P5-H3-CONTEXTUAL-SCANNER-UNION-20261124:', '- **P5-H3-CONTEXTUAL-SCANNER-UNION-20261124:** Final2a6e/file2575 and authorizedschema13 fixture adopted5cec;112oldassertions held. Actual current-context exactthree H3 files qualified B180/86.85s/b6f98f7e and A180/86.30s/f96e79bb, unchanged/ownedcleanup. SAME integrated source review CLOSED0 includes final scanner/current seams. Product/H3 inputs equal2a44/f3ce. Bounded H3 component complete; full native/UID/containment/mutation/wholephase gates remain OPEN.')
rows = {
'P5-H3-NONCONSTRUCTOR-SCANNER-20261124': '| P5-H3-NONCONSTRUCTOR-SCANNER-20261124 | Root Codex01a20925 / win-naji | BOUNDED COMPONENT COMPLETE: final2a6e/file2575+schema13 on5cec actual official B180+A180 GREEN/b6f9+f96e, clean/ownedcleanup; all112oldassertions held, SAME reviewC0f3. Product/H3 byte-equivalent currentassembly. No native/fullH3/mutation/phasecredit. |',
'P5-FILL-PROTECTION-20261124': '| P5-FILL-PROTECTION-20261124 | Root Codex01a20925 / win-naji | Currentf3ce diagnostic RED/31.7s/b332/clean/ownedcleanup: real PROTECT_STOP write INDETERMINATE committed_reply_lost, cover-or-flat owed. FinalobserverRetainedJob JSON error also measured, observer-only fix now; work association/CPU/Writercost/cause UNKNOWN. One bounded changed diagnostic after static/SAME review. All normalcover/emergency/FULLmoney/fullaffected/native/phasegates OPEN. |',
'P5-BOUNDED-P6-PREREQUISITES-19-20261124': '| P5-BOUNDED-P6-PREREQUISITES-19-20261124 | Root Codex01a20925 / win-naji | Source closure COMPLETE:18exact590+approvedR3f501/private950; public17 closure supplies real ABI/dependencies. Earlier30bRED95/9/F3F4 preserved. Actualintegrated2a44 fullstaticGREEN66B65A and SAMEf3ceC0 close source defects; runtime/native/phase qualification OPEN. |',
'P5-PUBLIC-CLOSURE-V3-20261124': '| P5-PUBLIC-CLOSURE-V3-20261124 | Root Codex01a20925 / win-naji | SOURCE INTEGRATED4a92/0ae,40exactownerSHA/36changes/FakeHub3only, privateBrainheld. Current2a44 fullstaticGREEN66B65A/3ca0 and SAMEf3ceC0 close dependency/source review. Full affected runtime/native/phase acceptance OPEN. |',
}
lines = text.splitlines(keepends=True)
for key, value in rows.items():
    ids = [i for i, line in enumerate(lines) if line.startswith('| ' + key + ' |')]
    assert len(ids) == 1
    lines[ids[0]] = value + '\n'
text = ''.join(lines).replace('# HANDOFF: current work\n\n', '# HANDOFF: current work\n\n' + note, 1)
rp = ROOT / 'docs/evidence/phase-5/report.md'
report_text = paragraph(rp.read_text(encoding='utf-8'), 'Current checkpoint (2026-11-24):', checkpoint)

test = ROOT / 'tests/unit/service/test_native_paper_fill_protection.py'
old = test.read_text(encoding='utf-8')
assert hashlib.sha256(test.read_bytes()).hexdigest() == 'f387d2f3372cc8db8db6b6cc2f853e1be2ee886893dc09a626fe75c04cfde212'
new = old.replace('if reason == "first_place_functional_watchdog":', 'if reason in {"first_place_functional_watchdog", "original_place_exception"}:', 1)
new = new.replace('"work_argument_present": job["work_argument_present"],', '"observation_boundary": reason,\n                "work_argument_present": job["work_argument_present"],', 1)
new = new.replace('            row.pop("_budget_current")\n', '            row.pop("_budget_current")\n            row.pop("_budget_target")\n', 1)
assert new != old
old_ast, new_ast = ast.parse(old), ast.parse(new)
old_defs = {n.name: ast.dump(n, include_attributes=False) for n in old_ast.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))}
new_defs = {n.name: ast.dump(n, include_attributes=False) for n in new_ast.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))}
changed = sorted(name for name in old_defs if old_defs[name] != new_defs[name])
assert changed == ['_partial_budget_snapshot', 'protection_cause'], changed
hp.write_text(text, encoding='utf-8', newline='\n')
rp.write_text(report_text, encoding='utf-8', newline='\n')
test.write_text(new, encoding='utf-8', newline='\n')

lp = ROOT / 'docs/spec/mistakes-ledger.md'
ledger = lp.read_text(encoding='utf-8')
title = '### 2026-11-24 Diagnostic runtime handles must leave the final JSON report'
assert title not in ledger
ledger += ('\n\n' + title + '\n\nThe f3ce diagnostic added a private _budget_target RetainedJob handle for its bounded live callback but omitted removing it from the final report. Actual Linux execution preserved the original protection failure and then raised TypeError during report serialization (archiveb33221f3); zero product behavior was changed, but the complete first-cause report was lost. Root removes exactly that private handle beside the already removed private budget-current field, and includes already captured immutable Work metadata once the original place call has raised, as well as at the original30s watchdog. Original early-error metadata omission had left actual operation labels unknown when the call ended before the watchdog. Cost: one diagnostic report error on an already failing consumer; original product failure/raw logs preserved. The existing final json.dumps is the automated refusal guard; keep it strict, do not use default=str for live objects or claim phase evidence from a broken observer. All calls, real clocks/deadlines, worker counts, money predicates and assertions remain unchanged.\n')
lp.write_text(ledger, encoding='utf-8', newline='\n')

commit.pipeline(ROOT, 'test: preserve complete protection diagnostic after terminal failure',
                ['tests/unit/service/test_native_paper_fill_protection.py', 'docs/HANDOFF.md', 'docs/evidence/phase-5/report.md', 'docs/spec/mistakes-ledger.md'],
                'HEAD:claude/p5-path-merge', guard.runner, expected_head=HEAD)
result = {'head': guard.git(ROOT, 'rev-parse', 'HEAD'), 'previous': HEAD,
          'changed_definitions': changed, 'test_sha256': hashlib.sha256(test.read_bytes()).hexdigest(),
          'utc': datetime.now(timezone.utc).isoformat(), 'phase_acceptance': False}
(AREA / 'observer-source-result.json').write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')
print(json.dumps(result))
