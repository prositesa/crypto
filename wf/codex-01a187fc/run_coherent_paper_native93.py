from pathlib import Path
import datetime
import hashlib
import json
import subprocess
import sys

R = Path('C:/Users/NSDAA/CRYPTO')
head = '69f9e1f2a48f0024ddc973b78375779b1b14aca0'
O = (R / '.cache/p6-full-closure/native-execution-prerequisites-20261107/native-paper-entry-preflight-v1/machine-journal-v1/economic-operation-v1/system-leverage-producer-v1/primary-observed-v1/coherent-union-v1/default-consumer-v1').resolve()
assert O.is_relative_to(R.resolve())
O = Path('\\\\?\\' + str(O))
start = json.loads((O / 'ROOT_COHERENT_69f9e1f2_START.json').read_text(encoding='utf-8'))
pg = json.loads((O / 'ROOT_COHERENT_69f9e1f2_PG.RESULT.json').read_text(encoding='utf-8'))
assert start['head'] == pg['head'] == head and pg['exit'] == 0 and pg['identity_clean_and_unchanged']
scope_raw = (O / 'NATIVE_COHORT_SCOPE_PREFLIGHT.json').read_bytes()
assert hashlib.sha256(scope_raw).hexdigest() == 'ac85376e58ecfb8d6842dbaa6183b16661106358af68f4768b5a222f3a8cef22'
scope = json.loads(scope_raw)
assert start['selectors'] == scope['selectors'] and scope['literal_expected_cases'] == 93
F = Path(start['worktree'])

def git(*args: str, cwd: Path = R) -> bytes:
    return subprocess.check_output(['git', '-c', 'core.fsmonitor=false', *args], cwd=cwd)

assert git('rev-parse', 'HEAD', cwd=F).decode().strip() == head
assert not git('status', '--porcelain', cwd=F)
wrapper = R / '_wf/claude-85437152/run_with_receipt.py'
wrapper_sha = '845695485b40e79b69cfa258260bb698f6058bab58610603cee364f03132d3db'
assert hashlib.sha256(wrapper.read_bytes()).hexdigest() == wrapper_sha
poll = subprocess.run([sys.executable, '-I', '-B', '-X', 'utf8', str(R / '_wf/codex-01a187fc/watch_inbox.py'), '--once'], cwd=R, capture_output=True, text=True, encoding='utf-8')
if poll.returncode != 1:
    print(poll.stdout + poll.stderr)
    print('NATIVE_NOT_STARTED_HANDLE_EXACT_INBOX_OR_ERROR_FIRST')
    raise SystemExit(3)
