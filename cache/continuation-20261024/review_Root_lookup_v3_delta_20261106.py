"""Nonauthor delta review; no imports, native tests or source changes."""
from pathlib import Path
import ast
import hashlib
import json
import zipfile

R = Path('C:/Users/NSDAA/CRYPTO')
P = R / '.cache/p6-full-closure/p6-account-control-H2-20261105/logout-producer/implementation/p6/retained-lookup-v4'
def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()
v2, v3 = P / 'v2', P / 'v3'
assert sha(v3/'SOURCE_READY.json') == 'ab470de883e329e5af76a2bb431fd7f47d2131861dcc01b1965c1702d29aac5f'
assert sha(v3/'FREEZE.json') == 'acf9976f607856763b15a81be7369e54070afcc05be11840b8742979c6514973'
freeze = json.loads((v3/'FREEZE.json').read_text(encoding='utf-8'))
assert sha(v3/'FROZEN_SOURCE_3.zip') == freeze['zip_sha256']
def body(tree):
    return {n.name: n for n in tree.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))}
def dump(node):
    return ast.dump(node, include_attributes=False)
with zipfile.ZipFile(v2/'FROZEN_SOURCE_3.zip') as old, zipfile.ZipFile(v3/'FROZEN_SOURCE_3.zip') as new:
    assert old.namelist() == new.namelist() == list(freeze['files'])
    details = {}
    for name, pins in freeze['files'].items():
        a, b = old.read(name), new.read(name)
        assert hashlib.sha256(a).hexdigest() == pins['predecessor_sha256']
        assert hashlib.sha256(b).hexdigest() == pins['sha256']
        ta, tb = ast.parse(a.decode('utf-8')), ast.parse(b.decode('utf-8'))
        na, nb = body(ta), body(tb)
        changed = [key for key in na if dump(na[key]) != dump(nb[key])]
        expected = ['_history_phase_relation'] if name.endswith('brain_account_operations.py') else []
        assert changed == expected, (name, changed)
        if expected:
            before, after = na[expected[0]], nb[expected[0]]
            assert len(after.body) == len(before.body) + 1
            assert dump(after.body[2]) == dump(ast.parse(
                'if stage == "START" and not phases:\n'
                '    raise OperationRefusedError("OPERATION_LOOKUP_TERMINAL_BEFORE_START")').body[0])
            after.body.pop(2)
            assert dump(before) == dump(after)
        for n in ast.walk(tb):
            if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr == 'parametrize' and n.args:
                first = n.args[0]
                if isinstance(first, ast.Constant) and isinstance(first.value, str):
                    assert 'request' not in [x.strip() for x in first.value.split(',')]
                elif isinstance(first, (ast.Tuple, ast.List)):
                    assert 'request' not in [x.value for x in first.elts if isinstance(x, ast.Constant)]
        details[name] = {'sha256': pins['sha256'], 'changed_prior_named_nodes': expected,
            'all_other_prior_named_nodes_AST_exact': True,
            'new_nodes': sorted(set(nb) - set(na))}
report = {
    'reviewer': 'Root01a187fc NONAUTHOR Root3 V3',
    'status': 'CLOSED_ZERO_SOURCE_DELTA_FINDINGS_NATIVE_PENDING',
    'source_ready_sha256': sha(v3/'SOURCE_READY.json'), 'freeze_sha256': sha(v3/'FREEZE.json'),
    'reused_reviews': ['a870b255a1b07acf726a6bbe094e180fe3303ed37ac077faed2621dccf6ec860',
        'b55b3a242620fce2958e4f23d9eb1718df492baa2a6a6f1d5fcaeb31141e6b38'],
    'finding_disposition': {
        'ROOT-LOOKUP-PREFIX-01': 'SOURCE_REMEDIED_PENDING_NATIVE: START has no legal terminal under current claimed-terminal codec. Zero-phase COMPLETE/UNCONFIRMED now refused; nonzero START still fails existing count relation. Initial-claim-only unresolved, real LOGOUT_STARTED and later valid sequences retained.',
        'ROOT-LOOKUP-CLAIM-02': 'V2 strict canonical-request repair reused unchanged; native pending'},
    'delta_review': [
        'Only one refusal guard added before existing phase-count map; no wire schema, Root producer RUN/capture/delete, cleanup classification, helper or budget changed.',
        'New two explicit RootFS DATA controls build actual owned durable initial claim and impossible .00 UNKNOWN terminal, with cleanup COMPLETE and UNCONFIRMED; assert exact refusal and byte-identical history. They do not claim actual CLI/Root factory/no-spawn authority.',
        'Read-only lookup remains fail-closed for currently unsupported claimed UNKNOWN/NOT_STARTED. It never fabricates COMPLETE, deletes a claim, clears debt or retries an effect.',
        'START_NOT_STARTED_COMPATIBILITY_DEBT.json explicitly preserves separate producer/codec mismatch; full phase cannot be accepted from this source review.'],
    'files': details, 'new_RootFS_cases': 2, 'new_tests_run': False,
    'execution': 'Source/AST/cache-only review, no imports/tests/source edits',
    'phase_accepted': False,
}
dest = v3/'INDEPENDENT_DELTA_REVIEW_ROOT.json'
assert not dest.exists()
dest.write_text(json.dumps(report, indent=2)+'\n', encoding='utf-8')
print(json.dumps({'report_sha256':sha(dest), 'status':report['status']}))
