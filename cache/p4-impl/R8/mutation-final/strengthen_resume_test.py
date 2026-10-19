from __future__ import annotations

import difflib
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import xml.etree.ElementTree as ET

root = Path('/workspace/crypto')
review = root / '.cache/p4-impl/R8/mutation-final'
tree = review / 'tree'
python = root / '.cache/cloud-runtime/venv/bin/python'
report_path = review / 'results.json'
report = json.loads(report_path.read_text())
shutil.copy2(report_path, review / 'first-pass-results.json')
shutil.copy2(review / 'summary.md', review / 'first-pass-summary.md')
test_rel = 'tests/unit/risk/test_kill_switch.py'
test_copy = tree / test_rel
before = test_copy.read_text()
after = (root / test_rel).read_text()
patch = ''.join(difflib.unified_diff(before.splitlines(True), after.splitlines(True), fromfile='copied-before/test_kill_switch.py', tofile='copied-after/test_kill_switch.py'))
(review / 'test-strengthening.patch').write_text(patch)
assert 'RiskPolicy(resume_multiplier=D(".25"), resume_trades=7)' in after
assert patch.count('@@') == 4
# Apply the parent's just-added custom-policy parameterization only in the isolated copy.
test_copy.write_text(after)
env = os.environ.copy()
env.update(PYTHONPATH=f'{tree / "src"}{os.pathsep}{tree}', PYTHONDONTWRITEBYTECODE='1', HYPOTHESIS_PROFILE='gate')

def run(label, targets):
    xml = review / f'{label}.xml'
    log = review / f'{label}.log'
    result = subprocess.run([str(python), '-m', 'pytest', '-q', '--tb=short', '-p', 'no:cacheprovider', f'--junitxml={xml}', *targets], cwd=tree, env=env, text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=180)
    log.write_text(result.stdout)
    suites = list(ET.parse(xml).getroot().iter('testsuite'))
    counts = {key: sum(int(suite.get(key, '0')) for suite in suites) for key in ('tests', 'failures', 'errors', 'skipped')}
    return {'exit': result.returncode, **counts, 'log': str(log.relative_to(root)), 'junit': str(xml.relative_to(root)), 'test_targets': targets}

target = ['tests/unit/risk/test_kill_switch.py::test_guard_release_applies_the_configured_resume_brake']
baseline = run('strengthened-baseline', target)
assert baseline['exit'] == 0 and baseline['tests'] == 2 and baseline['errors'] == 0
report['strengthened_baseline'] = baseline
source_path = tree / 'src/trader_domain/risk_state.py'
original = source_path.read_bytes()
mutations = {item['id']: item for item in json.loads((review / 'mutations.json').read_text())}
for id in ('R8-M67', 'R8-M68'):
    mutation = mutations[id]
    old = mutation['old'].encode()
    assert original.count(old) == 1
    try:
        source_path.write_bytes(original.replace(old, mutation['new'].encode(), 1))
        followup = run(f'{id}-strengthened', target)
        assert followup['exit'] == 1 and followup['failures'] > 0 and followup['errors'] == 0
    finally:
        source_path.write_bytes(original)
    entry = next(item for item in report['results'] if item['id'] == id)
    entry['first_pass'] = {key: entry[key] for key in ('exit', 'tests', 'failures', 'errors', 'skipped', 'log', 'junit', 'status')}
    entry.update(followup, status='killed', byte_exact_restored=source_path.read_bytes() == original, strengthened_test=True)
    print(id, followup, flush=True)
sha = lambda path: hashlib.sha256(path.read_bytes()).hexdigest()
report['test_strengthening'] = {'scope': 'isolated copy only; parent independently applied same patch to main', 'patch': str((review / 'test-strengthening.patch').relative_to(root)), 'test': test_rel, 'sha256_after': sha(test_copy), 'matches_main_test': test_copy.read_bytes() == (root / test_rel).read_bytes(), 'reason': 'A multiplier-only omission survived while both state and policy used default .5; custom multiplier .25 and seven trades expose that omission.'}
report['copy_sources_restored'] = sha(source_path) == report['source_sha256']['src/trader_domain/risk_state.py']
report['main_sources_unchanged'] = sha(root / 'src/trader_domain/risk_state.py') == report['source_sha256']['src/trader_domain/risk_state.py']
report['summary'] = {status: sum(item['status'] == status for item in report['results']) for status in ('killed', 'survived', 'target_mismatch', 'infrastructure_error')}
report['status'] = 'passed' if report['summary']['killed'] == len(report['results']) and report['copy_sources_restored'] else 'needs_review'
report_path.write_text(json.dumps(report, indent=2) + '\n')
lines = ['# R8 final mutation review', '', '27/27 mutants killed: 18 original and 9 focused regression mutants.', 'Initial selected baseline: 46 parametrized cases passed; strengthened guard-release baseline: 2 cases passed.', '', 'Multiplier-only omission R8-M68 first survived the default-policy test. The custom .25 multiplier / seven-trade policy case now kills it. The patch was applied to the isolated copy; the parent independently added the same patch to main. Initial evidence is preserved in first-pass-results.json and original logs.', '', '| ID | Result | Matches | Failures | Errors | Byte-exact restored |', '|---|---|---:|---:|---:|---|']
for item in report['results']:
    lines.append(f"| {item['id']} | {item['status']} | {item['old_matches']} | {item.get('failures')} | {item.get('errors')} | {item.get('byte_exact_restored')} |")
lines += ['', f"Summary: {json.dumps(report['summary'])}.", f"Copy restored: {report['copy_sources_restored']}; main mutation source unchanged: {report['main_sources_unchanged']}.", 'No missing source/test targets or collection/infrastructure errors. Every kill exits 1 with at least one test failure and zero errors.', 'Per-mutant logs/JUnit XML and exact test-strengthening.patch are beside results.json.']
(review / 'summary.md').write_text('\n'.join(lines) + '\n')
print(report['summary'], flush=True)