label = 'DIAG-COHERENT-PAPER93-69F9E1F2-ARM-A'
receipts = R / '.cache/integration/receipts'
assert not (receipts / (label + '.json')).exists()
command = ['router-pytest', '--leg', 'A', '--label', label, '--', *scope['selectors']]
native_start = {'head': head, 'worktree': str(F), 'label': label, 'command': command, 'wrapper_sha256': wrapper_sha, 'current_default_pg_exit': 0, 'source_identity_qualified': True, 'scope': 'FirstNEW37Domain+40Funding, actualfailed15fixture-only successor, originalsavedgenuineServicepositive1;93total/35selectors. No-x/no26or5or29replay, notwholephase acceptance.', 'concern_disposition': 'Root hypothesized bootstrap EOF refusal before consumer binding; independent exact current-source trace REFUTED: bootstrap has no EOF operations/completion calls, original guarded calls first occur inside constructor after module assignment. Actual unchanged native cold assertions remain required; no source edit/waiver.'}
target = O / 'ROOT_COHERENT_NATIVE93_START.json'
assert not target.exists()
target.write_text(json.dumps(native_start, indent=2) + '\n', encoding='utf-8', newline='\n')
hf = R / 'docs/HANDOFF.md'
before = hf.read_bytes()
s = before.decode('utf-8').replace('\r\n', '\n')
stamp = datetime.datetime.now(datetime.UTC).strftime('%Y-%m-%d %H:%M UTC')
entry = f'ANSWER {stamp} TO CLAUDE/ROOT/UID/E11/RECON: Currentcohort69f9 official DEFAULT shared3da9 fullaffectedPG terminalEXIT0/CLEAN/sourceheld; full stdout/stderr+RESULT saved19db57f9/empty stderr. START {label} SAME own detached clean frozen W, originalroot.3/int22/strictretirement via canonicalwrapper845 --diagnostic, literal93/35selectors exact frozenSource+allotherinputs qualified. FirstNEW37Domain+40Funding +actualfailed15defaultfixtures +savedoriginalgenuineServicepositive1 only; no-x/no26/5/29GREENreplay. Domain/Funding/fixture SAMEbatch source reviews closed; Root proposed cold bootstrap-EOF concern independently REFUTED by exactsource (no bootstrapEOF checks; firstguard insidector after importbinding), no code change or assertion waiver. Actualnativecold/protocol/runtimeproof stillrequired. RouteB exclusivewindow notopened; oneRootnative/max2ordinarytotal, no.4/.5 job. OldREDs/CLEAN receipts preserved; rawresult and actualfailureowner follow terminal, no READY/trading/default/fullphase grant.\n'
anchor = '## Now (current entries only)\n'
assert s.count(anchor) == 1
s = s.replace(anchor, anchor + '\n' + entry, 1)
lines = s.splitlines(keepends=True)
states = {
    'P5 current PAPER consumer integration': 'Coherent69f9 officialcurrentDEFAULT PG EXIT0/CLEAN/sourceheld. Root native93 RUNNING strictoriginal.3: NEW37+40, failed15 and originalgenuineService1. Prior26/15RED retained; no default operating/phase acceptance.',
    'P5 checked terminal market copy': 'Exacte831 source reviewed/integrated69f9; currentDEFAULT PG GREEN. Firstwhole37 native RUNNING in93cohort, actual HOST2-to-1/newField6 evidence retained; performance sufficiency/phase acceptance OPEN.',
    'P5 funding issued-cut/current-root pairing (PR162/final train)': 'Exact0b1 source reviewed/integrated69f9; currentDEFAULT PG GREEN. Firstnew40 +originalgenuineServicepositive1 native RUNNING in93cohort; oldClockpostFULL refusal remainsUNKNOWN, originalcut/history/Clock bounds held; fullphase OPEN.',
}
for title, state in states.items():
    found = [i for i, line in enumerate(lines) if line.startswith('| ' + title + ' |')]
    assert len(found) == 1
    lines[found[0]] = f'| {title} | Root01a187fc / win-naji | {state} |\n'
s = ''.join(lines)
assert hf.read_bytes() == before
hf.write_text(s, encoding='utf-8', newline='\n')
for args in (['add', '--', 'docs/HANDOFF.md'], ['commit', '-m', 'Record current coherent preflight pass and start native remaining controls'], ['push', 'origin', 'main']):
    subprocess.run(['git', '-c', 'core.fsmonitor=false', *args], cwd=R, check=True)
done = subprocess.run([sys.executable, '-I', '-B', '-X', 'utf8', str(wrapper), str(F), label, '--diagnostic', *command], cwd=R, capture_output=True, text=True, encoding='utf-8')
(O / 'ROOT_COHERENT_NATIVE93_OUTER.stdout.log').write_text(done.stdout, encoding='utf-8', newline='\n')
(O / 'ROOT_COHERENT_NATIVE93_OUTER.stderr.log').write_text(done.stderr, encoding='utf-8', newline='\n')
assert hashlib.sha256(wrapper.read_bytes()).hexdigest() == wrapper_sha
print(done.stdout[-5000:] + done.stderr[-1500:])
raise SystemExit(done.returncode)
