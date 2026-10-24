"""Only 37 single-property official thorough jobs; one worker, no automatic retry."""
import argparse
import hashlib
import json
import re
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

ROOT = Path('C:/Users/NSDAA/CRYPTO')
HERE = Path(__file__).resolve().parent
PLAN = HERE / 'shard-plan.json'
PLAN_SHA = '64371aee927f9e7d5625462536aeb04dd4b50d36feed9eeed7d6526b37e9f0dd'
HEAD = '97e636807182ccfc19058232b848c98509e4faf6'

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def atomic(path, document):
    temporary = path.with_suffix(path.suffix + '.tmp')
    temporary.write_text(json.dumps(document, indent=2, sort_keys=True) + '\n', encoding='utf-8')
    temporary.replace(path)

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('archive', type=Path)
parser.add_argument('--label', default='P4-THOROUGH37')
parser.add_argument('--workers', type=int, choices=(1, 2), default=1)
args = parser.parse_args()
archive = args.archive.resolve()
assert archive.is_relative_to(ROOT / '.cache/continuation-20261024/linux-archives')
assert args.label.replace('-', '').isalnum()
assert sha(PLAN) == PLAN_SHA
plan = json.loads(PLAN.read_text(encoding='utf-8'))
manifest_path = archive / 'manifest.json'
manifest = json.loads(manifest_path.read_text(encoding='utf-8'))
source = archive / 'source'
assert manifest['head'] == HEAD and len(manifest['files']) == 1279
assert len(plan['nodes']) == len(set(plan['nodes'])) == 37
assert len(plan['excluded_terminal_R14_three']) == 3
assert not set(plan['nodes']) & set(plan['excluded_terminal_R14_three'])
assert plan['profile'] == 'thorough' and plan['expected_passing_examples'] == 10000
assert all(manifest['files'][p] == pin for p, pin in plan['source_pins'].items())

def unchanged():
    return all((source / p).is_file() and sha(source / p) == pin
               for p, pin in manifest['files'].items())

assert unchanged()
out = archive / args.label
out.mkdir(exist_ok=False)
launch = {'head': HEAD, 'manifest_sha256': sha(manifest_path), 'source_files': 1279,
          'plan': str(PLAN), 'plan_sha256': PLAN_SHA, 'workers': args.workers,
          'properties': plan['nodes'], 'excluded_terminal_R14_three': plan['excluded_terminal_R14_three'],
          'official_gate_sha256': manifest['files']['scripts/linux_gate.py'],
          'generation_flags': ['--hypothesis-profile=thorough', '--hypothesis-show-statistics'],
          'timeout': 'unchanged official7200 per property', 'automatic_retries': 0}
atomic(out / 'launch-spec.json', launch)

