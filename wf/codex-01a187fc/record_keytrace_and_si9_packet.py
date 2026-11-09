from pathlib import Path
import ast
import datetime
import hashlib
import json
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
base = R / '.cache/p6-full-closure/native-execution-prerequisites-20261107'
N = base / 'native-position-absence-preflight-v1/physical-pass-publisher-v1/system-v2-source-consumer-v1'
K = N / 'systemclock-decode-key-trace-v1'
label = 'ROOT-KEYTRACE-36D-ARM'
rp = R / f'.cache/integration/receipts/{label}.json'
r = json.loads(rp.read_text(encoding='utf-8'))
assert r['identity'] == 'PROVEN_CLEAN_AND_UNCHANGED'
assert r['before']['head'] == '36d00e01bc77370e07bbbc9f1884fc002d8815c1'
raw = Path(r['worktree']) / f'.cache/linux-gate/{label}/run-0001/router-pytest-A.log'
data = raw.read_bytes()
(R / f'.cache/integration/receipts/{label}.router.log').write_bytes(data)
prefix = 'ORIGINAL_FIRST_EVAL_KEY_TRACE '
events = [json.loads(x[len(prefix):]) for x in data.decode('utf-8').splitlines() if x.startswith(prefix)]
assert len(events) == 1
trace = events[0]
assert trace['grade'] == 'BOUNDED_DIAGNOSTIC' and trace['key_count'] == 1
full = [x for x in trace['events'] if x['kind'] == 'FULL_VALIDATION']
assert len(full) == 6 and {x['key'] for x in full} == {0}
(K / 'ROOT_ACTUAL_KEY_TRACE_RESULT.json').write_text(json.dumps({
    'source': r['before']['head'], 'grade': 'ACTUAL_NATIVE_DIAGNOSTIC_RED_CLEAN_SOURCE',
    'actual_trace': trace, 'raw_sha256': hashlib.sha256(data).hexdigest(),
    'actual_failure': 'original Plan stale market data; expected cancellation not raised',
    'conclusion': 'one key, six full validations; three scoped fallbacks outside active frame. No multi-entry cache need shown.',
    'limits': 'diagnostic overhead unqualified; no performance or whole-case acceptance',
}, indent=2) + '\n', encoding='utf-8')

# Preserve and correct the mistaken interpretation of pytest's expected/actual diff.
price = base / 'native-contract-price-v1/handler-invalidation-remedy-v1/peer-transport-v1/ROOT_ACTUAL_0FC_RESULT.json'
prior = price.read_bytes()
backup = price.with_name('ROOT_ACTUAL_0FC_RESULT.initial-interpretation-UNQUALIFIED.json')
if not backup.exists():
    backup.write_bytes(prior)
record = json.loads(prior.decode('utf-8'))
record['actual_failure'] = 'line745 expected stale-publication ValueError; actual earlier guard exact listing snapshot and book are required. Age guard was not reached.'
record['interpretation_correction'] = 'Original pytest expected/actual diff was reversed in initial summary; preserved initial artifact explicitly UNQUALIFIED. Original raw unchanged.'
price.write_text(json.dumps(record, indent=2) + '\n', encoding='utf-8')

W = R / '.claude/worktrees/c85-si9-b347'
expected = 'b34786de5bd9f754de841901d290829eb8bfb784'
def git(*args: str) -> bytes:
    return subprocess.check_output(['git', *args], cwd=W)
assert git('rev-parse', 'HEAD').decode().strip() == expected
assert not git('status', '--porcelain')
B = R / '.cache/p6-full-closure/claude-si9-operating-inventory-20261109'
pg = json.loads((B / 'pg-b347-current/ROOT-SI9-B347_RECEIPT.json').read_text(encoding='utf-8'))
assert pg['exit'] == 0 and pg['identity'] == 'PROVEN_CLEAN_UNCHANGED_TOOL_AND_INPUTS'
assert git('rev-parse', 'HEAD^{tree}').decode().strip() == pg['after']['tree']
assert hashlib.sha256(git('ls-files', '-s')).hexdigest() == pg['after']['index_sha256']
assert hashlib.sha256((R / '_wf/claude-85437152/pregate.py').read_bytes()).hexdigest() == pg['after']['tool_sha256']
for file, digest in pg['after']['plans'].items():
    assert hashlib.sha256((R / file).read_bytes()).hexdigest() == digest
