"""One tool-selected current A leg, reusing exact completed full static evidence."""
from datetime import datetime, timezone
from pathlib import Path
import argparse
import hashlib
import importlib.util
import json
import subprocess
import sys
import zipfile

ROOT = Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO')
CANON = Path('C:/Users/NSDAA/CRYPTO')
HEAD = 'ca81e128c7c1bef6424b0896d84cce84eaa309b0'
BASE = 'ee05750bfe1078b8bce462c4900438214456d9d4'
LABEL = 'P5-CURRENT-ca81e1-A'
PARENT = CANON / '.cache/integration/frozen'
FROZEN = PARENT / LABEL
OUT = CANON / '.cache/integration/p5-continuity-20261124/current-required-A' / LABEL
PG = CANON / '.cache/integration/p5-continuity-20261124/integrated-p5-current/PG-P5-COMBINED-ca81e1'
sys.path.insert(0, str(CANON / '_wf/claude-85437152'))

def module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    value = importlib.util.module_from_spec(spec)
    sys.modules[name] = value
    spec.loader.exec_module(value)
    return value

wf = module('current_A_wf', CANON / '_wf/claude-85437152/qualify.py')
g = module('current_A_git', ROOT / '.cache/p5-closure-20261123/checked_git_evidence.py')

def save(name, value):
    (OUT / name).write_text(json.dumps(value, indent=2) + '\n', encoding='utf-8')

def capacity(phase, *, after=False):
    command = ['docker', 'ps', *(['-a'] if after else []), '--format', '{{json .}}']
    result = subprocess.run(command, capture_output=True, check=True, timeout=60)
    (OUT / (phase + '.stdout.txt')).write_bytes(result.stdout)
    (OUT / (phase + '.stderr.txt')).write_bytes(result.stderr)
    rows = [json.loads(line) for line in result.stdout.decode().splitlines()]
    def other_phase(row):
        label = next((part.split('=', 1)[1] for part in row.get('Labels', '').split(',') if part.startswith('trader.linux-gate.label=')), '')
        return any(part in {'P6', 'P7'} for part in label.replace('_', '-').split('-'))
    own = sum(not other_phase(row) for row in rows)
    save(phase + '.json', {'utc':datetime.now(timezone.utc).isoformat(), 'global':len(rows), 'root_or_unknown':own, 'rows':rows})
    if after:
        assert not any(LABEL in json.dumps(row) for row in rows)
    else:
        assert len(rows) < 6 and own < 4, 'Root4/global6 capacity refused'

def prepare():
    state = wf.receipt.ident(ROOT)
    assert not state['status_porcelain']
    assert not g.git(ROOT, 'diff', '--name-only', HEAD, state['head'], '--', '.', ':(exclude)docs/**')
    pg = json.loads((PG / 'result.json').read_text())
    plan = json.loads((PG / 'plan.json').read_text())
    archive = json.loads((PG / 'archive.json').read_text())
    assert pg['head'] == HEAD and pg['base'] == BASE and pg['exit'] == 0
    assert wf.receipt.unchanged(pg['before'], pg['after'])
    assert archive['sha256'] == 'e5085d87fcabceabea5915e5735176d394886b4362d4f9b55daa50ccfbcdf685'
    assert hashlib.sha256(Path(archive['path']).read_bytes()).hexdigest() == archive['sha256']
    for path, digest in plan['tools'].items():
        assert hashlib.sha256(Path(path).read_bytes()).hexdigest() == digest
    with zipfile.ZipFile(archive['path']) as saved:
        stdout = saved.read('workflow/stdout.txt').decode('utf-8')
    assert any(line.startswith('PREGATE GREEN ') for line in stdout.splitlines())
    required = wf.receipt.selected_scope(stdout, 'A', native=False)
    assert len(required) == 66
    current = json.loads((CANON / '.cache/integration/p5-continuity-20261124/current-v7.json').read_text())
    known = current.get('p5_current_diagnostics', {}).get('x86', {})
    failed_source = current.get('p5_runtime_source')
    if known.get('verdict') == 'INFRA_NO_GATE_SUMMARY' and failed_source:
        same_product = not g.git(ROOT, 'diff', '--name-only', failed_source, HEAD, '--', 'src', 'scripts')
        if same_product and 'tests/unit/service/test_native_paper_fill_protection.py' in required:
            raise RuntimeError('KNOWN_CONSUMER_HANG: require terminal directed current consumer before broad qualification; no scope dropping or diagnostic-only escape')
    OUT.mkdir(parents=True, exist_ok=False)
    (OUT / 'scope.stdout.txt').write_text(stdout, encoding='utf-8')
    (OUT / 'scope.stderr.txt').write_text('', encoding='utf-8')
    capacity('capacity-prepare')
    assert FROZEN.resolve().parent == PARENT.resolve() and not wf.receipt.present(FROZEN)
    result = g.runner(['git', '-C', str(ROOT), 'worktree', 'add', '--detach', str(FROZEN), HEAD])
    (OUT / 'worktree-add.stdout.txt').write_bytes(result.stdout)
    (OUT / 'worktree-add.stderr.txt').write_bytes(result.stderr)
    before = wf.receipt.ident(FROZEN)
    assert before['head'] == HEAD and before['detached'] and not before['status_porcelain']
    assert wf.receipt.unchanged(pg['before'], before)
    save('plan.json', {'head':HEAD, 'base':BASE, 'leg':'A', 'label':LABEL, 'target':'x86', 'before':before, 'required':required, 'tools':plan['tools'], 'reused_full_static_archive':archive['sha256'], 'pregate_args':plan['args'], 'scope':'AUTHORITATIVE_TOOL_SELECTED_A66_NOT_FULL_PHASE', 'phase_acceptance':False})
    print(json.dumps({'label':LABEL, 'head':HEAD, 'required':len(required), 'prepared':True}))

