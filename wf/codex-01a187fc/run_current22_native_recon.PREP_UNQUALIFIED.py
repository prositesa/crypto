from pathlib import Path
import ast
import datetime
import hashlib
import json
import os
import subprocess
import sys

R = Path('C:/Users/NSDAA/CRYPTO')
O0 = R / '.cache/p6-full-closure/native-execution-prerequisites-20261107/native-paper-entry-preflight-v1/machine-journal-v1/economic-operation-v1/system-leverage-producer-v1/primary-observed-v1/coherent-union-v1/default-consumer-v1'
O = Path('\\\\?\\' + str(O0.resolve()))
HEAD = 'aeeb7adab514ffed9dcac964f52ef16a20250e2f'
LABEL = 'DIAG-CURRENT22-AEEB7ADA-ARM-A'
WRAPPER_SHA = '845695485b40e79b69cfa258260bb698f6058bab58610603cee364f03132d3db'
TOOL_SHA = '3da9edf5b6d2d97064aad9a93ee663cfe420ef5da864555a432aeb31927206d7'

def sha(raw):
    return hashlib.sha256(raw).hexdigest()

def git(*args, cwd=R, check=True):
    return subprocess.run(['git', '-c', 'core.fsmonitor=false', *args], cwd=cwd, check=check, capture_output=True, env={**os.environ, 'GIT_OPTIONAL_LOCKS': '0'}).stdout

def write_once(name, value):
    path = O / name
    assert not path.exists(), name
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n', encoding='utf-8', newline='\n')

raw = (O / 'RETIREMENT_FUNDING_FINAL_COHORT_PACKET.json').read_bytes()
assert sha(raw) == '95dd25f1f5a9883842efd937ccaed87463f2dfe9de2ee2c0c03d6f5a366e3069'
packet = json.loads(raw)
pg = json.loads((O / 'ROOT_CURRENT22_PG.RESULT.json').read_bytes())
assert pg['head'] == packet['head'] == HEAD and pg['exit'] == 0 and pg['identity_clean_and_unchanged']
assert pg['tool_sha256'] == TOOL_SHA
for stream in ('stdout', 'stderr'):
    assert sha((O / ('ROOT_CURRENT22_PG.' + stream + '.log')).read_bytes()) == pg[stream + '_sha256']
F = Path(pg['worktree'])
assert F == R / '.claude/worktrees/run-current22-aeeb7ada-arm'
assert git('rev-parse', 'HEAD', cwd=F).decode().strip() == HEAD
assert git('rev-parse', 'HEAD^{tree}', cwd=F).decode().strip() == packet['tree']
assert not git('status', '--porcelain', cwd=F)
assert subprocess.run(['git', 'symbolic-ref', '-q', 'HEAD'], cwd=F, capture_output=True).returncode == 1
scope = packet['selected_scope']
assert scope['actual_cases'] == 22 and len(scope['selectors']) == 19
# Reuse Root's complete2563blob proof: exactHEAD/tree plus four selectedbytes; no PG/retest.
for path, row in scope['source_hashes_by_selected_file'].items():
    assert sha((F / path).read_bytes()) == row['sha256']
for selector in scope['selectors']:
    path, name = selector.split('::')
    name = name.split('[', 1)[0]
    assert sum(isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name == name for n in ast.parse((F / path).read_text(encoding='utf-8')).body) == 1