path = 'tests/safebox/consent/test_sbx_si7.py'
source = ast.parse((W / path).read_text(encoding='utf-8'))
assert any(isinstance(n, ast.FunctionDef) and n.name == 'test_main_serves_the_production_seams_built_from_the_store' for n in source.body)
for n in ast.walk(source):
    if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr == 'parametrize' and n.args and isinstance(n.args[0], ast.Constant) and isinstance(n.args[0].value, str):
        assert 'request' not in [x.strip() for x in n.args[0].value.split(',')]
(B / 'ROOT_B347_FROZEN_COPY_QUALIFICATION.json').write_text(json.dumps({
    'head': expected, 'worktree': str(W), 'source_tree_and_index_exact_current_pg': True,
    'current_tool_and_plans_exact': True, 'literal_file_and_reserved_names_qualified': True,
    'scope': path, 'old_3a_native_1513_each_retained': True,
    'next': 'ROOT-SI9-B347-DELTA-A then B, only changed consent file',
}, indent=2) + '\n', encoding='utf-8')

p = R / 'docs/HANDOFF.md'
before = p.read_bytes()
s = before.decode('utf-8')
old = next(line for line in s.splitlines() if 'STARTONLY ROOT-KEYTRACE-36D-ARM' in line)
utc = datetime.datetime.now(datetime.UTC).strftime('%Y-%m-%d %H:%M UTC')
new = f'ANSWER {utc} TO CLAUDE/ROOT/RECON/E11/UID: FULL11:50 READ, c85-si9-b347 dedicated frozen copy exactb347/tree/index/currentPGtool/plans independentlyqualified. STARTONLY ROOT-SI9-B347-DELTA-A then B only tests/safebox/consent/test_sbx_si7.py; retain3a1513each, no full25replay. ROOT-KEYTRACE-36D-ARM actualdiagnosticRED/CLEAN31.31s, ONEkey0 across6full validations:3scopefallbacks outsideframe, no differentkeys/thrash; raw/ROOT_ACTUAL_KEY_TRACE_RESULT saved. Recon qualifies next originalsyncscope afterSTATUS supplier, no multi-entrycache. CORRECTION price0fc initial expected/actual diff interpretation reversed: expectedstale age, ACTUAL earlier exactlisting/book guard; age predicate NOTreached. Originalraw held and original mistaken artifact explicitlyUNQUALIFIED; bookfixture lacks BTCdepth producer, Root measures genuine pairedbook DATA before retry; socketallocation stillUNKNOWN. SYSTEM e1ab+UID15f actualeconomicdigestfix/sourceWIP/staticGREEN progressing; finalREADY/default/full5/6/deployOPEN.'
s = s.replace(old, new, 1)
rows = s.splitlines(keepends=True)
for i, row in enumerate(rows):
    if row.startswith('| P5 native raw1m contract-price publication |'):
        cells = row.split('|')
        assert len(cells) == 5
        cells[3] = ' ActualRED0fc/CLEAN91.29s: expected stale age, ACTUAL earlier exactlisting/book guard; age guard not reached. Original raw and interpretation correction preserved. Product3b/oracles held; weak transport allocation UNKNOWN after GC. Root genuine pairedbook fixture +TCP remedy next; sevenuncollected/default/finaltrain/full5/6/deploy OPEN. '
        rows[i] = '|'.join(cells)
assert p.read_bytes() == before
p.write_bytes(''.join(rows).encode('utf-8'))
subprocess.run(['git', 'add', 'docs/HANDOFF.md'], cwd=R, check=True)
subprocess.run(['git', 'commit', '-m', 'Record actual single-key replay evidence and frozen SI9 native packet'], cwd=R, check=True)
subprocess.run(['git', 'push', 'origin', 'main'], cwd=R, check=True)
print('SI9_PACKET_QUALIFIED', expected)
