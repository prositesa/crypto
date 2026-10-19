from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time
import xml.etree.ElementTree as ET

ROOT = Path('/workspace/crypto')
REVIEW = ROOT / '.cache/p4-impl/R8/mutation-final'
TREE = REVIEW / 'tree'
PYTHON = ROOT / '.cache/cloud-runtime/venv/bin/python'
CATALOGUE = ROOT / '.cache/p4-impl/R8/mutation-final/mutations.json'
REVIEW.mkdir(parents=True, exist_ok=True)
if TREE.exists():
    raise SystemExit(f'Refusing to overwrite existing review tree: {TREE}')
TREE.mkdir()
for folder in ('src', 'tests'):
    shutil.copytree(ROOT / folder, TREE / folder, ignore=shutil.ignore_patterns('__pycache__', '*.pyc'))
shutil.copy2(ROOT / 'pyproject.toml', TREE / 'pyproject.toml')
mutations = json.loads(CATALOGUE.read_text())
source_paths = sorted({item['path'] for item in mutations})
sha = lambda data: hashlib.sha256(data).hexdigest()
originals = {name: (TREE / name).read_bytes() for name in source_paths if (TREE / name).is_file()}
main_hashes = {name: sha((ROOT / name).read_bytes()) for name in source_paths if (ROOT / name).is_file()}
env = os.environ.copy()
env.update(PYTHONPATH=f'{TREE / "src"}{os.pathsep}{TREE}', PYTHONDONTWRITEBYTECODE='1', HYPOTHESIS_PROFILE='gate')
probe = subprocess.run([str(PYTHON), '-c', 'import json, trader_domain.risk_state as m; print(json.dumps({"module": m.__file__}))'], cwd=TREE, env=env, text=True, capture_output=True, timeout=60)
if probe.returncode:
    raise SystemExit(probe.stdout + probe.stderr)
imported = json.loads(probe.stdout)['module']
if Path(imported).resolve() != (TREE / 'src/trader_domain/risk_state.py').resolve():
    raise SystemExit(f'Wrong import root: {imported}')
all_tests = list(dict.fromkeys(test for item in mutations for test in item['tests']))
missing_sources = [name for name in source_paths if name not in originals]
missing_tests = [name for name in all_tests if not (TREE / name.split('::', 1)[0]).is_file()]
report = {
    'catalogue': str(CATALOGUE.relative_to(ROOT)),
    'catalogue_sha256': sha(CATALOGUE.read_bytes()),
    'count': len(mutations),
    'python': str(PYTHON),
    'python_version': subprocess.check_output([str(PYTHON), '--version'], text=True).strip(),
    'copy_root': str(TREE.relative_to(ROOT)),
    'import_verified': imported,
    'source_sha256': {name: sha(data) for name, data in originals.items()},
    'test_source_sha256': {name: sha((TREE / name).read_bytes()) for name in ('tests/unit/risk/test_state.py', 'tests/unit/risk/test_kill_switch.py', 'tests/unit/risk/state_support.py')},
    'missing_sources': missing_sources,
    'missing_test_files': missing_tests,
    'results': [],
}

def save() -> None:
    (REVIEW / 'results.json').write_text(json.dumps(report, indent=2) + '\n')


def run_tests(label: str, tests: list[str]) -> dict:
    log = REVIEW / f'{label}.log'
    junit = REVIEW / f'{label}.xml'
    command = [str(PYTHON), '-m', 'pytest', '-q', '--tb=short', '-p', 'no:cacheprovider', f'--junitxml={junit}', *tests]
    start = time.monotonic()
    try:
        result = subprocess.run(command, cwd=TREE, env=env, text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=180)
    except subprocess.TimeoutExpired as error:
        output = error.stdout or b''
        log.write_text(output.decode(errors='replace') if isinstance(output, bytes) else output)
        return {'exit': 'timeout', 'tests': tests, 'seconds': round(time.monotonic() - start, 3), 'status': 'infrastructure_error', 'log': str(log.relative_to(ROOT))}
    log.write_text(result.stdout)
    counts = {'tests': 0, 'failures': 0, 'errors': 0, 'skipped': 0}
    if junit.exists():
        suites = ET.parse(junit).getroot().iter('testsuite')
        for suite in suites:
            for key in counts:
                counts[key] += int(suite.get(key, '0'))
    return {'exit': result.returncode, 'test_targets': tests, 'seconds': round(time.monotonic() - start, 3), **counts, 'log': str(log.relative_to(ROOT)), 'junit': str(junit.relative_to(ROOT))}

