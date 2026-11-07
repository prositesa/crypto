from pathlib import Path
import ast
import hashlib
import json
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/p5-native-reported-positions'
Q = R / '.cache/p6-full-closure/native-execution-prerequisites-20261107/native-reported-position-pending-v1'
claim = json.loads((Q / 'CLAIM.json').read_text(encoding='utf-8'))
paths = ['src/trader/store/repos/recon_positions.py', 'tests/unit/store/test_native_recon_positions.py']
for path, digest in claim['input_pins'].items():
    assert hashlib.sha256((W / path).read_bytes()).hexdigest() == digest, path
assert hashlib.sha256((R / '.cache/p5-design/PLAN.md').read_bytes()).hexdigest() == 'a370c67987028d9a8b2e08a17c580e2bc5d9d95d45710ef2bfa88b895616f85d'
nodes = []
count = 0
for path in paths:
    tree = ast.parse((W / path).read_text(encoding='utf-8'))
    if path.startswith('tests/'):
        for node in tree.body:
            if isinstance(node, ast.FunctionDef) and node.name.startswith('test_'):
                cases = 1
                for d in node.decorator_list:
                    if isinstance(d, ast.Call) and isinstance(d.func, ast.Attribute) and d.func.attr == 'parametrize':
                        names = ast.literal_eval(d.args[0])
                        assert isinstance(names, str) and 'request' not in names.split(',')
                        assert isinstance(d.args[1], (ast.List, ast.Tuple))
                        cases *= len(d.args[1].elts)
                nodes.append({'selector': path + '::' + node.name, 'literal_cases': cases})
                count += cases
status = subprocess.check_output(['git', 'status', '--porcelain', '--untracked-files=all'], cwd=W, text=True)
assert set(x[3:] for x in status.splitlines()) == set(paths), status
proof = {
    'state': 'SOURCE_CHECKPOINT_NATIVE_UNRUN', 'claim_head': claim['claim_head'], 'base': claim['base'],
    'sha256': {p: hashlib.sha256((W / p).read_bytes()).hexdigest() for p in paths},
    'unchanged_input_pins': claim['input_pins'], 'selectors': nodes, 'literal_cases': count,
    'static_results': {'ruff_check': 'GREEN both files', 'ruff_format': 'GREEN both files unchanged', 'strict_mypy': 'GREEN no issues found in 2 source files'},
    'preserved_preparation_findings': [
        'Initial source Ruff: unused PLR0913 and two long lines, fixed before native.',
        'Initial test Ruff: two verbose Decimal constructors and broad ValueError matcher, fixed before native.',
        'Initial strict mypy: three mixed-type chained None identity comparisons and two fixed-length tuple assignments, fixed before native.',
    ],
    'contract': 'Original exact Writer/Clock/Store and active FULL; all declared prior audited inventory CAS and all original SQL codec validation before any mutation. Exact reported DATA/nulls, preserve owned_trade_id; missing rows untouched. Derived POSITION_ABSENT audit origin requires an ordinary ROW_REPLACE for a real report, even equal flat DATA. Ordinary identical real report no-op. No transaction/financial/absence/read-pass authority.',
    'native': 'UNRUN; no Docker/native during quiet TRAIN6E', 'review': 'OPEN; release only for review, not acceptance',
}
(Q / 'SOURCE_CHECKPOINT.json').write_text(json.dumps(proof, indent=2) + '\n', encoding='utf-8')
p = W / 'docs/HANDOFF.md'
old = p.read_bytes()
lines = old.decode('utf-8').splitlines()
current = ('SOURCE WIP from claimac9401df/base845c63c79 on codex/p5-native-reported-positions; ONLY NEW recon_positions.py and NEW WHOLE test_native_recon_positions.py. NativeReportedPositions.pending returns all final declared scoped rows from SAME active original FULL Writer/Clock/Store. Complete prior audited-row inventory CAS and ALL original SQL codec checks precede mutations. Exact reports/nulls/signs, existing owned_trade_id retained; missing rows untouched. Actual POSITION_ABSENT audit origin forces one ordinary ROW_REPLACE for a real even-equal flat report; ordinary already-reported identical DATA stays no-op. Actual audit chain verified, no invented exchange timestamp/absence/owner/ledger/schema/transaction. Ruff/check/format/strictmypy2 GREEN; literal AST selectors/reserved names qualified, NEW' + str(count) + ' controls UNRUN (real SQL/history/rollback/catch-inside-transaction/foreign/clock/scope/null/CAS). SOURCE_CHECKPOINT.json canonical evidence, initial static preparation findings retained. P6 pending review/integration/current-union native; not whole Source/full gate/MAIN/phase acceptance. No Docker/native until Claude TRAIN6E explicit terminal release. Next P6 independent source review then ordinary coherent integration and current qualified controls.')
prefix = '- **ROOT reported-position pending supplier CURRENT:**'
assert sum(x.startswith(prefix) for x in lines) == 1
lines = [prefix + ' ' + current if x.startswith(prefix) else x for x in lines]
prefix = '| Native reported-position SQL pending supplier |'
assert sum(x.startswith(prefix) for x in lines) == 1
lines = [prefix + ' Root01a187fc / P6 Source consumer / win-naji | ' + current + ' |' if x.startswith(prefix) else x for x in lines]
for i, line in enumerate(lines):
    if line.startswith('- Root استلم منتج كتابة المراكز'):
        lines[i] = '- مصدر حفظ المراكز المبلّغ عنها جاهز للمراجعة؛ فحوص التنسيق والأنواع ناجحة، وضوابطه الجديدة غير مشغلة. يعالج الفرق بين صفر مبلّغ عنه وصفر مثبت بالغياب ويحفظ الغائب دون تخمين.'
        break
else:
    raise AssertionError('summary missing')
assert p.read_bytes() == old
p.write_text('\n'.join(lines) + '\n', encoding='utf-8', newline='\n')
for args in [['git', 'diff', '--check'], ['git', 'add', '--', *paths, 'docs/HANDOFF.md'], ['git', 'commit', '-m', 'feat: stage reported positions in owned reconciliation transaction'], ['git', 'push', 'origin', claim['branch']]]:
    subprocess.run(args, cwd=W, check=True)
head = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=W, text=True).strip()
(Q / 'SOURCE_COMMIT.json').write_text(json.dumps({'source_head': head, 'literal_cases': count, 'files_sha256': proof['sha256'], 'source_checkpoint_sha256': hashlib.sha256((Q / 'SOURCE_CHECKPOINT.json').read_bytes()).hexdigest()}, indent=2) + '\n', encoding='utf-8')
print(json.dumps({'source_head': head, 'literal_cases': count}))
