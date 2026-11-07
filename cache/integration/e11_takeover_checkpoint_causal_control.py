import ast
import hashlib
import json
import subprocess
from pathlib import Path

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/p5-native-query-publication'
Q = R / '.cache/p6-full-closure/native-execution-prerequisites-20261107/native-query-publication-producer-v1/predispatch-context-v1/hot-owner-causal-v1'
BASE = 'c0fa62e934fc4faffa5d15348bb4ad22cf7010e1'
path = 'tests/unit/service/test_runtime_inputs.py'
name = 'test_real_clock_predispatch_owner_check_keeps_loop_live_while_full_writer_is_held'
assert not Q.exists()
Q.mkdir()
before = ast.parse(subprocess.check_output(['git', 'show', BASE + ':' + path], cwd=R).decode('utf-8'))
after = ast.parse((W / path).read_text(encoding='utf-8'))
old = {n.name: n for n in before.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))}
new = {n.name: n for n in after.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))}
assert all(ast.dump(node) == ast.dump(new[key]) for key, node in old.items())
assert set(new) - set(old) == {name, '_RealClockTimeData'}
assert isinstance(new[name], ast.FunctionDef) and not new[name].decorator_list
assert subprocess.check_output(['git', 'diff', '--name-only'], cwd=W, text=True).splitlines() == [path]
product = ['src/trader/sys/service/runtime_inputs.py', 'src/trader/sys/service/order_records.py', 'src/trader/store/repos/order_machine.py']
pins = {}
for p in product:
    raw = subprocess.check_output(['git', 'show', BASE + ':' + p], cwd=R)
    assert raw == (W / p).read_bytes()
    pins[p] = hashlib.sha256(raw).hexdigest()
proof = {
    'state': 'CAUSAL_CONTROL_FIRST_WIP_ORIGINAL_PRODUCT_UNCHANGED_NATIVE_UNRUN',
    'owner': 'e11_takeover successor / Root01a187fc / win-naji',
    'base_product': BASE,
    'original_product_sha256': pins,
    'test_sha256': hashlib.sha256((W / path).read_bytes()).hexdigest(),
    'selector': path + '::' + name,
    'new_literal_cases': 1,
    'old_top_nodes_exact': len(old),
    'control': 'Actual SystemClock, original restored native Store/Risk/clock/private-reader graph with20k actual audit rows. Original projection startup probe completed off-loop before hold. Actual FULL Writer and financial publication lock held, direct original hot owner check and loop heartbeat must complete before original Writer release. External2s watchdog prevents the old blocking source hanging the runner; it is the blocking subject, not a functional journal wait. Real resource join/cleanup retained.',
    'data_scope': 'Only unsigned server-time/registry and unused market transport/waiter are declared fixture DATA. No private request, Root/peer/slot/factory or exchange-custody proof.',
    'source_trace': 'Original NativeMarketPlans._private_dispatch_reader ->ExecutionStoreRuntime.core_writer ->legacy _lock +WriterThread.call(wait_timeout_ms=journal_timeout); current product remains exactly c0fa. Static trace is not measured native acceptance.',
    'statics': 'Ruff check/format and strict mypy1 GREEN on changed test; no tests imported or executed.',
    'preserved_preparation': ['Initial Ruff import ordering and long causal witness annotations corrected before execution.', 'Initial mypy protocol-vs-concrete financial argument fixed with original exact DurableRiskPublication type assertion.'],
    'dependency_refutation': 'bed637 already ancestor/current durable_repository.py byte-exact42be6a09; original OPEN2 missing-dependency finding retained/refuted in4fc2da4c proof, no merge/replay4.',
    'next': 'After Root explicit exclusiveF release, qualify current archive/source/selectors and execute only this new original-source causal control; preserve measured failure/trace before product getter repair. No ready PR-head, merge, fullgate or measured-cause claim now. Pregate/all-owner affected receipt/new MAIN train-only law applies.',
}
(Q / 'SOURCE_PROOF.json').write_text(json.dumps(proof, indent=2) + '\n', encoding='utf-8')
p = W / 'docs/HANDOFF.md'
old_bytes = p.read_bytes()
lines = old_bytes.decode('utf-8').splitlines()
state = ('e11_takeover successor SAME task. Causal control FIRST WIP authored in WHOLE leased test_runtime_inputs.py only; actual product runtime_inputs/order_records/order_machine remains byte-exactc0fa. New1 SystemClock+20k actual audit+held original FULL Writer/publication+loop heartbeat witness, external watchdog solely blocking subject and genuine resource join. Ruff/format/strictmypy1 GREEN, all old top test/helper nodes exact. NativeUNRUN and no measured cause claimed under exclusiveTRAIN6F. CURRENT OPEN1 legacy core_writer hot getter; product fix waits allowed causal measurement/new user law. Missing-bed finding REFUTED exact ancestor/byte42be, no dependency merge/replay4. UTC9689 independent source review CLOSED0 proofa557, native27UNRUN. Evidence predispatch-context-v1/hot-owner-causal-v1/SOURCE_PROOF.json. Next Root release ->current archive/selector qualification ->new original-source causal run ->preserve cause then precise metadata custody remedy/affected checks. No ready head/merge/fullgate/phase acceptance; clean pregate and printed all-owner affected leg receipt precede those actions, MAIN only trains.')
for prefix in ['- **ROOT/E11 native QUERY producer CURRENT:**', '| Native QUERY order/fill pending producer |']:
    positions = [i for i, value in enumerate(lines) if value.startswith(prefix)]
    assert len(positions) == 1
    i = positions[0]
    lines[i] = prefix + ' ' + state if prefix.startswith('-') else prefix + ' e11_takeover / Root coordinator / P6 consumer / win-naji | ' + state + ' |'
summary = '- استلم بديل E11 نفس الفرع المحفوظ؛'
positions = [i for i, value in enumerate(lines) if value.startswith(summary)]
assert len(positions) == 1
lines[positions[0]] = '- ضابط E11 السببي مكتوب أولًا على المصدر القديم: ساعة حقيقية و٢٠ ألف صف وكاتب FULL محجوز مع فحص نبض الحلقة. التحليل الساكن ناجح، والتشغيل لم يبدأ؛ كود المنتج لم يتغير، والإصلاح ينتظر قياس السبب والسماح بعد TRAIN6F.'
assert p.read_bytes() == old_bytes
p.write_text('\n'.join(lines) + '\n', encoding='utf-8', newline='\n')
for args in [['git', 'diff', '--check'], ['git', 'add', '--', path, 'docs/HANDOFF.md'], ['git', 'commit', '-m', 'test: prepare original-source causal witness for native owner read'], ['git', 'push', 'origin', 'codex/p5-native-query-publication']]:
    subprocess.run(args, cwd=W, check=True)
head = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=W, text=True).strip()
(Q / 'SOURCE_COMMIT.json').write_text(json.dumps({'source_head': head, 'test_sha256': proof['test_sha256'], 'original_product_sha256': pins, 'selector': proof['selector'], 'native': 'UNRUN'}, indent=2) + '\n', encoding='utf-8')
print(head)
print(hashlib.sha256((Q / 'SOURCE_PROOF.json').read_bytes()).hexdigest())
