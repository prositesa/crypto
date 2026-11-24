from pathlib import Path
import ast
import hashlib
import importlib.util
import json

ROOT = Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO')
CANON = Path('C:/Users/NSDAA/CRYPTO')
OUT = CANON / '.cache/integration/p5-continuity-20261124/functional-submit-action-budget-20261125'
def module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    value = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(value)
    return value
g = module('action_budget_git', ROOT / '.cache/p5-closure-20261123/checked_git_evidence.py')
c = module('action_budget_commit', CANON / '_wf/codex-01a20b61/checked_commit.py')
head = g.git(ROOT, 'rev-parse', 'HEAD')
assert head == '98673742a5146a56652ca9aacc2b94fd2eaf65da'
assert not g.git(ROOT, 'status', '--porcelain')
OUT.mkdir(exist_ok=False)
path = ROOT / 'tests/unit/service/test_native_paper_market_refresh.py'
before = path.read_bytes()
old = before.decode('utf-8')
needle = '        latest: dict[str, object] = {}\n'
assert old.count(needle) == 1
new = old.replace(needle, '        deadline = _deadline(actual)\n' + needle, 1)
assert new.replace('        deadline = _deadline(actual)\n' + needle, needle, 1) == old
old_ast, new_ast = ast.parse(old), ast.parse(new)
a = next(node for node in old_ast.body if isinstance(node, ast.AsyncFunctionDef) and node.name == '_actual_primary')
b = next(node for node in new_ast.body if isinstance(node, ast.AsyncFunctionDef) and node.name == '_actual_primary')
assert isinstance(a.body[0], ast.AsyncWith) and isinstance(b.body[0], ast.AsyncWith)
body = list(b.body[0].body)
indices = [i for i, node in enumerate(body) if ast.unparse(node) == 'deadline = _deadline(actual)']
assert len(indices) == 1
body.pop(indices[0])
assert [ast.dump(node, include_attributes=False) for node in a.body[0].body] == [ast.dump(node, include_attributes=False) for node in body]
proof = {'base':head, 'scope':'one functional deadline at separate submit-action boundary', 'path':str(path.relative_to(ROOT)), 'before_sha256':hashlib.sha256(before).hexdigest(), 'after_sha256':hashlib.sha256(new.encode()).hexdigest(), 'exact_inverse_holds':True, 'all_old_statements_and_assertions_ast_held':True, 'production_source_changed':False, 'real5s6s_or_approval_expiry_changed':False, 'startup_sync_session':52933, 'startup_sync_terminal_exit':1, 'startup_sync_result':'LOCK_HELD_NO_OVERRIDE'}
(OUT / 'fixture-before.py').write_bytes(before)
(OUT / 'fixture-after.py').write_text(new, encoding='utf-8', newline='\n')
(OUT / 'source-proof.json').write_text(json.dumps(proof, indent=2) + '\n', encoding='utf-8')
assert path.read_bytes() == before
path.write_text(new, encoding='utf-8', newline='\n')
note = ('- **P5-FUNCTIONAL-SUBMIT-ACTION-BUDGET-20261125:** Root applied ONLY one existing '
    'FUNCTIONAL_JOURNAL_WAIT deadline capture in market_refresh._actual_primary at the '
    'separate submit action after settingsREADY. Actual native02 PY_RETURN showed original '
    'plans.inputs return250 with now6.931147773s past the shared30s caller deadline. Actual '
    'production NativePaperExecution._prepare_settings and _submit are separate request actions; '
    'the fixture had incorrectly shared preparation budget with submit. Every old call/assertion '
    'and intent/approval/reservation expiry remains; no renewal inside an action and real '
    'product5s6s unchanged. Claim was committed98673742 and normal sync52933 terminalLOCK_HELD '
    'preceded source edit. Carrier now contains exact e9 product/functional fixture plus '
    'fill observer exact02. Error case actualGREEN1/7a04 and real reuse/race3PASS reused. '
    'Next one combined full static/SAME context review and changed original consumer x86/'
    'test3+load; all18/full gates/mutations/final merge/release/deploy remainOPEN.\n\n')
