import ast
import hashlib
import json
import subprocess
from pathlib import Path

R = Path('C:/Users/NSDAA/CRYPTO')
Q = R / '.cache/p6-full-closure/native-execution-prerequisites-20261107/native-reported-position-pending-v1/corrected-utc-remedy-v1'
head = '9689076a14f69e57e8ad6d29f17c41a1939ae59a'
base = '60d72841cd4274abc069aa0c037b13d87c9d4f2c'
paths = ['src/trader/store/repos/recon_positions.py', 'tests/unit/store/test_native_recon_positions.py']

def blob(ref: str, path: str) -> bytes:
    return subprocess.check_output(['git', 'show', ref + ':' + path], cwd=R)

def functions(raw: bytes) -> dict[str, ast.FunctionDef | ast.AsyncFunctionDef]:
    return {n.name: n for n in ast.walk(ast.parse(raw.decode('utf-8'))) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))}

before, after = functions(blob(base, paths[0])), functions(blob(head, paths[0]))
assert before.keys() == after.keys()
removed = 0
for node in ast.walk(before['pending']):
    if isinstance(node, ast.BoolOp):
        original = node.values
        node.values = [v for v in original if ast.unparse(v) != 'ts_utc_ns > now(self._clock)']
        removed += len(original) - len(node.values)
assert removed == 1
assert all(ast.dump(n) == ast.dump(after[k]) for k, n in before.items())
old_tests, new_tests = functions(blob(base, paths[1])), functions(blob(head, paths[1]))
assert all(ast.dump(n) == ast.dump(new_tests[k]) for k, n in old_tests.items())
cases = 0
for name, node in new_tests.items():
    if not name.startswith('test_'):
        continue
    count = 1
    for dec in node.decorator_list:
        if isinstance(dec, ast.Call) and isinstance(dec.func, ast.Attribute) and dec.func.attr == 'parametrize':
            assert 'request' not in ast.literal_eval(dec.args[0]).split(',')
            assert isinstance(dec.args[1], (ast.List, ast.Tuple))
            count *= len(dec.args[1].elts)
    cases += count
assert cases == 27
actual = json.loads((Q / 'SOURCE_COMMIT.json').read_text(encoding='utf-8'))
files = {p: hashlib.sha256(blob(head, p)).hexdigest() for p in paths}
assert files == actual['files']
review = {
    'reviewer': 'e11_takeover nonauthor successor',
    'source': head,
    'prior': base,
    'disposition': 'CLOSED0_SOURCE_CORRECTED_CUT_REMEDY_NATIVE_UNRUN',
    'findings': [],
    'files': files,
    'review': [
        'Read complete mapper, exact remedy and all five added controls, plus original Source369ec call and captured Clock-cut/full-pass guards.',
        'Only cross-epoch raw-host comparison removed; actual original Writer/Store/Clock/FULL transaction, complete prior inventory CAS, strict int0..2^63-1 and every other product function AST unchanged.',
        'Captured native corrected UTC is row DATA. Source still binds same original Task/opaque cut to read.as_of_utc_ns, actual native Clock/controller, current deadline/account/Guard/financial predecessor and same-FULL marker; mapper does not acquire that authority.',
        'Same reported quantities/nulls/provenance/ownership semantics unchanged; no host fallback, time resampling/equality, new clock policy, transaction or financial capability introduced.',
        'Original test functions unchanged; added positive nonzero-offset DATA case and invalid negative/bool/oversized/string count cases retain actual SQL/no-effect checks. Total27 literal controls remain UNRUN.'
    ],
    'native': 'UNRUN; no test import, Docker, native or router execution; quiet TRAIN6F holds',
    'limits': 'Source-only delta review. Existing0950 original row-mechanics proof remains historical; no full Source/Clock epoch/native admission/whole phase acceptance.'
}
out = Q / 'INDEPENDENT_CORRECTED_UTC_REVIEW_E11_TAKEOVER.json'
assert not out.exists()
out.write_text(json.dumps(review, indent=2) + '\n', encoding='utf-8')
print(json.dumps({'path': str(out), 'sha256': hashlib.sha256(out.read_bytes()).hexdigest(), 'disposition': review['disposition']}, indent=2))
