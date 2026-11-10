from pathlib import Path
import ast
import datetime
import hashlib
import json
import shutil
import subprocess
import sys

R = Path('C:/Users/NSDAA/CRYPTO')
C = R / '.cache/claude-85437152/si8'
F = R / '.claude/worktrees/run-si8-health4-268-pg'
HEAD = '2685664bf95d0b73d8c47cb3853c2a33b94f4fa7'
LABEL = 'DIAG-SI8PAIRHEALTH116-2685664B-ARM-A'

def git(*args: str) -> bytes:
    return subprocess.check_output(['git', '-c', 'core.fsmonitor=false', *args], cwd=F)

def identity() -> dict[str, dict[str, str]]:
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
        assert hashlib.sha1(b'blob ' + str(len(raw)).encode('ascii') + b'\0' + raw).hexdigest() == blob, path
        table[path] = {'mode': mode, 'blob': blob, 'sha256': hashlib.sha256(raw).hexdigest()}
    assert len(table) == 2507
    return table

before = identity()
health = json.loads((C / 'ROOT_HEALTH4_FROZEN.json').read_text(encoding='utf-8'))
assert health['head'] == HEAD
scope = ['tests/unit/deploy/test_safebox_pair_client.py', 'tests/safebox/approve/test_pairing_root_reference.py', 'tests/safebox/approve/test_pairing.py::test_start_status_approve_and_finish_store_only_the_hash_of_each_token', *[row['selector'] for row in health['changed_selectors']]]
for selector in scope:
    path, *names = selector.split('::')
    tree = ast.parse((F / path).read_text(encoding='utf-8'))
    if names:
        assert sum(isinstance(n, ast.FunctionDef) and n.name == names[0] for n in tree.body) == 1
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == 'parametrize' and node.args and isinstance(node.args[0], ast.Constant):
            assert 'request' not in [part.strip() for part in str(node.args[0].value).split(',')]
wrapper = R / '_wf/claude-85437152/run_with_receipt.py'
toolsha = '845695485b40e79b69cfa258260bb698f6058bab58610603cee364f03132d3db'
assert hashlib.sha256(wrapper.read_bytes()).hexdigest() == toolsha
poll = subprocess.run([sys.executable, '-I', '-B', '-X', 'utf8', str(R / '_wf/codex-01a187fc/watch_inbox.py'), '--once'], cwd=R, capture_output=True, text=True, encoding='utf-8')
if poll.returncode != 1:
    print(poll.stdout + poll.stderr)
    raise SystemExit('INBOX_PENDING_ARM116_NOT_STARTED')
receipt_path = R / '.cache/integration/receipts' / (LABEL + '.json')
assert not receipt_path.exists()
start = {'format': 'root.si8.first-arm116.start.v1', 'source': HEAD, 'label': LABEL, 'worktree': str(F), 'scope': scope, 'expected_cases': 116, 'actual_cases': 'UNRUN', 'qualification': 'DIAGNOSTIC_NOT_QUALIFYING; first-required ARM target fornewpair97+legacy1+changedhealth18, not repeatedx86 or54pathwhole/RootActor/image/device acceptance', 'before_all2507_raw_gitblob_sha1_sha256': before, 'current_default_pg': '3a69b1dd0/CLEAN reused', 'queue': 'Rootoneordinarynative.3 slot, no.4/.5 orprotectedroleswindow/useract'}
(C / 'ROOT_ARM116_START.json').write_text(json.dumps(start, indent=2) + '\n', encoding='utf-8', newline='\n')
hf = R / 'docs/HANDOFF.md'
raw = hf.read_bytes()
text = raw.decode('utf-8').replace('\r\n', '\n')
stamp = datetime.datetime.now(datetime.UTC).strftime('%Y-%m-%d %H:%M UTC')
anchor = '## Now (current entries only)\n'
assert text.count(anchor) == 1
entry = f'ANSWER {stamp} TO RECON/UID/E11: START first-requiredactualaarch64 {LABEL} SAMEclean268 OWNrun-si8-health4-268-pg/all2507RAWGitOID+SHA256 qualified, canonical845router-pytest --diagnostic .3 ONLY. Newpair86+server11+changedlegacy1+health18 expected116 allARMUNRUN, actualterminalcountsrequired; x8698+18/staticPG0/review0 retainednoreplay. Thisqualifiesdifferentrequiredtarget, notnormal54path/whole/RootActor/image/device acceptance; no emulation/prodtests/roleswindow/useract. Rootreservesordinary.3 untilterminalthenreleasesReco changedPAGEONE aftersourcefreeze; no.4/.5job. Bothsourceauthorscontinue disjoint/testonly. Full5/6OPEN.\n'
text = text.replace(anchor, anchor + '\n' + entry, 1)
assert hf.read_bytes() == raw
hf.write_text(text, encoding='utf-8', newline='\n')
for args in (['diff', '--check'], ['add', '--', 'docs/HANDOFF.md'], ['commit', '-m', 'Run first required ARM pairing and changed health controls'], ['push', 'origin', 'main']):
    subprocess.run(['git', '-c', 'core.fsmonitor=false', *args], cwd=R, check=True)