def run():
    plan = json.loads((OUT / 'plan.json').read_text())
    for path, digest in plan['tools'].items():
        assert hashlib.sha256(Path(path).read_bytes()).hexdigest() == digest
    capacity('capacity-dispatch')
    pre = subprocess.CompletedProcess(plan['pregate_args'], 0, (OUT / 'scope.stdout.txt').read_text(), '')
    code, _record = wf.receipt.run_receipted(FROZEN, LABEL, ['pytest', '--leg', 'A', '--label', LABEL, '--', *plan['required']], delta=BASE, pre=pre, expected=plan['before'])
    return code

def finish():
    plan = json.loads((OUT / 'plan.json').read_text())
    receipt = json.loads((CANON / '.cache/integration/receipts' / (LABEL + '.json')).read_text())
    assert receipt['state'] == 'TERMINAL' and receipt['identity'] == 'PROVEN_CLEAN_AND_UNCHANGED'
    assert wf.receipt.unchanged(plan['before'], receipt['before']) and wf.receipt.unchanged(plan['before'], receipt['after'])
    assert wf.terminal_summary(FROZEN, argparse.Namespace(label=LABEL, target='x86'), receipt)
    summary_path, = list((FROZEN / '.cache/linux-gate' / LABEL).glob('run-*/summary.json'))
    save('terminal-summary.json', json.loads(summary_path.read_text()))
    capacity('capacity-after', after=True)
    archive, digest = wf.archive_logs(OUT, FROZEN, LABEL)
    save('archive.json', {'path':str(archive), 'sha256':digest})
    wf.cleanup(FROZEN, PARENT, ROOT, plan['before'])
    assert not wf.receipt.present(FROZEN)
    save('cleanup.json', {'removed':True, 'owned_container_absent':True, 'terminal_exit':receipt['exit'], 'phase_acceptance':False})
    print(json.dumps({'label':LABEL, 'exit':receipt['exit'], 'archive':digest, 'owned_cleanup':True}))

def finish_infra():
    plan = json.loads((OUT / 'plan.json').read_text())
    receipt = json.loads((CANON / '.cache/integration/receipts' / (LABEL + '.json')).read_text())
    assert receipt['state'] == 'TERMINAL' and receipt['exit'] == 3
    assert receipt['identity'] == 'PROVEN_CLEAN_AND_UNCHANGED'
    assert wf.receipt.unchanged(plan['before'], receipt['after'])
    assert json.loads((OUT / 'owned-stop-sent.json').read_text())['sent']
    assert not list((FROZEN / '.cache/linux-gate' / LABEL).glob('run-*/summary.json'))
    capacity('capacity-after', after=True)
    save('qualification-refused.json', {'reason':'Original full A66 never completed at known unresolved fill-protection consumer; own official early stop/process137/receipt3. No summary/outcome fabricated.', 'qualified':False, 'phase_acceptance':False})
    archive, digest = wf.archive_logs(OUT, FROZEN, LABEL)
    save('archive.json', {'path':str(archive), 'sha256':digest})
    wf.cleanup(FROZEN, PARENT, ROOT, plan['before'])
    assert not wf.receipt.present(FROZEN)
    save('cleanup.json', {'removed':True, 'owned_container_absent':True, 'terminal_exit':3, 'original_gate_summary_present':False, 'phase_acceptance':False})
    print(json.dumps({'label':LABEL, 'exit':3, 'archive':digest, 'owned_cleanup':True, 'qualification':False}))

if __name__ == '__main__':
    mode, = sys.argv[1:]
    if mode == 'prepare':
        prepare()
    elif mode == 'run':
        raise SystemExit(run())
    elif mode == 'finish':
        finish()
    elif mode == 'finish-infra':
        finish_infra()
    else:
        raise ValueError(mode)
