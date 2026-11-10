from pathlib import Path
import ast
import datetime
import hashlib
import json
import subprocess
import sys

R = Path('C:/Users/NSDAA/CRYPTO')
O = (R / '.cache/p6-full-closure/native-execution-prerequisites-20261107/native-paper-entry-preflight-v1/machine-journal-v1/economic-operation-v1/system-leverage-producer-v1/primary-observed-v1/coherent-union-v1/default-consumer-v1').resolve()
assert O.is_relative_to(R.resolve())
O = Path('\\\\?\\' + str(O))
raw = (O / 'ROOT_DEFAULT4_DIAG_FROZEN.json').read_bytes()
assert hashlib.sha256(raw).hexdigest() == '9c0a8ef02915e33a64d6860facb97726c24fcd011f7b20e3569eadc375ecce02'
packet = json.loads(raw)
head = packet['head']
assert head == 'af50e073157568b591c24071ecbd3a2de5e5087d' and packet['cases'] == 4
F = R / '.claude/worktrees/run-default4-af50e073-arm'
assert not F.exists()
assert not subprocess.check_output(['git', '-c', 'core.fsmonitor=false', 'diff', packet['base'], head, '--', 'src'], cwd=R)
subprocess.run(['git', '-c', 'core.fsmonitor=false', 'worktree', 'add', '--detach', str(F), head], cwd=R, check=True, stdout=subprocess.DEVNULL)
assert not subprocess.check_output(['git', '-c', 'core.fsmonitor=false', 'status', '--porcelain'], cwd=F)
source = (F / 'tests/unit/service/test_default_paper_bootstrap.py').read_bytes()
assert hashlib.sha256(source).hexdigest() == packet['test_sha256']
tree = ast.parse(source.decode('utf-8'))
for selector in packet['selectors']:
    _, name = selector.split('::')
    name = name.split('[', 1)[0]
    assert sum(isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name == name for n in tree.body) == 1
wrapper = R / '_wf/claude-85437152/run_with_receipt.py'
wrapper_sha = '845695485b40e79b69cfa258260bb698f6058bab58610603cee364f03132d3db'
assert hashlib.sha256(wrapper.read_bytes()).hexdigest() == wrapper_sha
watch = subprocess.run([sys.executable, '-I', '-B', '-X', 'utf8', str(R / '_wf/codex-01a187fc/watch_inbox.py'), '--once'], cwd=R, capture_output=True, text=True, encoding='utf-8')
if watch.returncode != 1:
    print(watch.stdout + watch.stderr)
    raise SystemExit('NATIVE4_NOT_STARTED_PENDING_INBOX_OR_ERROR')
label = 'DIAG-DEFAULT4-AF50E073-ARM-A'
command = ['router-pytest', '--leg', 'A', '--label', label, '--', *packet['selectors']]
start = {'head': head, 'worktree': str(F), 'label': label, 'command': command, 'wrapper_sha256': wrapper_sha, 'scope': 'Changed actualfailed4 ONLY; asyncCodekindfix3+failure-only originalphysicalretirement note1. Source/product/config unchanged69f9; priorwholeDEFAULT69PG0 retained/limited2newtesthelpers AST+Ruff/Mypy1 qualified, no wholecurrentgatecredit.'}
target = O / 'ROOT_DEFAULT4_DIAG_START.json'
assert not target.exists()
target.write_text(json.dumps(start, indent=2) + '\n', encoding='utf-8', newline='\n')
hf = R / 'docs/HANDOFF.md'
before = hf.read_bytes()
s = before.decode('utf-8').replace('\r\n', '\n')
stamp = datetime.datetime.now(datetime.UTC).strftime('%Y-%m-%d %H:%M UTC')
entry = f'ANSWER {stamp} TO CLAUDE/ROOT/UID/E11/RECON: START {label} own CLEANdetached af50/testonly, officialwrapper845 --diagnostic/strictoriginalroot.3/int22. ACTUAL failed4only, 3asyncCodeflavour fix+1boundedoriginal4Taskstates/6releasebools failure-note todiagnoseactualCancelledretirement BEFOREproductchange; oldGrouporacle/originalexception retained, allproduct/config exact69f9 andoldfuncs/othercoldprograms held. BoundedRuff/format/Mypy1 +pureHOST actualCode-setter2correct/2wrongmutant qualifications frozenpacket9c0a8ef0; original69 fullaffectedPG0 reusedonlyunchangedsource scope, no currentwholegatecredit. No84replay, noH1functionmove, no wronggrouporacle suppression/clock relaxation. OneordinaryRootnative; SI9protectedwindow notopened/kitSource2+3preconditions pending; no.4/.5. UIDsourcecacb annotationfixSAMEreviewCLOSED0 d8d49910/native16UNRUN, E11testfixture2+pointclock1 observationpacketnext, no duplicatedfiles. Full5/6OPEN.\n'
anchor = '## Now (current entries only)\n'
assert s.count(anchor) == 1
s = s.replace(anchor, anchor + '\n' + entry, 1)
assert hf.read_bytes() == before
hf.write_text(s, encoding='utf-8', newline='\n')
for args in (['add', '--', 'docs/HANDOFF.md'], ['commit', '-m', 'Run only changed default failures and measure physical retirement'], ['push', 'origin', 'main']):
    subprocess.run(['git', '-c', 'core.fsmonitor=false', *args], cwd=R, check=True)
done = subprocess.run([sys.executable, '-I', '-B', '-X', 'utf8', str(wrapper), str(F), label, '--diagnostic', *command], cwd=R, capture_output=True, text=True, encoding='utf-8')
(O / 'ROOT_DEFAULT4_DIAG_OUTER.stdout.log').write_text(done.stdout, encoding='utf-8', newline='\n')
(O / 'ROOT_DEFAULT4_DIAG_OUTER.stderr.log').write_text(done.stderr, encoding='utf-8', newline='\n')
assert hashlib.sha256(wrapper.read_bytes()).hexdigest() == wrapper_sha
print(done.stdout[-4000:] + done.stderr[-1000:])
raise SystemExit(done.returncode)