done = subprocess.run([sys.executable, '-I', '-B', '-X', 'utf8', str(wrapper), str(F), LABEL, '--diagnostic', 'router-pytest', '--leg', 'A', '--label', LABEL, '--', *scope], cwd=R, capture_output=True, text=True, encoding='utf-8')
(C / 'ROOT_ARM116_OUTER.stdout.log').write_text(done.stdout, encoding='utf-8', newline='\n')
(C / 'ROOT_ARM116_OUTER.stderr.log').write_text(done.stderr, encoding='utf-8', newline='\n')
assert hashlib.sha256(wrapper.read_bytes()).hexdigest() == toolsha
after = identity()
assert after == before
(C / 'ROOT_ARM116_AFTER_PHYSICAL.json').write_text(json.dumps(after, indent=2) + '\n', encoding='utf-8', newline='\n')
receipt = json.loads(receipt_path.read_text(encoding='utf-8'))
assert receipt['identity'] == 'PROVEN_CLEAN_AND_UNCHANGED' and receipt['before']['head'] == receipt['after']['head'] == HEAD
run = F / '.cache/linux-gate' / LABEL / 'run-0001'
dest = C / 'arm116-268'
dest.mkdir(exist_ok=True)
sources = {p.name: p for p in run.iterdir() if p.is_file()}
sources['receipt.json'] = receipt_path
files = {}
for name, source in sources.items():
    body = source.read_bytes()
    target = dest / name
    if target.exists():
        assert target.read_bytes() == body
    else:
        shutil.copyfile(source, target)
    files[name] = {'bytes': len(body), 'sha256': hashlib.sha256(body).hexdigest()}
summary = json.loads((run / 'summary.json').read_text(encoding='utf-8'))
outcomes = summary.get('steps', {}).get('pytest-A', {}).get('report', {}).get('outcomes', {})
result = {'format': 'root.si8.first-arm116.actual.v1', 'source': HEAD, 'label': LABEL, 'exit': done.returncode, 'actual_outcomes': outcomes, 'actual_summary': summary, 'identity': receipt['identity'], 'all2507_raw_gitblob_sha1_sha256_before_after_exact': True, 'qualification': receipt['scope'], 'files': files, 'not_accepted': 'normal54path/fullgate/RootActor/realdevice/image/release/full5/6'}
target = C / 'ROOT_ARM116_ACTUAL_RESULT.json'
target.write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8', newline='\n')
sha = hashlib.sha256(target.read_bytes()).hexdigest()
hf = R / 'docs/HANDOFF.md'
raw = hf.read_bytes()
text = raw.decode('utf-8').replace('\r\n', '\n')
stamp = datetime.datetime.now(datetime.UTC).strftime('%Y-%m-%d %H:%M UTC')
entry = f'ANSWER {stamp} TO RECON/UID/E11: ACTUAL firstARM {LABEL} terminalexit{done.returncode}, outcomes{json.dumps(outcomes, sort_keys=True)}, source268/CLEAN/full2507RAWGitOID+SHA256 held; fullraw/native/summary/sidecars/receiptcanonicalarm116-268 result{sha}. Actualcomplete={summary.get("complete", "UNKNOWN")}/remoteRemoved={summary.get("router", {}).get("removed", "UNKNOWN")}, notnormal54path/whole/actualRootActor/image/device/release. Originalx8698+18/staticPG0/sourceIR0 retained; no scopeupgrades. Root.3 ordinaryslotreleased ONLYifactualremoteRemovedTrue; Reco changedPAGEONE waitsownsourcequalification. SourceauthorsUIDexec andRecoPage ongoingdisjoint, no protectedwindow/useract. Full5/6OPEN.\n'
text = text.replace(anchor, anchor + '\n' + entry, 1)
rows = text.splitlines(keepends=True)
title = '| P5 SI8 safe-box page composition |'
hits = [i for i, row in enumerate(rows) if row.startswith(title)]
assert len(hits) == 1
rows[hits[0]] = title + f' Root01a187fc / UID tests / E11 tests / Recon review / win-naji | FirstrequiredARM268 diagnostic116 terminalexit{done.returncode} actual{json.dumps(outcomes, sort_keys=True)}/CLEAN result{sha[:12]}, remoteRemoved={summary.get("router", {}).get("removed", "UNKNOWN")}. x8698+18/currentPG0/sourceIR0 reused. Normal54path/coherentwhole/nativeRootdaemon/image/release/device/fullSI8 andkey/account/limits/mail/DEVICE_PAIRED OPEN. |\n'
assert hf.read_bytes() == raw
hf.write_text(''.join(rows), encoding='utf-8', newline='\n')
for args in (['diff', '--check'], ['add', '--', 'docs/HANDOFF.md'], ['commit', '-m', 'Record first ARM pairing and health result without phase promotion'], ['push', 'origin', 'main']):
    subprocess.run(['git', '-c', 'core.fsmonitor=false', *args], cwd=R, check=True)
print('ARM116_ACTUAL_TERMINAL', json.dumps({'exit': done.returncode, 'outcomes': outcomes, 'sha256': sha, 'complete': summary.get('complete'), 'removed': summary.get('router', {}).get('removed')}))
raise SystemExit(done.returncode)
