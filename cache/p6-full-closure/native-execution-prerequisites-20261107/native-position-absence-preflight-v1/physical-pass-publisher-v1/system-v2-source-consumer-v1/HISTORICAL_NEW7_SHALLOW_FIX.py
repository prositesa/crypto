import ast
import hashlib
import json
import subprocess
from pathlib import Path

W = Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/p5-native-reconciliation-runtime')
Q = Path(__file__).parent
REL = 'tests/unit/store/test_native_system_trade_fill_close_history.py'
BASE = '0b3d9e74371abb1ace0b57001efc09d0c847dd17'
def git(*args):
    return subprocess.check_output(['git', '-C', str(W), *args]).decode('utf-8').strip()
def sha(data):
    return hashlib.sha256(data).hexdigest()
def dump(name, value):
    (Q / name).write_text(json.dumps(value, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')

assert git('rev-parse', 'HEAD') == BASE
assert not git('status', '--porcelain')
p = W / REL
before = p.read_bytes()
(Q / 'HISTORICAL_NEW7_SHALLOW_BEFORE.bin').write_bytes(before)
native = W / '.cache/linux-gate/ROOT-HISTORICAL7-0B3-ARM'
receipt = native / 'receipt.json'
raw = native / 'run-0001/router-pytest-A.log'
text = raw.read_text(encoding='utf-8')
assert '3 validation errors for OrderRequest' in text
for field in ('key', 'dispatch_key', 'envelope'):
    assert ('E       ' + field) in text
dump('HISTORICAL_NEW7_SHALLOW_CAUSE.json', {
    'grade': 'ACTUAL_FIXTURE_RECONSTRUCTION_SETUP_CAUSE_NOT_PRODUCT',
    'base': BASE, 'actual_native_label': 'ROOT-HISTORICAL7-0B3-ARM',
    'actual_outcome': '1 failed / 0 passed / 6 uncollected / CLEAN / 21.69s; before cause-history subject',
    'receipt': str(receipt), 'receipt_sha256': sha(receipt.read_bytes()),
    'raw': str(raw), 'raw_sha256': sha(raw.read_bytes()),
    'before_test_sha256': sha(before),
    'original_failure': 'NEW reducing_request uses model_dump, recursively converting InstrumentKey, DispatchKey and GateEnvelope to dict; original strict OrderRequest refuses all three dataclass_exact_type.',
    'bounded_fix': 'Shallow copy every actual declared field object via type(request).model_fields; replace only stp with EXPIRE_MAKER; retain original strict model_validate.',
    'product_or_source_or_native_semantics_verdict': 'NONE; original history subject not reached',
    'prior_directory_red_and_all_original_reds_preserved': True,
})

# Existing task claim is updated before the released NEW helper expression.
hf = W / 'docs/HANDOFF.md'
s = hf.read_text(encoding='utf-8')
state = ('TESTONLY NEW7 shallow-native request reconstruction repair under Root release; product4404 all3files+original113+alloldtests BYTEEXACT. '
         'Actual ROOT-HISTORICAL-4404-ARM GREEN1/CLEAN148.95s original113+30s and RootSOURCEreview CLOSED0_CURRENT_MIXED preserved; original wholeSource clock is ManualClock, NOT realclockvolume. '
         'Actual NEW7 first4404 RED1/CLEAN20.48s PATH_INVALID fixed by paired NEW caller mkdir0700. Actual corrected ROOT-HISTORICAL7-0B3-ARM RED1/CLEAN21.69s before subject: NEW request.model_dump deep-converted native key/dispatch_key/envelope dataclasses to dict; strict original OrderRequest refused all3; other6uncollected. '
         'Only NEW reducing_request now shallow-copies actual declared field objects and changes STP Maker before original strict validation; alloriginal asserts/payloads/budgets/issuer/cleanup and shared fixture bytes exact. Cause/raw/receipt in HISTORICAL_NEW7_SHALLOW_CAUSE.json; durable lesson samecommit. '
         'Lease448/d9b96/d63 currentmixedhistory/samecache/actualcurrentSource permission/originalold+currentFULL/receipt/finalB retained; Protection/Domain/OMS/B1B2/full5/money/freshguards unchanged. '
         'NEXT wholemoduleinverse, exact helper static/type preflight/currentPG, Root failed1+uncollected6 ONLY under new label; no originalONE/old14 replay/no authornative. '
         'TrueSystemClock Source N1 FIRST before16/128 and four strict Source-backed hostile intervals need exact test-only helper qualification; realclock B3 volume/historical-only/no-fresh/different-record/crossboot/STREAM/default/fullgates/merge/release/phases5+6 remainOPEN. Rootnative/canonicalHF owner.')
prefixes = [
    'SOURCE SYSTEM V2 CONSUMER CURRENT / recon_takeover / Root01a187fc / win-naji SAME156:',
    '- **P5 E13/E17 native reconciliation runtime CURRENT:**',
    '| P5 E13/E17 native reconciliation runtime | recon_takeover / Root01a187fc / win-naji SAME156 |',
]
lines = s.splitlines()
for prefix in prefixes:
    indexes = [i for i, line in enumerate(lines) if line.startswith(prefix)]
    assert len(indexes) == 1, (prefix, indexes)
    i = indexes[0]
    lines[i] = prefix + ' ' + state + (' |' if prefix.startswith('|') else '')
summary = '- المصالحة: مسار الإغلاق التاريخي الحقيقي اجتاز حالة كاملة على الراوتر بمهلته الأصلية، ونجاحات١٤ السابقة محفوظة. فحص السبع الجديدة توقف قبل المنتج مرتين بسبب تجهيز الاختبار؛ أصلحنا المجلد ثم حفظ الكائنات الأصلية عند بناء الطلب، وباقي الفحص التالي للحالة الفاشلة والست غير المشغلة فقط. قياس المصدر بساعة حقيقية والحجم الكبير والقبول الكامل ل٥و٦ ما زالت مفتوحة.'
summary_indexes = [i for i, line in enumerate(lines) if line.startswith('- المصالحة:')]
assert len(summary_indexes) == 1
lines[summary_indexes[0]] = summary
hf.write_text('\n'.join(lines) + '\n', encoding='utf-8')

old = '        body = request.model_dump()\n'
new = '        body = {name: getattr(request, name) for name in type(request).model_fields}\n'
s = before.decode('utf-8')
assert s.count(old) == 1
p.write_text(s.replace(old, new), encoding='utf-8')

agents = W / 'AGENTS.md'
s = agents.read_text(encoding='utf-8')
anchor = '\n## 5. Before you stop (or when a usage limit is near)\n'
assert s.count(anchor) == 1
lesson = ('\n- When changing one field of a strict native request in a fixture, reconstruct it from its actual\n'
          '  declared field objects. A recursive model dump converts native dataclasses to dictionaries;\n'
          '  preserve those objects with a shallow field mapping and run the original strict validator.\n'
          '  A reconstruction failure before the intended consumer is setup failure, not product evidence.\n')
assert lesson not in s
agents.write_text(s.replace(anchor, lesson + anchor), encoding='utf-8')

after = p.read_text(encoding='utf-8')
inverse = after.replace(new, old)
assert ast.dump(ast.parse(inverse), include_attributes=False) == ast.dump(ast.parse(before.decode('utf-8')), include_attributes=False)
assert inverse == before.decode('utf-8')
srcs = ['src/trader/store/repos/execution.py', 'src/trader/store/repos/recon_runtime.py', 'src/trader/sys/service/recon_runtime.py', 'tests/unit/service/test_native_system_query_receiver.py', 'tests/unit/store/test_system_order_snapshots.py']
exact = {}
for rel in srcs:
    oldbytes = subprocess.check_output(['git', '-C', str(W), 'show', BASE + ':' + rel])
    exact[rel] = (W / rel).read_bytes() == oldbytes
assert all(exact.values())
tree = ast.parse(after)
reducing = [n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name == 'reducing_request']
assert len(reducing) == 1
r = reducing[0]
assert any(isinstance(n, ast.DictComp) for n in ast.walk(r))
assert not any(isinstance(n, ast.Attribute) and n.attr == 'model_dump' for n in ast.walk(r))
assert any(isinstance(n, ast.keyword) and n.arg == 'strict' and isinstance(n.value, ast.Constant) and n.value.value is True for n in ast.walk(r))
dump('HISTORICAL_NEW7_SHALLOW_INVERSE.json', {
    'grade': 'TESTONLY_SOURCE_DELTA_NO_NATIVE_CLAIM',
    'base': BASE, 'before_sha256': sha(before), 'after_sha256': sha(p.read_bytes()),
    'whole_module_text_and_ast_inverse_after_one_expression': True,
    'all_assertions_parameter_payloads_budgets_cleanup_exact': True,
    'all_other_owned_product_and_receiver_shared_fixture_bytes_exact': exact,
    'actual_closed_native_fields_from_model_fields_not_recursive_dump': True,
    'original_strict_validation_and_only_STP_change_retained': True,
    'native_scope': 'Same failed1 + uncollected6; no old ONE or 14 replay; Root dispatch only',
})
print(json.dumps({'test_sha256': sha(p.read_bytes()), 'inverse': 'HISTORICAL_NEW7_SHALLOW_INVERSE.json', 'status': git('status', '--short')}, indent=2))
