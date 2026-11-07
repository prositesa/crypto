from pathlib import Path
import ast
import hashlib
import json
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/p5-native-reconciliation-runtime'
Q = R / '.cache/p6-full-closure/native-execution-prerequisites-20261107/native-position-absence-preflight-v1/physical-pass-publisher-v1'
source = 'src/trader/store/repos/execution.py'
test = 'tests/unit/execution/test_position_absence_cut.py'
old_source = subprocess.check_output(['git', 'show', 'd860cee9039e32b51dd9cdee601582b2a1ddb92d:' + source], cwd=W)
assert (W / source).read_bytes() == old_source
old_ownership = subprocess.check_output(['git', 'show', 'd860cee9039e32b51dd9cdee601582b2a1ddb92d:tests/unit/execution/test_ownership_supplier.py'], cwd=W)
assert (W / 'tests/unit/execution/test_ownership_supplier.py').read_bytes() == old_ownership
parsed = ast.parse((W / test).read_text(encoding='utf-8'))
selected = [node for node in parsed.body if isinstance(node, ast.FunctionDef) and node.name.startswith('test_')]
assert len(selected) == 3
for node in selected:
    for decorator in node.decorator_list:
        if isinstance(decorator, ast.Call) and isinstance(decorator.func, ast.Attribute) and decorator.func.attr == 'parametrize':
            assert 'request' not in [x.strip() for x in ast.literal_eval(decorator.args[0]).split(',')]
            assert isinstance(decorator.args[1], ast.List)
selectors = [test + '::' + node.name for node in selected]
p = W / 'docs/HANDOFF.md'
old = p.read_bytes()
lines = old.decode('utf-8').splitlines()
indices = [i for i, line in enumerate(lines) if line.startswith('SOURCE_WIP / NATIVE_UNRUN. recon_takeover successor')]
assert len(indices) == 1
claim = lines[indices[0]]
remove = 'Under measured-cause law author6-node ORIGINAL Store/owned corrected-clock causal control FIRST; test nativeUNRUN whileFexclusive, original product fence UNCHANGED until actual permitted before/after cause evidence; mapper proof not substituted.'
add = 'Test-only original-source causal checkpoint now authored FIRST: NEW whole test_position_absence_cut.py6 nodes, real owned clock probe/RepositoryClock offsets plus actual fully-qualified original Store FULL/adjacent proof+effect/fullmarker/history. Strict bool/negative/overflow/maxCount controls retain explicit DATA/no Source grant. Ruff/check/format/strictmypy1 GREEN; selectors/param names ASTqualified. ALL6 nativeUNRUN duringFexclusive; execution.py and original ownership_supplier.py bytes EXACTd860. No production fence edit or measured/fix-readiness claim until actual permitted before/after causal result; mapper proof not substituted. ABSENCE_CAUSAL_PREPARED.json records exact hashes/source/test selectors.'
assert claim.count(remove) == 1
claim = claim.replace(remove, add)
lines[indices[0]] = claim
indices = [i for i, line in enumerate(lines) if line.startswith('| E13/E17 native reconciliation runtime |')]
assert len(indices) == 1
lines[indices[0]] = '| E13/E17 native reconciliation runtime | recon_takeover successor / Root01a187fc / win-naji | ' + claim + ' |'
assert p.read_bytes() == old
p.write_text('\n'.join(lines) + '\n', encoding='utf-8', newline='\n')
for command in [['git', 'diff', '--check'], ['git', 'add', '--', test, 'docs/HANDOFF.md'], ['git', 'commit', '-m', 'test(recon): prepare original absence cut causal control before fence change']]:
    subprocess.run(command, cwd=W, check=True)
head = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=W, text=True).strip()
proof = {'status': 'TEST_SOURCE_ONLY/NATIVE6UNRUN/PRODUCT_UNCHANGED', 'head': head, 'owner': '/root/recon_takeover', 'original_store_consumer': 'trader.store.repos.execution.IntentRepository.position_absence_pending', 'original_source_unchanged': hashlib.sha256(old_source).hexdigest(), 'test': test, 'test_sha256': hashlib.sha256((W / test).read_bytes()).hexdigest(), 'selectors': selectors, 'nodes_unrun': 6, 'causal_requirement': 'actual original owned clock source probe and RepositoryClock captures exact corrected cut passed to original Store consumer; fixture server/proof remain DATA', 'before_after_evidence': 'NONE/UNRUN, no measured cause/runtime fix claimed', 'statics': 'ruff/check/format/strictmypy1 exit0; exact original execution and ownership_supplier bytes; selectors/reserved names ASTqualified', 'fence_change': 'NOT APPLIED; must wait actual permitted original-source causal result, never reuse mapper evidence', 'gate': 'default query head d860 exactclean PRE_GATE RED outside owned files retained; no native until Root/Claude explicit release'}
(Q / 'ABSENCE_CAUSAL_PREPARED.json').write_text(json.dumps(proof, indent=2) + '\n', encoding='utf-8')
print(head)