path = ROOT / 'docs/HANDOFF.md'
raw = path.read_bytes()
text = raw.decode('utf-8')
assert '**P5-FUNCTIONAL-SUBMIT-ACTION-BUDGET-' not in text
text = text.replace('# HANDOFF: current work\n\n', '# HANDOFF: current work\n\n' + note, 1)
text = text.replace('Current source reuse candidate0959 is still outside this carrier.', 'Product0959/e9 functional fixture and02 observer are now ordinarily integrated; final runtime acceptance remains open.')
rows = text.splitlines(keepends=True)
for i, row in enumerate(rows):
    if row.startswith('| Phase5 full closure |'):
        rows[i] = '| Phase5 full closure | Root Codex01a20925 / win-naji | DraftPR216 current joined product0959/e9 functional fixture plus02 observer. Error case GREEN1/7a04 and three real reuse/race controls PASS. Source02 original x86/native remainREDd4f7/0576; native shared functional30s expired6.931s before planning. One separate-submit functional deadline capture applied with exact old-statement inverse; current combined static/review/changed x86/test3+load next. All18/whole gates/mutations/verified merge/release/deploy OPEN. |\n'
    elif row.startswith('| P5-FILL-PROTECTION-20261124 |'):
        rows[i] = '| P5-FILL-PROTECTION-20261124 | Root Codex01a20925 / win-naji | Product0959/e9+observer02 joined; error case GREEN1/7a04 and reuse/race3PASS. Native original plan guard proved shared functional budget expired6.931s; separate submit boundary gets its own unchanged FJW30, all old calls/assertions/real5s6s intact. Combined static/SAME context review then one changed original consumer x86/test3+load; real protection still owed/all18 OPEN. |\n'
path.write_text(''.join(rows), encoding='utf-8', newline='\n')
path = ROOT / 'docs/evidence/phase-5/report.md'
rows = path.read_text(encoding='utf-8').splitlines(keepends=True)
indices = [i for i, row in enumerate(rows) if row.startswith('Current checkpoint (2026-11-24):')]
assert len(indices) == 1
rows[indices[0]] = ('Current checkpoint (2026-11-24): Phase5 OPEN; all18 exits unaccepted. DraftPR216 now '
    'contains exact product0959/final error fixturee9 and observer02 union. Independent source '
    'C0fc2/d413 and direct fixtured643 plus bounded static108ab69f/3fec8cc6/361cd630 held; '
    'actual genuine reuse/foreigncommit/rollback3PASS reused and changed error custody/cleanup '
    'caseGREEN1/15.66s/archive7a04fe3f verified clean/owned cleanup. Source02 original consumer '
    'stillRED x8630.21s/d4f7df09 and native81.40s/05762421 with18 actual load samples/clean '
    'owned cleanup. Native actual plans.inputs return250 proves now6.931147773s beyond shared '
    'functional30s deadline; no aged market fact inferred. Fixture now captures one fresh '
    'existing FJW budget at separate submit action, matching production request boundaries; '
    'all old statements/assertions and real5s6s/expiry/race/money protections held. Current '
    'combined full static/context review and changed x86/test3 consumer pending; original '
    'protection remains owed. Whole Linux/native/container/hardening/mutations/final review/'
    'verified merge/release/deployment and all18 remain OPEN.\n')
path.write_text(''.join(rows), encoding='utf-8', newline='\n')
path = ROOT / 'docs/spec/mistakes-ledger.md'
raw = path.read_bytes()
entry = ('\n\n### P5-FUNCTIONAL-SUBMIT-ACTION-BUDGET-20261125\n\n'
    'Actual native return tracing showed the first plan refusal at the unchanged deadline guard: '
    'now was6.931147773s beyond its caller deadline. The fixture incorrectly carried one30s '
    'functional budget across production-equivalent prepare_settings and separate submit actions. '
    'Capture the unchanged FUNCTIONAL_JOURNAL_WAIT budget once at the separate action boundary; '
    'never renew inside an action or change intent/approval/reservation expiry or product5s6s. '
    'An exact inverse and AST proof retain every original statement/assertion. Original RED '
    'archivesd4f7df09/05762421 and return/cost/load evidence stay preserved.\n\n'
    'A cache preparation call also used the restricted execution profile for canonical evidence '
    'writes, then attempted its dependent preparation after refusal; no test/runtime started. '
    'Preserve those refusals and use checked_configure_prepare.py, which mechanically stops '
    'after a failed builder before dispatching frozen preparation. Use the approved execution '
    'context for canonical writes and never change ACLs or infer absent data from a refusal.\n')
assert '### P5-FUNCTIONAL-SUBMIT-ACTION-BUDGET-20261125' not in raw.decode('utf-8')
path.write_bytes(raw + entry.encode())
files = ['tests/unit/service/test_native_paper_market_refresh.py', 'docs/HANDOFF.md', 'docs/evidence/phase-5/report.md', 'docs/spec/mistakes-ledger.md']
c.pipeline(ROOT, 'test: give separate PAPER submit its own functional request budget', files, 'HEAD:claude/p5-path-merge', g.runner, expected_head=head)
new_head = g.git(ROOT, 'rev-parse', 'HEAD')
assert g.git(ROOT, 'diff', '--name-only', head, new_head, '--', '.', ':(exclude)docs/**').splitlines() == ['tests/unit/service/test_native_paper_market_refresh.py']
proof['head'] = new_head
(OUT / 'source-proof.json').write_text(json.dumps(proof, indent=2) + '\n', encoding='utf-8')
print(json.dumps({'head':new_head, 'one_functional_action_budget':True, 'all_old_statements_held':True, 'phase_acceptance':False}))
