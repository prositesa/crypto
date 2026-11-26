"""ONE BBF8 public metadata read after partial prefix cleanup; no effects."""
import ast
import hashlib
import json
import sys
import zipfile
from pathlib import Path
import importlib.util
C = Path('C:/Users/NSDAA/CRYPTO')
A = Path(__file__).resolve().parent
CASE = C / '.cache/integration/p6-core-portal-12ff-custody-01a20b61'
NATIVE = 'DIAG-P6-CORE-PORTAL-02C0-TEST-20261126'
HEAD = '02c0f397e9075ca959c5da71d3ee2c9a992db608'
SOURCE = C / '.cache/integration/frozen' / NATIVE
LABEL = 'READ-P6-BBF8-AFTER-PREFIX-DEADLINE-R2-20261126'
OUT = A / 'observation'

def load(p, n):
    s = importlib.util.spec_from_file_location(n, p)
    m = importlib.util.module_from_spec(s)
    sys.modules[n] = m
    s.loader.exec_module(m)
    return m

def write(p, v):
    p.write_text(json.dumps(v, indent=2) + '\n', encoding='utf-8')
h = load(CASE / 'v5-distinct-current-recovery/dispose_once.py', 'ddb_existing_transport')
q = h.load(C / '_wf/claude-85437152/qualify.py', 'ddb_original_q')
tool_binding, tool, contract = h.bound_tool()
terminal = C / '.cache/integration/p6-source17-observations-01a20b61/v1/native-current/runs' / NATIVE / 'terminal.json'
t = json.loads(terminal.read_bytes())
receipt = t['receipt']
assert receipt['state'] == 'TERMINAL' and receipt['exit'] == 3 and (receipt['identity'] == 'PROVEN_CLEAN_AND_UNCHANGED')
before = q.receipt.ident(SOURCE)
tb = q.receipt.ident(tool)
assert before['head'] == HEAD and (not before['status_porcelain'])
assert tb['head'] == tool_binding['TOOL_HEAD'] and (not tb['status_porcelain'])
native_root = C / '.cache/linux-gate' / NATIVE / 'run-0001'
creation = json.loads((native_root / 'creation.json').read_bytes())
assert creation['run'] == 'DIAG-P6-CORE-PORTAL-02C0-TEST-20261126--role-bbf82b713a102d278a81950c5432e37f'
archive_record = json.loads((terminal.parent / 'archive.json').read_bytes())
arc = Path(archive_record['archive'])
assert hashlib.sha256(arc.read_bytes()).hexdigest() == archive_record['sha256']
with zipfile.ZipFile(arc) as z:
    names = z.namelist()
    assert z.testzip() is None and len(names) == len(set(names))
    for f in (terminal.parent / 'native-raw').iterdir():
        if f.is_file():
            matches = [n for n in names if n == 'native-raw/' + f.name or n.endswith('/native-raw/' + f.name)]
            assert len(matches) == 1 and z.read(matches[0]) == f.read_bytes(), f.name
