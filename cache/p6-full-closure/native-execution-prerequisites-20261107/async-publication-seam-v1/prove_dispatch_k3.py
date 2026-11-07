import ast
import hashlib
import json
import pathlib
import subprocess

w = pathlib.Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/p5-native-async-publication')
q = pathlib.Path('C:/Users/NSDAA/CRYPTO/.cache/p6-full-closure/native-execution-prerequisites-20261107/async-publication-seam-v1/dispatch-k3-v1')
q.mkdir(exist_ok=True)
def git(*args):
    return subprocess.check_output(['git', '-C', str(w), *args])
path = 'src/trader/execution/dispatch.py'
original = git('show', 'f1269ee1ec77c6096f0992de35e4c4cca9ddeac1:' + path)
(q / 'dispatch.original.py').write_bytes(original)
oldtree = ast.parse(original.decode('utf-8'))
current = (w / path).read_text(encoding='utf-8')
tree = ast.parse(current)
newprotocol = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == 'DispatchUncertainty')
tree.body.remove(newprotocol)
func = next(n for n in tree.body if isinstance(n, ast.AsyncFunctionDef) and n.name == 'dispatch')
idx = next(i for i, arg in enumerate(func.args.kwonlyargs) if arg.arg == 'uncertainty')
assert isinstance(func.args.kw_defaults[idx], ast.Constant) and func.args.kw_defaults[idx].value is None
del func.args.kwonlyargs[idx]
del func.args.kw_defaults[idx]
condition = ast.dump(ast.parse('uncertainty is not None', mode='eval').body)
checks = [n for n in func.body if isinstance(n, ast.If) and ast.dump(n.test) == condition]
assert len(checks) == 1
func.body.remove(checks[0])
assert ast.dump(tree) == ast.dump(oldtree)
anchors = []
for catalogue in (w / 'tests/hardening/h5/rows').glob('*.json'):
    for row in json.loads(catalogue.read_text(encoding='utf-8')):
        if row.get('module') == 'trader.execution.dispatch' and row.get('kind') == 'RUN':
            count = current.count(row['anchor'])
            assert count == 1, (row['id'], count)
            anchors.append(row['id'])
tests = ast.parse((w / 'tests/unit/execution/test_async_dispatch_uncertainty.py').read_text(encoding='utf-8'))
selected = []
count = 0
for n in tests.body:
    if isinstance(n, ast.FunctionDef) and n.name.startswith('test_'):
        cases = 1
        for decorator in n.decorator_list:
            if isinstance(decorator, ast.Call) and isinstance(decorator.func, ast.Attribute) and decorator.func.attr == 'parametrize':
                assert 'request' not in ast.literal_eval(decorator.args[0]).split(',')
                cases *= len(ast.literal_eval(decorator.args[1]))
        selected.append({'selector': 'tests/unit/execution/test_async_dispatch_uncertainty.py::' + n.name, 'literal_cases': cases})
        count += cases
assert count == 10
report = {'claim_head': 'f1269ee1ec77c6096f0992de35e4c4cca9ddeac1', 'owned_paths': [path, 'tests/unit/execution/test_async_dispatch_uncertainty.py'], 'dispatch_inverse': 'Whole original module AST exact after removing only new protocol, optional keyword/default and postclaim uncertainty conditional.', 'actual_dispatch_h5_anchors_exact_once': anchors, 'selectors': selected, 'new_literal_cases_unrun': count, 'tests_input_contract': 'Original context_rig ready/native_row/command/ObservedWrites/stored, actual DbJournal.claim_sent and record(key), ClassifiedOutcome.rule and typed ClassifiedWriteOutcome.reason_code; functional Writer wait unchanged.', 'pins': {p: hashlib.sha256((w / p).read_bytes()).hexdigest() for p in [path, 'tests/unit/execution/test_async_dispatch_uncertainty.py']}, 'statics': 'Ruff/check/format and strict mypy2 PASS; initial static API-name refusals corrected before any native.', 'native_or_financial_authority': False}
assert current.count('if not claimed:') == 1
suite = (w / 'tests/hardening/h1/test_mutations.py').read_text(encoding='utf-8')
assert '[("if not claimed:", "if False:")]' in suite
report['h5_in_suite_dispatch_H1_M03'] = 'Original actual H1-M03 lost-claim anchor remains exact once; no RUN row targets dispatch and no catalogue edited.'
(q / 'SOURCE_AND_SELECTOR_PROOF.json').write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
print(json.dumps(report, indent=2))
