"""Independent bounded v2 source delta review; stdlib reads/AST only."""
import ast
import difflib
import hashlib
import json
from pathlib import Path

OUT = Path(__file__).resolve().parent
V1 = OUT.parent / 'combined-repair'
ROOT = OUT.parents[4]
WT = ROOT / '.claude/worktrees/codex-phase4-integration'


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def pin(path):
    return {'path': str(path), 'sha256': sha(path.read_bytes())}


def dump(text):
    return ast.dump(ast.parse(text), include_attributes=False)


author = OUT / 'review.json'
review = json.loads(author.read_bytes())
assert pin(author)['sha256'] == 'f6ff09f77c421887a8c3dc712571e3f3163f138fc5a389a2e2f0bc3d81dff10d'
v1_review = V1 / 'kr4-independent-review.json'
assert pin(v1_review)['sha256'] == 'c33d80f0b82ae2072906c285c929ca421e3e7f00017d45d89bbe0a0d17051856'
old_fragment = 'or not (request.conditional.reduce_only or request.conditional.whole)'
new_fragment = '''or (
                    not is_cancel_sentinel(request.conditional)
                    and not (request.conditional.reduce_only or request.conditional.whole)
                )'''
v1_rules = (V1 / 'rules.py').read_text()
v2_rules = (OUT / 'rules.py').read_text()
assert v1_rules.count(old_fragment) == 1
assert v1_rules.replace(old_fragment, new_fragment) == v2_rules
v1_nodes = ast.parse(v1_rules).body
v2_nodes = ast.parse(v2_rules).body
assert len(v1_nodes) == len(v2_nodes)
changed = []
for left, right in zip(v1_nodes, v2_nodes, strict=True):
    if ast.dump(left, include_attributes=False) != ast.dump(right, include_attributes=False):
        assert isinstance(left, ast.FunctionDef) and left.name == right.name == 'check'
        changed.append(left.name)
assert changed == ['check']

full_patch = ''
sources = {}
for name in ('money', 'accounting', 'cover', 'rules'):
    rel = f'src/trader_safebox/guard/{name}.py'
    before, v1, after = (WT / rel).read_bytes(), (V1 / f'{name}.py').read_bytes(), (OUT / f'{name}.py').read_bytes()
    info = review['changes'][rel]
    assert sha(before) == info['original_sha256']
    assert sha(v1) == info['v1_proposal_sha256']
    assert sha(after) == info['v2_proposal_sha256']
    if name != 'rules':
        assert v1 == after
    full_patch += ''.join(difflib.unified_diff(before.decode().splitlines(True), after.decode().splitlines(True), fromfile='a/' + rel, tofile='b/' + rel))
    sources[rel] = {'original': sha(before), 'v1': sha(v1), 'v2': sha(after)}
patch = OUT / 'combined-minimal-repair.patch'
assert full_patch == patch.read_text()
assert sha(patch.read_bytes()) == review['v2_patch_sha256']
assert sha((V1 / 'combined-minimal-repair.patch').read_bytes()) == '73ab0910e265451d9103ab487b0b2bff6d19a85812a23efd3ec463fb5824d763'
assert (OUT / 'helper-tests-after-red.py').read_bytes() == (V1 / 'helper-tests-after-red.py').read_bytes()
controls = V1 / 'cancel-sentinel-controls.py'
assert pin(controls)['sha256'] == '6e3bbf0af88ae76e9c9774db6528ab69caa2c955d0799769ceee9a390b8b294b'
receipt = {
    'status': 'INDEPENDENT_V2_SOURCE_DELTA_REVIEW_CLOSED_NO_ISSUES_RUNTIME_VALIDATION_PENDING',
    'issues': [],
    'author_review': pin(author),
    'original_independent_v1_review': pin(v1_review),
    'patch': pin(patch),
    'sources': sources,
    'changed_top_level_AST_vs_v1': changed,
    'exact_only_delta': {'old': old_fragment, 'new': new_fragment},
    'cancel_route_proof': [
        'Zero/None trigger is a cancel sentinel regardless of reduce_only/whole flags.',
        '_amend_effect excludes sentinels from the new nonreducing entry classification; loss of existing cover stays RISK_INCREASING via the existing _cover_change_effect.',
        'The new check predicate now excludes the same sentinel. With the risk-increasing effect, it selects unchanged _loosening_checks rather than _entry_checks/_g4_shape FORM.',
        '_loosening_checks removes the original target and does not append any sentinel. Existing authority, switches, Kraken, latches and G9 incremental headroom checks remain operative.',
        'Non-sentinel nonreducing/nonwhole conditional AMEND still uses entry checks; ordinary AMEND with conditional=None retains the original entry routing. Reducing/setting effects are unchanged.'
    ],
    'causal_controls': pin(controls),
    'control_forecast_only': 'Two existing-valid-fixture zero/None controls compare direct CANCEL and AMEND cancellation. Exact pre-risk1.2574, post-uncovered10.06 fit20/30/80. Original expectedPASS; v1 expectedFORM; v2 expectedPASS. No test execution claimed.',
    'inherited_review_not_repeated': 'V1 receipt covers the other eight fixes, exact Fraction/terminating-Decimal construction, unchanged monetary34 rounding/defaults/frozen property and original121 tests. Other three source bytes and every rules AST node except check are identical to reviewedv1.',
    'original_patch_preserved': True,
    'helper12_byte_exact': pin(OUT / 'helper-tests-after-red.py'),
    'runtime_requirement': 'Root first obtains original32 genuine assertion RED, then applies repaired sources and validates repaired cases/helper12/new sentinel controls; no original missing-helper import credited as RED. Root owns final sequencing and checks.',
    'tracked_source_writes': 0, 'project_imports': 0, 'tests_or_mutants_or_native_runs': 0, 'acceptance_credit': 0,
    'generator_sha256': sha(Path(__file__).read_bytes()),
}
target = OUT / 'kr4-independent-review.json'
with target.open('xb') as stream:
    stream.write((json.dumps(receipt, indent=2, sort_keys=True, ensure_ascii=True) + '\n').encode('ascii'))
print(json.dumps({'status': receipt['status'], 'receipt_sha256': sha(target.read_bytes()), 'rules_sha256': sources['src/trader_safebox/guard/rules.py']['v2']}))
