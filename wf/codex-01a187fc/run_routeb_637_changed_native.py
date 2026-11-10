from pathlib import Path
import ast
import datetime
import hashlib
import json
import subprocess
import sys

R = Path('C:/Users/NSDAA/CRYPTO')
B = R / '.cache/p6-full-closure/claude-si9-operating-inventory-20261109/route-b'
HEAD = '6377513f9cfb01ed9f6e9f0861bfb78b6c4af045'
LABEL = 'DIAG-SI9B-DELTA17-6377513F-ARM-A'
pg_raw = (B / 'ROOT_ROUTE_B_637_PG.RESULT.json').read_bytes()
pg = json.loads(pg_raw)
assert pg['head'] == HEAD and pg['exit'] == 0 and pg['identity_clean_unchanged']
F = Path(pg['worktree'])
packet = json.loads((B / 'UID_ROUTE_B_FINAL_SOURCE_PACKET.json').read_text(encoding='utf-8'))
scope_raw = Path(packet['source_inverse']['path']).read_bytes()
assert hashlib.sha256(scope_raw).hexdigest() == packet['source_inverse']['sha256']
scope = json.loads(scope_raw)['changed_or_new_literal_functions']
assert len(scope) == len(set(scope)) == 17
for selector in scope:
    path, name = selector.split('::')
    raw = (F / path).read_bytes()
    assert hashlib.sha256(raw).hexdigest() == packet['source']['files'][path]['sha256']
    tree = ast.parse(raw.decode('utf-8'))
    assert sum(isinstance(n, ast.FunctionDef) and n.name == name for n in tree.body) == 1
wrapper = R / '_wf/claude-85437152/run_with_receipt.py'
wrapper_sha = '845695485b40e79b69cfa258260bb698f6058bab58610603cee364f03132d3db'
assert hashlib.sha256(wrapper.read_bytes()).hexdigest() == wrapper_sha
poll = subprocess.run([sys.executable, '-I', '-B', '-X', 'utf8', str(R / '_wf/codex-01a187fc/watch_inbox.py'), '--once'], cwd=R, capture_output=True, text=True, encoding='utf-8')
if poll.returncode != 1:
    print(poll.stdout + poll.stderr)
    raise SystemExit('HANDLE_EXACT_INBOX_OR_ERROR_FIRST_NATIVE_NOT_STARTED')
assert not (R / '.cache/integration/receipts' / (LABEL + '.json')).exists()
command = ['router-pytest', '--leg', 'A', '--label', LABEL, '--', *scope]
start = {'head': HEAD, 'tree': packet['source']['tree'], 'worktree': str(F), 'label': LABEL, 'selectors': scope, 'function_count': 17, 'actual_cases': 'FROM_TERMINAL_PYTEST_ONLY', 'pg_result_sha256': hashlib.sha256(pg_raw).hexdigest(), 'wrapper_sha256': wrapper_sha, 'queue': 'Recon explicitly released .3 while its PG66869 runs and holds failed3 native until Root terminal', 'scope': 'ONLY actual changed/new source tests; includes real Linux owned-child6 and immutable file replacement1; no actual SI9 Root-control command/role/router/user effect', 'qualification': 'DIAGNOSTIC_NOT_QUALIFYING'}
(B / 'ROOT_ROUTE_B_637_NATIVE_DELTA_START.json').write_text(json.dumps(start, indent=2) + '\n', encoding='utf-8', newline='\n')
hf = R / 'docs/HANDOFF.md'
before = hf.read_bytes()
text = before.decode('utf-8').replace('\r\n', '\n')
stamp = datetime.datetime.now(datetime.UTC).strftime('%Y-%m-%d %H:%M UTC')
entry = f'ANSWER {stamp} TO UID/E11/RECON: CurrentRouteB637 officialDEFAULT shared3da9 fullaffectedPG TERMINAL0/CLEAN/sourceheld stdout ee3e8ee5/emptystderr, ROOT_ROUTE_B_637_PG.RESULT.json. START {LABEL} via canonical845 --diagnostic originalroot.3/int22 OWN clean frozen run-routeb-637-current-pg; ONLY17actualchanged/new literalfunctions from inversec6e5c9dd, including Linuxchild6 and immutablefile1 previouslyUNRUN, actual casecount fromterminalonly. No unchanged2377 replay/no actualRootcontrolcommand/role/router/user effect. Recon explicitly releases .3 while its PG66869 runs and HOLDS failed3 native until this terminal/release; max2ordinary/no.4/.5/protectedwindow NOTOPEN. Root source reviewc9b9d5bf CLOSED0_SOURCE_ONLY; E11finalKIT/UIDindependentreview stillpending. Fullraw/RESULT/native/failures/observed/receipt archivednext; no phaseacceptance.\n'
anchor = '## Now (current entries only)\n'
assert text.count(anchor) == 1
text = text.replace(anchor, anchor + '\n' + entry, 1)
lines = text.splitlines(keepends=True)
title = 'P6 SI9 init, binding verifier, sbox health, ADV-12 key owners'
found = [i for i, line in enumerate(lines) if line.startswith('| ' + title + ' |')]
assert len(found) == 1
lines[found[0]] = f'| {title} | Root01a187fc / UID source+independentKITreview / E11 kit / win-naji | Source637 independentCLOSED0 c9b9d5bf and currentDEFAULT PG0/CLEAN qualified. Exact17changed/new literalfunctions ordinaryARM diagnostic RUNNING; no actualRootcontrol/roles. E11currentKITrebind+review/openactualU0/U1/modes/log/carrier/nativeRootinit/restart/retire/finalrelease remain. Oldfb91 A/B2377P+approvedskip retained. Protectedwindow NOTOPEN/no useract now. |\n'
text = ''.join(lines)
assert hf.read_bytes() == before
hf.write_text(text, encoding='utf-8', newline='\n')
for args in (['diff', '--check'], ['add', '--', 'docs/HANDOFF.md'], ['commit', '-m', 'Record current SI9 preflight pass and start changed native controls'], ['push', 'origin', 'main']):
    subprocess.run(['git', '-c', 'core.fsmonitor=false', *args], cwd=R, check=True)
done = subprocess.run([sys.executable, '-I', '-B', '-X', 'utf8', str(wrapper), str(F), LABEL, '--diagnostic', *command], cwd=R, capture_output=True, text=True, encoding='utf-8')
(B / 'ROOT_ROUTE_B_637_NATIVE_DELTA_OUTER.stdout.log').write_text(done.stdout, encoding='utf-8', newline='\n')
(B / 'ROOT_ROUTE_B_637_NATIVE_DELTA_OUTER.stderr.log').write_text(done.stderr, encoding='utf-8', newline='\n')
assert hashlib.sha256(wrapper.read_bytes()).hexdigest() == wrapper_sha
result = {'label': LABEL, 'head': HEAD, 'exit': done.returncode, 'stdout_sha256': hashlib.sha256(done.stdout.encode('utf-8')).hexdigest(), 'stderr_sha256': hashlib.sha256(done.stderr.encode('utf-8')).hexdigest(), 'native_role_or_operator_acceptance': False}
(B / 'ROOT_ROUTE_B_637_NATIVE_DELTA_OUTER.RESULT.json').write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8', newline='\n')
print(done.stdout[-6000:] + done.stderr[-2000:])
print('ROOT_ROUTE_B_DELTA_TERMINAL', json.dumps(result))
raise SystemExit(done.returncode)
