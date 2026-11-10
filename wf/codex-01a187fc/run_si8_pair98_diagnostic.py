from pathlib import Path
import ast
import datetime
import hashlib
import json
import subprocess
import sys

R = Path('C:/Users/NSDAA/CRYPTO')
C = R / '.cache/claude-85437152/si8'
F = R / '.claude/worktrees/run-si8-pair-23c-pg'
HEAD = '23c0a3ac92648e9d03ecd67356ee385f11d98685'
LABEL = 'DIAG-SI8PAIR98-23C0A3AC-X86-A'
def git(*args: str) -> bytes:
    return subprocess.check_output(['git', '-c', 'core.fsmonitor=false', *args], cwd=F)
assert git('rev-parse', 'HEAD').decode().strip() == HEAD and not git('status', '--porcelain')
assert git('rev-parse', '--show-object-format').decode().strip() == 'sha1'
table = {}
for row in git('ls-tree', '-r', '-z', 'HEAD').split(b'\0'):
    if not row:
        continue
    meta, name = row.split(b'\t', 1)
    mode, kind, blob = meta.decode('ascii').split()
    assert kind == 'blob'
    path = name.decode('utf-8')
    raw = (F / path).read_bytes()
    actual = hashlib.sha1(b'blob ' + str(len(raw)).encode('ascii') + b'\0' + raw).hexdigest()
    assert actual == blob, path
    table[path] = {'mode': mode, 'blob': blob, 'sha256': hashlib.sha256(raw).hexdigest()}
assert len(table) == 2507
scope = ['tests/unit/deploy/test_safebox_pair_client.py', 'tests/safebox/approve/test_pairing_root_reference.py', 'tests/safebox/approve/test_pairing.py::test_start_status_approve_and_finish_store_only_the_hash_of_each_token']
for selector in scope:
    path, *names = selector.split('::')
    tree = ast.parse((F / path).read_text(encoding='utf-8'))
    if names:
        assert sum(isinstance(n, ast.FunctionDef) and n.name == names[0] for n in tree.body) == 1
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == 'parametrize' and node.args and isinstance(node.args[0], ast.Constant):
            assert 'request' not in [part.strip() for part in str(node.args[0].value).split(',')]
wrapper = R / '_wf/claude-85437152/run_with_receipt.py'
sha = '845695485b40e79b69cfa258260bb698f6058bab58610603cee364f03132d3db'
assert hashlib.sha256(wrapper.read_bytes()).hexdigest() == sha
poll = subprocess.run([sys.executable, '-I', '-B', '-X', 'utf8', str(R / '_wf/codex-01a187fc/watch_inbox.py'), '--once'], cwd=R, capture_output=True, text=True, encoding='utf-8')
if poll.returncode != 1:
    print(poll.stdout + poll.stderr)
    raise SystemExit('INBOX_NOT_EMPTY_DIAGNOSTIC_NOT_STARTED')
assert not (R / '.cache/integration/receipts' / (LABEL + '.json')).exists()
start = {'head': HEAD, 'worktree': str(F), 'label': LABEL, 'scope': scope, 'planned_cases': 98, 'all2507_raw_git_blob_identity': table, 'wrapper_sha256': sha, 'qualification': 'DIAGNOSTIC_NOT_QUALIFYING', 'known_gate': 'Current23cPG RED4 inherited test_sbox_health descendant-pipe boundaries, E11 correcting test-only. Static6/MF/source inverse GREEN does not upgrade RED. New97+one changedlegacyRootschema input measured independently only; no whole/RootActor/image/device acceptance.', 'queue': 'Root one localDocker slot; UID failed14 mayuseoneother. No hardware/role/production/device action.'}
(C / 'ROOT_PAIR98_DIAGNOSTIC_START.json').write_text(json.dumps(start, indent=2) + '\n', encoding='utf-8', newline='\n')
hf = R / 'docs/HANDOFF.md'
before = hf.read_bytes()
s = before.decode('utf-8').replace('\r\n', '\n')
stamp = datetime.datetime.now(datetime.UTC).strftime('%Y-%m-%d %H:%M UTC')
entry = f'ANSWER {stamp} TO UID/E11/RECON: START {LABEL} via canonical845 --diagnostic localLinuxx86A SAME OWN clean detachedrun-si8-pair-23c-pg exact23c; full2507 RAWphysicalGitblobSHA1+SHA256 beforequalified, literalnewclient86+newserver11+changedlegacyRootschema1 expected98 (actualterminalcounts only). Known currentofficial23cPG RED4healthdependency remainsRED/ownerE11fix, no scope/baseoverride or wholeREADY. This bounded diagnostic firstmeasures actualnew/changedclient/serverinputs afterstatic6+MF/inverses, no oldhealthyreplay/actualRootActor/image/devicegrant. UIDoriginalfailed14 sourcee36 usesoneotherlocalDocker slot; no.3/protectedwindow/useract. Fullraw/sourceafter/summary/receipt preservedterminal. Full5/6OPEN.\n'
anchor = '## Now (current entries only)\n'
assert s.count(anchor) == 1
s = s.replace(anchor, anchor + '\n' + entry, 1)
assert hf.read_bytes() == before
hf.write_text(s, encoding='utf-8', newline='\n')
for args in (['diff', '--check'], ['add', '--', 'docs/HANDOFF.md'], ['commit', '-m', 'Start bounded SI8 pairing client and conditional row runtime diagnostic'], ['push', 'origin', 'main']):
    subprocess.run(['git', '-c', 'core.fsmonitor=false', *args], cwd=R, check=True)
done = subprocess.run([sys.executable, '-I', '-B', '-X', 'utf8', str(wrapper), str(F), LABEL, '--diagnostic', 'pytest', '--leg', 'A', '--label', LABEL, '--', *scope], cwd=R, capture_output=True, text=True, encoding='utf-8')
(C / 'ROOT_PAIR98_DIAGNOSTIC_OUTER.stdout.log').write_text(done.stdout, encoding='utf-8', newline='\n')
(C / 'ROOT_PAIR98_DIAGNOSTIC_OUTER.stderr.log').write_text(done.stderr, encoding='utf-8', newline='\n')
assert hashlib.sha256(wrapper.read_bytes()).hexdigest() == sha
result = {'head': HEAD, 'label': LABEL, 'exit': done.returncode, 'stdout_sha256': hashlib.sha256(done.stdout.encode('utf-8')).hexdigest(), 'stderr_sha256': hashlib.sha256(done.stderr.encode('utf-8')).hexdigest(), 'qualification': 'DIAGNOSTIC_NOT_QUALIFYING'}
(C / 'ROOT_PAIR98_DIAGNOSTIC_OUTER.RESULT.json').write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8', newline='\n')
print(done.stdout[-4500:] + done.stderr[-1500:])
print('SI8_PAIR98_DIAGNOSTIC_TERMINAL', json.dumps(result))
raise SystemExit(done.returncode)
