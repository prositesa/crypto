"""Bounded Windows offline checks for the three newly added R12 regressions."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import time
import xml.etree.ElementTree as ET

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
WT = ROOT / '.claude/worktrees/codex-phase4-integration'
FILES = ('src/trader/admin/ctl/risk_wiring.py', 'tests/unit/ctl/test_risk_command.py', 'tests/unit/ctl/risk_support.py')
NODES = (
    'tests/unit/ctl/test_risk_command.py::test_r12_optional_public_read_failure_reaches_the_native_verdict',
    'tests/unit/ctl/test_risk_command.py::test_r12_nontrading_symbol_is_refused_without_requesting_its_depth',
    'tests/unit/ctl/test_risk_command.py::test_r12_required_clock_and_unexpected_errors_remain_not_run',
)


def pins():
    return {rel: hashlib.sha256((WT / rel).read_bytes()).hexdigest() for rel in FILES}


parser = argparse.ArgumentParser()
parser.add_argument('label')
args = parser.parse_args()
run = HERE / args.label
run.mkdir(exist_ok=False)
temp = run / 'temp'
temp.mkdir()
before = pins()
env = os.environ.copy()
env.update({'PYTHONPATH': str(WT / 'src') + os.pathsep + str(WT), 'PYTHONDONTWRITEBYTECODE': '1', 'PYTHONUNBUFFERED': '1', 'TEMP': str(temp), 'TMP': str(temp), 'HYPOTHESIS_STORAGE_DIRECTORY': str(run / 'hypothesis')})
command = [str(ROOT / '.venv/Scripts/python.exe'), '-m', 'pytest', '-o', 'addopts=', '-p', 'no:cacheprovider', '--basetemp', str(run / 'basetemp'), '--junitxml', str(run / 'results.xml'), '-q', *NODES]
started = time.monotonic_ns()
with (run / 'run.log').open('xb') as log:
    result = subprocess.run(command, cwd=WT, env=env, stdout=log, stderr=subprocess.STDOUT, check=False, timeout=240)
elapsed = time.monotonic_ns() - started
after = pins()
assert before == after
suite = ET.parse(run / 'results.xml').getroot()
cases = list(suite.iter('testcase'))
rows = []
for case in cases:
    failures = [child.tag for child in case if child.tag in ('failure', 'error', 'skipped')]
    rows.append({'class': case.get('classname'), 'name': case.get('name'), 'outcomes': failures or ['pass']})
receipt = {'status': 'WINDOWS_OFFLINE_TERMINAL', 'command': command, 'cwd': str(WT), 'selected_nodes': list(NODES), 'elapsed_ns': elapsed, 'exit': result.returncode, 'source_before': before, 'source_after': after, 'source_unchanged_during_run': before == after, 'cases': rows, 'executed_case_count': sum(not row['name'].endswith('.py') for row in rows), 'raw_sha256': hashlib.sha256((run / 'run.log').read_bytes()).hexdigest(), 'xml_sha256': hashlib.sha256((run / 'results.xml').read_bytes()).hexdigest(), 'no_network_or_native_fact_substitution': True}
(run / 'receipt.json').write_text(json.dumps(receipt, indent=2, sort_keys=True) + '\n', encoding='ascii')
print(json.dumps({'exit': result.returncode, 'cases': rows, 'receipt_sha256': hashlib.sha256((run / 'receipt.json').read_bytes()).hexdigest()}))
raise SystemExit(result.returncode)
