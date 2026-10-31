from pathlib import Path
import ast
import hashlib
import json
import subprocess

ROOT = Path('C:/Users/NSDAA/CRYPTO')
WORK = Path('C:/Users/NSDAA/.codex/worktrees/p6-status-intent/CRYPTO')
BASE = ROOT / '.cache/p6-full-closure/r12-codex-completion-preflight-20261031/status-contract-v1/core-transport-preflight-v1/runtime-source-v1/affected-old-inputs-v1'
FILE = 'tests/unit/service/test_brain_account_status.py'


def git(*args):
    return subprocess.check_output(['git', *args], cwd=WORK, encoding='utf-8').strip()


old_tree = ast.parse((BASE / 'before' / FILE).read_text(encoding='utf-8'))
current_tree = ast.parse((WORK / FILE).read_text(encoding='utf-8'))
names = ['test_real_current_verifying_publishes_fresh_status_intent', 'test_missing_consumer_and_direct_done_ok_never_claim_completion']
proof = []
for name in names:
    old = next(n for n in old_tree.body if isinstance(n, ast.FunctionDef) and n.name == name)
    current = next(n for n in current_tree.body if isinstance(n, ast.FunctionDef) and n.name == name)
    literal = ast.dump(old, include_attributes=False)
    assert literal == ast.dump(current, include_attributes=False), name
    predicates = [n for n in ast.walk(old) if isinstance(n, ast.Assert) and isinstance(n.test, ast.Call) and isinstance(n.test.func, ast.Name) and n.test.func.id == 'all' and 'LinkVerb.ACCOUNT_CHECK' in ast.unparse(n)]
    assert len(predicates) == 1
    proof.append({'selector': FILE + '::' + name, 'before_AST_sha256': hashlib.sha256(literal.encode('utf-8')).hexdigest(), 'old_assertion': ast.unparse(predicates[0])})
target = BASE / 'AMENDMENT-1-boundary-selectors.json'
assert not target.exists()
target.write_text(json.dumps({
    'state': 'ROOT_EFFECTIVE_SCOPE_AMENDMENT_BEFORE_TWO_BOUNDARY_ASSERTION_EDITS',
    'owner': 'ROOT01a187fc / p6_helper_runtime same author / win-naji',
    'claim': '7933c5b0f5cb197ff33f88f37bcd49704ba5f82237a1d9fb5cadc395dce379b6',
    'base': git('rev-parse', 'HEAD'), 'effective_selectors': 'Original17 e39b plus one concrete newlyidentified current-verifying selector =18 functions; no extra file ownership.',
    'proof': proof,
    'correction': 'Original preflight put obsolete no-control assertion under duplicate-verifying name, but that function only checks preserved object/file/outbox identity. Its old assertions stay EXACT. Actual no-ACCOUNT_CHECK assertions occur only in the two proven functions above; one already leased and one newly included by this amendment.',
    'authorized_stronger_boundary': 'Replace ONLY each old all(noACCOUNT_CHECK) predicate by stronger exact closed5-field AccountCheckRequest count/correlation after actual publication: current-bound True => exactly1, unbound False =>0. The first function is boundTrue; the second keeps both original parameter payloads and directDONE_OK refusal/noReports/noCanary/VERIFYING assertions. Validate actualintent/session/op/account/context hash/version1 and one realoutbox frame; duplicate verifying still cannot remint or duplicate. No fake completion/queue removal/drain to hide an expected frame.',
    'held': 'All other old assertions/decorators/params/literal budgets/semantics retained. Same4testfiles+optionalhelper; allproduction/newtransport sourcepins unchanged. This is approved R12 contract5/14 integration changing previous intent-only component boundary, not an arbitrary product/test relaxation. No native/Docker/Git/HANDOFF by author. Preserve amendment/preflight mismatch explicit in READY/delta; finalmanualclassifier/SI925 not waived.'
}, indent=2) + '\n', encoding='utf-8')
pin = hashlib.sha256(target.read_bytes()).hexdigest()
assert not git('diff', '--cached', '--name-only')
assert not git('status', '--porcelain', 'docs/HANDOFF.md')
path = WORK / 'docs/HANDOFF.md'
original = path.read_bytes()
lines = original.decode('utf-8').splitlines()
prefix = '- **P6 R12 Core STATUS CURRENT'
at = [i for i, line in enumerate(lines) if line.startswith(prefix)]
assert len(at) == 1
old = 'Transitivecycle/pool files readonly.'
assert old in lines[at[0]]
lines[at[0]] = lines[at[0]].replace(old, 'AMENDMENT1 ' + pin[:12] + ' BEFOREedit corrects originalpreflightselector mismatch: duplicateverifying hasno obsoletepredicate/oldassertsheld; actualno-checkpredicates in leasedmissingconsumer andnewcurrentverifying requirestronger exact1bound/0unbound strict5 correlatedchecks. Effective18functions original17+1, samefiles/no newprodscope/params/budgets. Otheroldasserts held, finalmanualclassifier/SI925OPEN. Transitivecycle/pool files readonly.')
prefix = '| P6 R12 protected Core STATUS intent |'
at = [i for i, line in enumerate(lines) if line.startswith(prefix)]
assert len(at) == 1
lines[at[0]] = lines[at[0]][:-2] + ' Effectiveoldscope18(original17+1) AMENDMENT1 ' + pin[:12] + ' fixes twoexactstrictcheckboundaryselectors; duplicateidentityasserts held. |'
assert path.read_bytes() == original
path.write_text('\n'.join(lines) + '\n', encoding='utf-8', newline='\n')
for args in (['add', '--', 'docs/HANDOFF.md'], ['commit', '-m', 'docs(p6): correct exact affected STATUS boundary selectors'], ['push', 'origin', git('branch', '--show-current')]):
    subprocess.run(['git', *args], cwd=WORK, check=True)
print(json.dumps({'amendment_sha256': pin, 'head': git('rev-parse', 'HEAD')}))