def run(index, node):
    label = args.label + '-P' + str(index).zfill(2)
    job = out / ('P' + str(index).zfill(2))
    job.mkdir()
    official_dir = source / '.cache/linux-gate' / label
    assert not official_dir.exists(), 'do not replay an existing job label'
    path, function = node.split('::')
    assert (source / path).is_file() and function.startswith('test_')
    assert unchanged()
    command = [sys.executable, '-I', str(source / 'scripts/linux_gate.py'), 'pytest', '--leg', 'B',
               '--label', label, '--', '--hypothesis-profile=thorough',
               '--hypothesis-show-statistics', node]
    selection = {'head': HEAD, 'node': node, 'command': command, 'profile': 'thorough',
                 'plan_sha256': PLAN_SHA, 'official_label': label, 'source_unchanged_before': True}
    atomic(job / 'selection.json', selection)
    log = job / 'run.log'
    with log.open('x', encoding='utf-8') as stream:
        process = subprocess.Popen(command, cwd=source, stdout=stream, stderr=subprocess.STDOUT)
        atomic(job / 'process.json', {**selection, 'pid': process.pid})
        print(json.dumps({'event': 'STARTED', 'index': index, 'node': node, 'pid': process.pid}), flush=True)
        code = process.wait()
    raw = log.read_text(encoding='utf-8')
    result = {'index': index, 'node': node, 'exit': code, 'head': HEAD,
              'source_unchanged': unchanged(), 'log_sha256': sha(log),
              'status': 'INCOMPLETE_NO_ACCEPTANCE', 'automatic_retries': 0,
              'statistics': None}
    summary_file = official_dir / 'run-0001/summary.json'
    if summary_file.is_file():
        summary = json.loads(summary_file.read_text(encoding='utf-8'))
        report = summary.get('steps', {}).get('pytest-B', {}).get('report', {})
        result['native_summary'] = str(summary_file)
        result['native_summary_sha256'] = sha(summary_file)
        result['native_runtime'] = {k: summary.get(k) for k in ('machine', 'python')}
        result['report'] = report
        matches = list(re.finditer(r'(?m)^' + re.escape(node) + r':\s*$', raw))
        if len(matches) == 1:
            block = raw[matches[0].end():]
            block = block.split('LINUX-GATE-RESULT', 1)[0]
            generate = re.search(r'(?ms)^  - during generate phase[^\n]*\n(.*?)(?=^  - |\Z)', block)
            counts = None if generate is None else re.search(
                r'(\d+) passing, (\d+) failing, and (\d+) invalid test cases', generate.group(1))
            if counts:
                result['statistics'] = {'generate': [int(v) for v in counts.groups()],
                    'max_examples_10000_stop': 'Stopped because settings.max_examples=10000' in block,
                    'raw_text': block}
        statistic = result['statistics']
        native_ok = (code == 0 and result['source_unchanged'] and summary.get('verdict') == 'GREEN'
            and report.get('exit_status') == 0 and report.get('outcomes') == {'passed': 1}
            and report.get('deselected') == 0 and report.get('failures') == []
            and report.get('skips') == {} and summary.get('python') == '3.14.8')
        if native_ok and statistic is not None and statistic['generate'][:2] == [10000, 0] and statistic['max_examples_10000_stop']:
            result['status'] = 'NATIVE_PROPERTY_10000_GREEN'
        elif native_ok:
            result['status'] = 'NATIVE_PASS_STATISTICS_NOT_10000'
    atomic(job / 'result.json', result)
    print(json.dumps({'event': 'TERMINAL', 'index': index, 'node': node,
                      'exit': code, 'status': result['status']}), flush=True)
    return result

results = []
atomic(out / 'state.json', {'status': 'RUNNING', 'workers': args.workers, 'completed': results})
with ThreadPoolExecutor(max_workers=args.workers) as pool:
    pending = {pool.submit(run, i, node): (i, node) for i, node in enumerate(plan['nodes'], 1)}
    for future in as_completed(pending):
        index, node = pending[future]
        try:
            result = future.result()
        except Exception as exc:
            result = {'index': index, 'node': node, 'status': 'LAUNCH_OR_AUDIT_ERROR',
                      'error_type': type(exc).__name__, 'error': str(exc), 'automatic_retries': 0}
        results.append(result)
        results.sort(key=lambda row: row['index'])
        atomic(out / 'state.json', {'status': 'RUNNING', 'workers': args.workers, 'completed': results})
complete = (len(results) == 37 and all(r['status'] == 'NATIVE_PROPERTY_10000_GREEN' for r in results)
            and unchanged())
final = {'status': 'THOROUGH37_GREEN' if complete else 'THOROUGH37_INCOMPLETE_OR_RED',
         'head': HEAD, 'plan_sha256': PLAN_SHA, 'workers': args.workers,
         'source_unchanged': unchanged(), 'source_files': 1279,
         'completed': results, 'automatic_retries': 0,
         'excluded_R14_three_not_reexecuted': list(plan['excluded_terminal_R14_three']),
         'full_phase_acceptance': False}
atomic(out / 'result.json', final)
atomic(out / 'state.json', final)
print(json.dumps({'status': final['status'], 'completed': len(results), 'head': HEAD}), flush=True)
raise SystemExit(0 if complete else 3)
