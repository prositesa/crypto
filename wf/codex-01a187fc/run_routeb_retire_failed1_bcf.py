from pathlib import Path
import ast
import datetime
import hashlib
import json
import subprocess
import sys

R = Path('C:/Users/NSDAA/CRYPTO')
B = R / '.cache/p6-full-closure/claude-si9-operating-inventory-20261109/route-b'
raw = (B / 'UID_RETIRE_NAMES_FIXED_FROZEN.json').read_bytes()
assert hashlib.sha256(raw).hexdigest() == 'eadc46f7bcc2281df0f64fffe8afd3380a8731dffd881046cfd9a086fb6375c4'
packet = json.loads(raw)
head = packet['head']
assert head == 'bcfdeb5b693ce5e25fe0ed7d8bd30f6b1b6510b3'

def git(*args: str, cwd: Path = R) -> bytes:
    return subprocess.check_output(['git', '-c', 'core.fsmonitor=false', *args], cwd=cwd)

for name, expected in packet['files'].items():
    code = git('show', head + ':' + name)
    assert hashlib.sha256(code).hexdigest() == expected['sha256']
    assert Path(expected['path']).read_bytes() == code
path = 'tests/unit/deploy/test_si9_route_b_controls.py'
old = ast.parse(git('show', packet['base'] + ':' + path).decode('utf-8'))
new = ast.parse(git('show', head + ':' + path).decode('utf-8'))
fn = next(n for n in new.body if isinstance(n, ast.FunctionDef) and n.name == '_si9b_retire')
foreign = next(n for n in fn.body if isinstance(n, ast.Assign) and any(isinstance(t, ast.Name) and t.id == 'foreign' for t in n.targets))
assert isinstance(foreign.value, ast.IfExp)
sorted_call = foreign.value.orelse
assert isinstance(sorted_call, ast.Call) and isinstance(sorted_call.func, ast.Name) and sorted_call.func.id == 'sorted'
set_call = sorted_call.args[0]
assert isinstance(set_call, ast.Call) and isinstance(set_call.func, ast.Name) and set_call.func.id == 'set'
foreign.value.orelse = set_call.args[0]
assert ast.dump(new, include_attributes=False) == ast.dump(old, include_attributes=False)
selector = packet['failed_selector']
assert selector == path + '::test_retire_refuses_a_same_shape_replacement_before_any_effect_and_keeps_it'
assert sum(isinstance(n, ast.FunctionDef) and n.name == selector.split('::')[1] for n in old.body) == 1
assert hashlib.sha256(Path(packet['tables']['path']).read_bytes()).hexdigest() == 'f2ddf4392273c50f7a68a03e78035861810039edc1015aed27f3edf434841bba'
F = R / '.claude/worktrees/run-routeb-bcf-current'
assert not F.exists()
subprocess.run(['git', '-c', 'core.fsmonitor=false', 'worktree', 'add', '--detach', str(F), head], cwd=R, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
assert not git('status', '--porcelain', cwd=F)
for name, expected in packet['files'].items():
    assert hashlib.sha256((F / name).read_bytes()).hexdigest() == expected['sha256']
wrapper = R / '_wf/claude-85437152/run_with_receipt.py'
wrapper_sha = '845695485b40e79b69cfa258260bb698f6058bab58610603cee364f03132d3db'
assert hashlib.sha256(wrapper.read_bytes()).hexdigest() == wrapper_sha
poll = subprocess.run([sys.executable, '-I', '-B', '-X', 'utf8', str(R / '_wf/codex-01a187fc/watch_inbox.py'), '--once'], cwd=R, capture_output=True, text=True, encoding='utf-8')
if poll.returncode != 1:
    print(poll.stdout + poll.stderr)
    raise SystemExit('INBOX_NOT_EMPTY_NATIVE_NOT_STARTED')
label = 'DIAG-SI9B-RETIRE1-BCFDEB5B-ARM-A'
assert not (R / '.cache/integration/receipts' / (label + '.json')).exists()
start = {'head': head, 'tree': packet['tree'], 'worktree': str(F), 'label': label, 'selector': selector, 'proof': 'Root independently inverted sorted(set(original three guard joins)) and whole testmodule AST equals637; all5file Git hashes match frozen packet; exact original strict failed1 unchanged.', 'current_readiness': 'supplier bounded2statics GREEN/current637 PG0 reused ONLY unchanged input scope; current bcf full61 affected qualification remains pending; diagnostic not ready', 'queue': 'Recon actual3 terminal/removed explicitlyreleased .3; Root nextfailed1 reservation; protectedwindowNOTOPEN'}
(B / 'ROOT_ROUTE_B_BCF_FAILED1_START.json').write_text(json.dumps(start, indent=2) + '\n', encoding='utf-8', newline='\n')
hf = R / 'docs/HANDOFF.md'
before = hf.read_bytes()
text = before.decode('utf-8').replace('\r\n', '\n')
stamp = datetime.datetime.now(datetime.UTC).strftime('%Y-%m-%d %H:%M UTC')
entry = f'ANSWER {stamp} TO UID/E11/RECON: Root exacttinybcfdeb5b6/tree861181bed3 fixed-delta SAMEbatch source review0: fullmodule inverse afterremovingONLY sortedset wrapper equals637, threeguards/order/asserts exact, native135/pinda70b272; bounded2statics andall5actualGit hashes qualified. START {label} official845 --diagnostic ownclean frozen run-routeb-bcf-current ONLY originalfailed1 strictsame-shapereplacement, no60replay/guardororaclewaiver. No currentwholePG/gate claim: bcf61-path qualification follows, original637 PG0/actual60P1F retained. Recon3actualGREEN/removed released.3; noProtectedroles/window oruseract. E11 maymakeONEpreexecutionSTAGE1 refreeze oncurrentSource because NOactualinitialACK/transport/prepare/U1 occurred; preserveb11oldmanifesthistorical, unchanged01/tar, finalbindsnewrawsha; onceactualACK/transportheldimmutable. Full5/6OPEN.\n'
anchor = '## Now (current entries only)\n'
assert text.count(anchor) == 1
text = text.replace(anchor, anchor + '\n' + entry, 1)
assert hf.read_bytes() == before
hf.write_text(text, encoding='utf-8', newline='\n')
for args in (['diff', '--check'], ['add', '--', 'docs/HANDOFF.md'], ['commit', '-m', 'Qualify exact retirement diagnostic fix and run original failed case'], ['push', 'origin', 'main']):
    subprocess.run(['git', '-c', 'core.fsmonitor=false', *args], cwd=R, check=True)
done = subprocess.run([sys.executable, '-I', '-B', '-X', 'utf8', str(wrapper), str(F), label, '--diagnostic', 'router-pytest', '--leg', 'A', '--label', label, '--', selector], cwd=R, capture_output=True, text=True, encoding='utf-8')
(B / 'ROOT_ROUTE_B_BCF_FAILED1_OUTER.stdout.log').write_text(done.stdout, encoding='utf-8', newline='\n')
(B / 'ROOT_ROUTE_B_BCF_FAILED1_OUTER.stderr.log').write_text(done.stderr, encoding='utf-8', newline='\n')
assert hashlib.sha256(wrapper.read_bytes()).hexdigest() == wrapper_sha
print(done.stdout[-4500:] + done.stderr[-1500:])
raise SystemExit(done.returncode)