wrapper = R / '_wf/claude-85437152/run_with_receipt.py'
tool = R / '_wf/claude-85437152/pregate.py'
assert sha(wrapper.read_bytes()) == WRAPPER_SHA and sha(tool.read_bytes()) == TOOL_SHA
poll = subprocess.run([sys.executable, '-I', '-B', '-X', 'utf8', str(R / '_wf/codex-01a187fc/watch_inbox.py'), '--once'], cwd=R, capture_output=True, text=True, encoding='utf-8')
assert poll.returncode == 1 and 'nothing new' in poll.stdout, 'Handle actual pending inbox before native; never ACK here'
assert not (R / '.cache/integration/receipts' / (LABEL + '.json')).exists()
command = ['router-pytest', '--leg', 'A', '--label', LABEL, '--', *scope['selectors']]
argv = [sys.executable, '-I', '-B', '-X', 'utf8', str(wrapper), str(F), LABEL, '--diagnostic', *command]
write_once('RECON_CURRENT22_NATIVE_START.json', {'head': HEAD, 'tree': packet['tree'], 'worktree': str(F), 'label': LABEL, 'command': command, 'wrapper_sha256': WRAPPER_SHA, 'PG_exit': 0, 'scope_cases': 22, 'scope_argv': 19, 'packet_sha256': sha(raw), 'target': 'root@172.31.0.3:int22 original', 'status': 'NATIVE_START_AUTHORIZED_NOT_RESULT', 'grade': 'DIAGNOSTIC_NOT_QUALIFYING; no fullphase/READY'})
hf = R / 'docs/HANDOFF.md'
before = hf.read_bytes()
s = before.decode('utf-8').replace('\r\n', '\n')
stamp = datetime.datetime.now(datetime.UTC).strftime('%Y-%m-%d %H:%M UTC')
entry = f'ANSWER {stamp} Recon /root/recon_takeover successor TO ROOT/UID/E11: EXISTINGCURRENT22 officialDEFAULT PG terminalEXIT0/CLEAN/sourceaeeb+tool3da9 held (RESULT19e96048/stdout65b9857e/emptystderr); noPGreplay. START {LABEL} on SAME OWNdetached run-current22-aeeb7ada-arm via canonicalwrapper845 --diagnostic, originalroot.3/int22,19literalargv/22actualcases EXACTpacket95dd: retirement3+Domainfailed/new/ctor16+Fundingfailed2+genuineServicePOINTdiagnostic1. No84/3/38/35passedreplay, no-x, no Sourcechanges/budget/Clockwaiver. CurrentPOINT441..450/raise452 ONLY qualified, staleCUTmapperUNQUALIFIED/preFULLcauseUNKNOWN. ProtectedSI9window notopened; no.4/.5, max2ordinary. WholeSource95dd/selected4hash/AST andpriorRoot2563table reused, PGnotrepeated; finalsourcebatchreviewsclosed. Fullraw/receipt/groups/failurecause andmainHFsame-stepafterterminal. No READY/default/trading/full5/6 acceptance.\n'
anchor = '## Now (current entries only)\n'
assert s.count(anchor) == 1
s = s.replace(anchor, anchor + '\n' + entry, 1)
lines = s.splitlines(keepends=True)
states = {
 'P5 current PAPER consumer integration': 'Currentaeeb cohort PG EXIT0/CLEAN/tool3da9; Recon successor executes exact22 on ownDETACHEDfrozenW via wrapper845diagnostic. Retirement3/Domain16/Funding2/genuinePOINT1 only; source95dd held, old84+3+38+35 retained, no fullphase/default claim.',
 'P5 checked terminal market copy': 'Exactcacb inaeeb SOURCEreviewd8d49910/currentPGGREEN. Onlyfailed/new/ctor16 RUNNING within22; actual35oldpasses retained, no47whole/performance acceptance.',
 'P5 funding issued-cut/current-root pairing (PR162/final train)': 'Exact581 legalfixture2+existinggenuineServicePOINTobserver inaeeb; currentPGGREEN. Failed2+changedgenuine1 RUNNING; old38held, POINTclauseUNKNOWN/preFULL, CUTmapperUNQUALIFIED/noClockcausefix.'}
for title, state in states.items():
    found = [i for i, line in enumerate(lines) if line.startswith('| ' + title + ' |')]
    assert len(found) == 1
    lines[found[0]] = f'| {title} | Recon /root/recon_takeover successor /win-naji; Rootfinalqueue | {state} |\n'
s = ''.join(lines)
summary = next(line for line in s.splitlines() if line.startswith('- '))
s = s.replace(summary, '- الفحص الساكن الحالي نجح بثبات المصدر؛ بدأ Recon تشغيل الحالات22 المتبقية فقط على الشجرة المنفصلة aeeb، دون إعادة الناجح. لا قبول تشغيلي أو إغلاق للمرحلتين مستنتج.', 1)
assert not git('diff', '--cached', '--name-only') and not git('status', '--porcelain')
assert hf.read_bytes() == before
hf.write_text(s, encoding='utf-8', newline='\n')
for args in (['add', '--', 'docs/HANDOFF.md'], ['commit', '-m', 'Record current qualification and start exact remaining native twenty-two'], ['push', 'origin', 'main']):
    subprocess.run(['git', '-c', 'core.fsmonitor=false', *args], cwd=R, check=True)
stdout_path, stderr_path = O / 'RECON_CURRENT22_NATIVE_OUTER.stdout.log', O / 'RECON_CURRENT22_NATIVE_OUTER.stderr.log'
assert not stdout_path.exists() and not stderr_path.exists()
with stdout_path.open('wb') as stdout, stderr_path.open('wb') as stderr:
    child = subprocess.Popen(argv, cwd=R, stdout=stdout, stderr=stderr)
    write_once('RECON_CURRENT22_NATIVE_PROCESS.json', {'workflow_pid': os.getpid(), 'wrapper_pid': child.pid, 'label': LABEL, 'head': HEAD, 'status': 'RUNNING', 'argv': argv})
    print('CURRENT22_NATIVE_RUNNING', child.pid, LABEL, flush=True)
    code = child.wait()
assert sha(wrapper.read_bytes()) == WRAPPER_SHA and sha(tool.read_bytes()) == TOOL_SHA
write_once('RECON_CURRENT22_NATIVE_OUTER_RESULT.json', {'exit': code, 'head': HEAD, 'label': LABEL, 'stdout_sha256': sha(stdout_path.read_bytes()), 'stderr_sha256': sha(stderr_path.read_bytes()), 'source_clean_after': not git('status', '--porcelain', cwd=F), 'head_after': git('rev-parse', 'HEAD', cwd=F).decode().strip(), 'task': 'OUTER_TERMINAL_ARCHIVE_FULL_NATIVE_NEXT'})
print('CURRENT22_NATIVE_OUTER_TERMINAL', code, flush=True)
raise SystemExit(code)