if missing_sources or missing_tests:
    report['status'] = 'missing_targets'
    save()
    raise SystemExit('Missing targets; see results.json')
report['baseline'] = run_tests('baseline', all_tests)
report['baseline']['status'] = 'passed' if report['baseline']['exit'] == 0 and report['baseline']['tests'] > 0 and report['baseline']['failures'] == 0 and report['baseline']['errors'] == 0 else 'failed'
save()
print(f"baseline: {report['baseline']['status']}, {report['baseline']['tests']} cases", flush=True)
if report['baseline']['status'] != 'passed':
    raise SystemExit('Baseline failure; see baseline.log')
for mutation in mutations:
    path = TREE / mutation['path']
    original = originals[mutation['path']]
    old, new = mutation['old'].encode(), mutation['new'].encode()
    matches = original.count(old)
    entry = {'id': mutation['id'], 'edit': mutation['edit'], 'path': mutation['path'], 'old_matches': matches}
    if matches != 1:
        entry['status'] = 'target_mismatch'
    else:
        try:
            path.write_bytes(original.replace(old, new, 1))
            entry.update(run_tests(mutation['id'], mutation['tests']))
            entry['status'] = ('killed' if entry['exit'] == 1 and entry['failures'] > 0 and entry['errors'] == 0
                               else 'survived' if entry['exit'] == 0 and entry['tests'] > 0
                               else 'infrastructure_error')
        finally:
            path.write_bytes(original)
        entry['byte_exact_restored'] = path.read_bytes() == original
    report['results'].append(entry)
    save()
    print(f"{mutation['id']}: {entry['status']} (matches={matches}, exit={entry.get('exit')}, failures={entry.get('failures')}, errors={entry.get('errors')})", flush=True)
report['copy_sources_restored'] = all((TREE / name).read_bytes() == data for name, data in originals.items())
report['main_sources_unchanged'] = all(sha((ROOT / name).read_bytes()) == digest for name, digest in main_hashes.items())
report['summary'] = {status: sum(item['status'] == status for item in report['results']) for status in ('killed', 'survived', 'target_mismatch', 'infrastructure_error')}
report['status'] = 'passed' if report['summary']['killed'] == len(mutations) and report['copy_sources_restored'] else 'needs_review'
save()
lines = ['# R8 mutation review', '', f"Catalogue: {len(mutations)} mutants; baseline {report['baseline']['tests']} cases passed.", f"Python: {report['python_version']}; isolated copied source import verified.", '', '| ID | Result | Target matches | Failures | Errors | Restored |', '|---|---|---:|---:|---:|---|']
for item in report['results']:
    lines.append(f"| {item['id']} | {item['status']} | {item['old_matches']} | {item.get('failures', '-')} | {item.get('errors', '-')} | {item.get('byte_exact_restored', '-')} |")
lines += ['', f"Summary: {json.dumps(report['summary'])}.", f"Missing source/test files: {missing_sources} / {missing_tests}.", f"Copy restored byte-exact: {report['copy_sources_restored']}.", f"Main mutation target sources unchanged during review: {report['main_sources_unchanged']}.", '', 'Each mutant has its own captured pytest log and JUnit XML beside results.json.', 'A killed mutant must exit 1 with at least one failing test and zero errors; collection/infrastructure errors do not count as kills.']
(REVIEW / 'summary.md').write_text('\n'.join(lines) + '\n')
print(json.dumps(report['summary']), flush=True)
