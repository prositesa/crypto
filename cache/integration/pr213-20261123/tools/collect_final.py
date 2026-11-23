"""Join exact-source focused qualifications; never label them whole-gate acceptance."""
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path

repo = Path('C:/Users/NSDAA/CRYPTO')
evidence = repo / '.cache/integration/pr213-20261123'
receipts = repo / '.cache/integration/receipts'
plan = json.loads((evidence / 'plan.json').read_text(encoding='utf-8'))
mutation_plan = json.loads((evidence / 'mutation-plan.json').read_text(encoding='utf-8'))

def read(label, expected_head):
    path = receipts / f'{label}.json'
    if not path.exists():
        return {'label': label, 'pending': True}
    outer = json.loads(path.read_text(encoding='utf-8'))
    assert outer['identity'] == 'PROVEN_CLEAN_AND_UNCHANGED'
    assert outer['before']['head'] == outer['after']['head'] == expected_head
    assert not outer['before']['status_porcelain'] and not outer['after']['status_porcelain']
    raw_path = receipts / f'{label}.stdout.txt'
    raw = raw_path.read_bytes()
    markers = [line[len('LINUX-GATE-RESULT '):] for line in raw.decode('utf-8').splitlines()
               if line.startswith('LINUX-GATE-RESULT ')]
    result = {'label': label, 'pending': False, 'head': expected_head,
              'tree': outer['before']['tree'], 'exit': outer['exit'], 'scope': outer['scope'],
              'identity': outer['identity'], 'result_lines': outer['result_lines'],
              'receipt_sha256': hashlib.sha256(path.read_bytes()).hexdigest(),
              'stdout_sha256': hashlib.sha256(raw).hexdigest()}
    if not markers:
        return {**result, 'incomplete_or_pre_dispatch': True}
    inner = json.loads(markers[-1])
    report = inner['steps']['pytest-B']['report']
    result.update(machine=inner['machine'], outcomes=report['outcomes'],
                  failed_ids=[row['id'] for row in report['failures']],
                  seconds=inner['steps']['pytest-B']['seconds'])
    if label in (plan['x86_label'], plan['native_label']):
        assert outer['before']['tree'] == outer['after']['tree'] == plan['tree']
        assert outer['command'][outer['command'].index('--') + 1:] == plan['scope']
        assert outer['scope'] != 'DIAGNOSTIC_NOT_QUALIFYING'
    if label == plan['native_label']:
        live = Path(plan['native_worktree']) / f'.cache/linux-gate/{label}/run-0001/summary.json'
        saved = evidence / f'{label}.summary.json'
        summary = json.loads((saved if saved.exists() else live).read_text(encoding='utf-8'))
        assert summary['head'] == plan['head']
        assert summary['steps'] == inner['steps']
        assert summary['complete'] and summary['router']['removed']
        assert summary['job']['args'] == plan['scope']
        result['native_cleanup'] = summary['router']
        result['native_verdict'] = summary['verdict']
    return result

x86 = read(plan['x86_label'], plan['head'])
native = read(plan['native_label'], plan['head'])
mutation = read(mutation_plan['label'], mutation_plan['mutation_head'])
mutation_detected = (not mutation['pending'] and mutation.get('outcomes') == {'failed': 2}
                     and set(mutation.get('failed_ids', [])) == set(mutation_plan['selectors']))
qualified = (not x86['pending'] and not native['pending'] and x86.get('exit') == 0
             and native.get('exit') == 0 and native.get('native_verdict') == 'GREEN'
             and mutation_detected)
result = {'utc': datetime.now(timezone.utc).isoformat(), 'source_head': plan['head'],
          'source_tree': plan['tree'], 'main_parent': plan['main_parent'],
          'scope': plan['scope'], 'leg_a': plan['leg_a'], 'x86': x86, 'native': native,
          'mutation': mutation, 'mutation_detected_by_both_controls': mutation_detected,
          'focused_qualification_green': qualified,
          'whole_gate': 'UNRUN: ONE FINAL TRAIN remains required; no phase or merge acceptance',
          'review': 'Root reviewed the unchanged three Python files and ledger preservation; '
                    'no actionable finding. Whole-train integrated review remains open.'}
(evidence / 'qualification.json').write_text(json.dumps(result, indent=2), encoding='utf-8')
print('head', plan['head'])
print('x86', x86.get('outcomes', 'pending'), 'native', native.get('outcomes', 'pending'))
print('mutation caught by both controls', mutation_detected)
print('focused qualification GREEN', qualified, '; whole train remains OPEN')
