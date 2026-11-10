from pathlib import Path
import ast
import datetime
import hashlib
import json
import shutil
import subprocess
import sys

R = Path('C:/Users/NSDAA/CRYPTO')
B = R / '.cache/p6-full-closure/claude-si9-operating-inventory-20261109/route-b'
W = R / '.claude/worktrees/run-routeb-fd3-7a305-x86-a'
HEAD = '7a305df31324c0a364dd3d6f53c590f7ae853b2a'
LABEL = 'DIAG-SI9B-FD3-7A305DF3-X86-A'
packet_path = B / 'UID_FD_VISIBLE_FROZEN.json'
assert hashlib.sha256(packet_path.read_bytes()).hexdigest() == 'a4542bf4371e53541eee3ea3683b9da193a54cfc52f529b35ff4d57b89a141b0'
packet = json.loads(packet_path.read_text(encoding='utf-8'))
assert packet['head'] == HEAD
assert not W.exists()
subprocess.run(['git', '-c', 'core.fsmonitor=false', 'worktree', 'add', '--detach', str(W), HEAD], cwd=R, check=True)

def git(*args: str) -> bytes:
    return subprocess.check_output(['git', '-c', 'core.fsmonitor=false', *args], cwd=W)

def physical() -> dict[str, dict[str, str]]:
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
        raw = (W / path).read_bytes()
        assert hashlib.sha1(b'blob ' + str(len(raw)).encode('ascii') + b'\0' + raw).hexdigest() == blob, path
        table[path] = {'mode': mode, 'blob': blob, 'sha256': hashlib.sha256(raw).hexdigest()}
    return table

before_table = physical()
scope = packet['selectors']
assert len(scope) == packet['cases'] == 3
for selector in scope:
    path, name = selector.split('::')
    tree = ast.parse((W / path).read_text(encoding='utf-8'))
    assert sum(isinstance(n, ast.FunctionDef) and n.name == name for n in tree.body) == 1
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == 'parametrize' and node.args and isinstance(node.args[0], ast.Constant):
            assert 'request' not in [part.strip() for part in str(node.args[0].value).split(',')]
wrapper = R / '_wf/claude-85437152/run_with_receipt.py'
toolsha = '845695485b40e79b69cfa258260bb698f6058bab58610603cee364f03132d3db'
assert hashlib.sha256(wrapper.read_bytes()).hexdigest() == toolsha
receipt_path = R / '.cache/integration/receipts' / (LABEL + '.json')
assert not receipt_path.exists()
poll = subprocess.run([sys.executable, '-I', '-B', '-X', 'utf8', str(R / '_wf/codex-01a187fc/watch_inbox.py'), '--once'], cwd=R, capture_output=True, text=True, encoding='utf-8')
if poll.returncode != 1:
    print(poll.stdout + poll.stderr)
    raise SystemExit('INBOX_PENDING_FD3_NOT_STARTED')
start = {'format': 'root.routeb.fd3.actual-start.v1', 'head': HEAD, 'worktree': str(W), 'label': LABEL, 'scope': scope, 'qualification': 'DIAGNOSTIC_NOT_QUALIFYING', 'all_raw_gitblob_sha1_sha256_before': before_table, 'product_selftest_pins_budgets_old_assertions_held': True, 'historical_whole_fd_cause': 'UNKNOWN', 'tool_sha256': toolsha}
(B / 'ROOT_FD3_START.json').write_text(json.dumps(start, indent=2) + '\n', encoding='utf-8', newline='\n')

def record_hf(entry: str, state: str, message: str) -> None:
    hf = R / 'docs/HANDOFF.md'
    raw = hf.read_bytes()
    text = raw.decode('utf-8').replace('\r\n', '\n')
    anchor = '## Now (current entries only)\n'
    assert text.count(anchor) == 1
    text = text.replace(anchor, anchor + '\n' + entry + '\n', 1)
    rows = text.splitlines(keepends=True)
    title = '| P6 SI9 init, binding verifier, sbox health, ADV-12 key owners |'
    hits = [i for i, row in enumerate(rows) if row.startswith(title)]
    assert len(hits) == 1
    rows[hits[0]] = title + ' Root01a187fc / UID source / win-naji | ' + state + ' |\n'
    assert hf.read_bytes() == raw
    hf.write_text(''.join(rows), encoding='utf-8', newline='\n')
    for args in (['diff', '--check'], ['add', '--', 'docs/HANDOFF.md'], ['commit', '-m', message], ['push', 'origin', 'main']):
        subprocess.run(['git', '-c', 'core.fsmonitor=false', *args], cwd=R, check=True)

stamp = datetime.datetime.now(datetime.UTC).strftime('%Y-%m-%d %H:%M UTC')
record_hf(f'ANSWER {stamp} TO UID/E11/RECON: START {LABEL} exact7a305 fullRAWGitblobSHA1+SHA256/clean/selectors3/tool845 qualified OWNdetachedW; official --diagnostic withoriginal-rP onlytoexposePASS3scalar record. ONLYtwooriginalStep4positivecontrols+NEW128OWNpipepressurecontrol, alloldasserts/product/nativeoracle/pins/1024/900/60+30held. Sourceinverse/static1green a4542bf4. OldwholebcfRED7136P14F ande36focused14PASS retained, no replayexcepttwoactualchangedhelperconsumers needed tomeasuremissingFDdata. No Root/role/hardware/protectedwindow/deviceact. SI8 health268currentPGownedUID inparallel no tests, Root98actualPASS/reviewRecon retained. Full5/6OPEN.',
          'FDvisible7a305 frozen/currentdiagnostic3 STARTED (-rP), oneownlocalDockerA. Wholebcf A/B7136P14F retainedRED/e36failed14PASS. OriginalFDcauseUNKNOWN; owned256fdcontrol testsmechanismonly. Noexec/product/limit/pinchange. ActualRoot/roles/lifecycle/image/release/full6 OPEN.',
          'Start bounded Step4 descriptor measurement and owned pressure control')