write(A / '02C0-NATIVE-FAILURE.json', {'head': HEAD, 'creation': creation, 'receipt_exit': 3, 'original_source_held': True, 'archive': archive_record, 'archive_crc_unique_all_native_raw_bytes_verified': True, 'primary': 'DefaultCA nativefinite5s1s passed; nativepaging885 passed; Portal.restart start576 bindOSError98 EADDRINUSE/EOFdeploy887', 'source_proven_deterministic_rejection': 'ManualprovidedlisteneromitsstandardSO_REUSEADDR; originalshutdown/drain/FDclose awaited; historicalTCPstateUNOBSERVED; no guessedliveowner orTIME_WAIT', 'secondary': 'TRADE_PORTAL_RETIREMENT_UNCONFIRMED; SBOX_ROLE_DEADLINE_EXPIRED during prefix retirement', 'target_held': True, 'no_retry': True})
assert not OUT.exists()
OUT.mkdir()
write(OUT / 'ROOT-ONE.json', {'action': 'ONE_CURRENT02C0_BBF8_PUBLIC_CUSTODY_READ_ONLY', 'authority': 'Root delegated new-case terminal/archive then minimal actual cleanup read using existing tools', 'head': HEAD, 'creation': creation, 'no_effects_or_private_payloads': True, 'no_old_case_facts': True, 'no_retry': True})
write(OUT / 'source-before.json', before)
write(OUT / 'tool-before.json', tb)
gate = h.load(tool / 'scripts/linux_gate.py', 'ddb_actual_gate')
link = gate.RouterLink.default('test')
assert link.target.name == 'test' and link.target.host == 'root@172.31.0.3'
old = load(CASE / 'v2-carried-read-deadline/capture_once.py', 'ddb_existing_read_assembly')
original_probe = (CASE / 'v3-current-case-disposition/native_readonly_probe.py').read_text(encoding='utf-8')
assert hashlib.sha256((CASE / 'v3-current-case-disposition/native_readonly_probe.py').read_bytes()).hexdigest() == '5eb91d8d67a9bb1b87960ad780378aeeaf7ee40390b2938d43b310256b7fca9f'
probe = original_probe.replace('12ff07ffcd71791b1d4dc32b4490254f241fb7f4', HEAD).replace('DIAG-P6-CORE-PORTAL-12FF-TEST-20261125--role-6d296398fd7ef79c581bee7a8cd9b5c7', creation['run']).replace('DEV, INO = 19, 23074372', f"DEV, INO = {creation['dev']}, {creation['ino']}")
left = ast.parse(original_probe)
right = ast.parse(probe)
changed = [getattr(x, 'targets', None) for x, y in zip(left.body, right.body, strict=True) if ast.dump(x, include_attributes=False) != ast.dump(y, include_attributes=False)]
assert len(changed) == 3
assert {ast.unparse(x) for group in changed for x in group} == {'HEAD', 'RUN', '(DEV, INO)'}
code = 3
try:
    witness = gate.check_target(link, OUT, process_witness=True)
    write(OUT / 'same-call-target-witness.json', witness)
    tree = ast.parse(old.assemble(witness, contract))
    node = next((x for x in tree.body if isinstance(x, ast.Assign) and any((isinstance(n, ast.Name) and n.id == 'SOURCES' for n in x.targets))))
    modules = ast.literal_eval(node.value)
    modules['probe'] = ast.unparse(ast.parse(probe))
    node.value = ast.parse(repr(modules), mode='eval').body
    program = ast.unparse(ast.fix_missing_locations(tree)).encode('utf-8')
    compile(program, '<existing-current-ddb-reader>', 'exec')
    command, codec = h.transport(program, gate.ROUTER_PYTHON)
    (OUT / 'native-program.py.txt').write_bytes(program)
    write(OUT / 'command-metadata.json', {'chars': len(command), 'program_sha256': hashlib.sha256(program).hexdigest(), 'codec': codec, 'probe_changed_global_values_only': True})
    code, raw = link.remote(command, cwd=OUT, timeout_s=15, log=OUT / 'native-public.log')
    (OUT / 'stdout.txt').write_text(raw, encoding='utf-8', newline='\n')
    if code == 0:
        facts = json.loads(raw)
        assert facts['source_head'] == HEAD and facts['run'] == creation['run']
        assert (facts['dev'], facts['ino']) == (creation['dev'], creation['ino'])
        write(OUT / 'public-facts.json', facts)
        print(json.dumps({'exit': 0, 'facts': str(OUT / 'public-facts.json'), 'keys': list(facts)}))
finally:
    after = q.receipt.ident(SOURCE)
    ta = q.receipt.ident(tool)
    write(OUT / 'source-after.json', after)
    write(OUT / 'tool-after.json', ta)
    write(OUT / 'RESULT.json', {'decision_consumed': True, 'exit': code, 'head': HEAD, 'creation': creation, 'source_held': q.receipt.unchanged(before, after), 'tool_source_held': q.receipt.unchanged(tb, ta), 'effects': False})
    arc, digest = q.archive_logs(OUT, SOURCE, LABEL)
    write(OUT / 'ARCHIVE.json', {'archive': str(arc), 'sha256': digest})
raise SystemExit(code)