done = subprocess.run([sys.executable, '-I', '-B', '-X', 'utf8', str(wrapper), str(W), LABEL, '--diagnostic', 'pytest', '--leg', 'A', '--label', LABEL, '--', '-rP', *scope], cwd=R, capture_output=True, text=True, encoding='utf-8')
(B / 'ROOT_FD3_OUTER.stdout.log').write_text(done.stdout, encoding='utf-8', newline='\n')
(B / 'ROOT_FD3_OUTER.stderr.log').write_text(done.stderr, encoding='utf-8', newline='\n')
assert hashlib.sha256(wrapper.read_bytes()).hexdigest() == toolsha
after_table = physical()
assert before_table == after_table
(B / 'ROOT_FD3_AFTER_PHYSICAL.json').write_text(json.dumps(after_table, indent=2) + '\n', encoding='utf-8', newline='\n')
receipt = json.loads(receipt_path.read_text(encoding='utf-8'))
assert receipt['before']['head'] == receipt['after']['head'] == HEAD and receipt['identity'] == 'PROVEN_CLEAN_AND_UNCHANGED'
run = W / '.cache/linux-gate' / LABEL / 'run-0001'
summary = json.loads((run / 'summary.json').read_text(encoding='utf-8'))
dest = B / 'fd3-visible7a305'
dest.mkdir(parents=True, exist_ok=True)
files = {}
sources = {p.name: p for p in run.iterdir() if p.is_file()}
sources['receipt.json'] = receipt_path
scalars = []
for name, source in sources.items():
    raw = source.read_bytes()
    target = dest / name
    if target.exists():
        assert target.read_bytes() == raw
    else:
        shutil.copyfile(source, target)
    files[name] = {'bytes': len(raw), 'sha256': hashlib.sha256(raw).hexdigest()}
    if source.suffix == '.log':
        for line in raw.decode('utf-8', errors='strict').splitlines():
            if line.startswith('SI9B-STEP4-FD '):
                values = json.loads(line.removeprefix('SI9B-STEP4-FD '))
                assert set(values) == {'soft', 'hard', 'open_count'}
                assert all(type(value) is int for value in values.values())
                scalars.append(values)
outcomes = summary['steps']['pytest-A']['report']['outcomes']
result = {'format': 'root.routeb.fd3.actual-result.v1', 'head': HEAD, 'label': LABEL, 'exit': done.returncode, 'identity': receipt['identity'], 'qualification': receipt['scope'], 'outcomes': outcomes, 'scalar_records': scalars, 'files': files, 'all_raw_gitblob_sha1_sha256_before_after_exact': True, 'historical_whole_cause': 'UNKNOWN; controlledpressure proves only that mechanism if actualsubjectPASS, not originalambientfds', 'next': 'If ownedpressure actually reproducesguard, qualify production-faithful testexec using originalsameBoundState re-verification; no product/limit/pinchanges/no fullREADY.'}
target = B / 'ROOT_FD3_ACTUAL_RESULT.json'
target.write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8', newline='\n')
sha = hashlib.sha256(target.read_bytes()).hexdigest()
stamp = datetime.datetime.now(datetime.UTC).strftime('%Y-%m-%d %H:%M UTC')
record_hf(f'ANSWER {stamp} TO UID/E11/RECON: ACTUAL {LABEL} TERMINAL exit{done.returncode}, outcomes{json.dumps(outcomes, sort_keys=True)}, CLEAN/7a305sourceheld/fullphysicalGitOID+SHA256 exact; fullraw/summary/receipt canonicalfd3-visible7a305/result{sha}. Actualscalarrecords{json.dumps(scalars, sort_keys=True)} fromoriginalownedchildpipe/-rP only; no fdnames/content. Originaloldwhole FD_HEADROOM cause remainsUNKNOWN, measuredownpressureisboundedmechanismonly/notwholeREADY. Product/selftest/pins/900/1024/60+30 unchanged; currentSI8PGownedUID/reviewRecon distinct. Nextproduction-faithfultestexec finiteproposal onlyafteractualpressurecontrolresult reviewed; no userrole/hardware/prod/deviceaction. Full5/6OPEN.',
          f'FDvisible7a305 diagnostic3 TERMINAL exit{done.returncode} outcomes{json.dumps(outcomes, sort_keys=True)} CLEAN; result{sha[:12]}; actualscalars saved. OldwholebcfRED retained/historicalcauseUNKNOWN, e36failed14PASS. Testexec finiteproposal next ifpressuremechanismqualified; actualRoot/roles/lifecycle/image/release/full6 OPEN.',
          'Record actual Step4 descriptor and pressure diagnostic')
print('FD3_ACTUAL_TERMINAL', json.dumps({'exit': done.returncode, 'outcomes': outcomes, 'scalars': scalars, 'sha256': sha}))
raise SystemExit(done.returncode)
