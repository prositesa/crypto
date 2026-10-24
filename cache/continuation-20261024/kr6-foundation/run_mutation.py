"""K6-5: the real native-429 stop test must kill a discarded-stop mutant."""
import ast
import difflib
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import xml.etree.ElementTree as ET

ROOT = Path('C:/Users/NSDAA/CRYPTO')
EVIDENCE = ROOT/'.cache/continuation-20261024/kr6-foundation'
SOURCE = ROOT/'.claude/worktrees/codex-kr6-public-foundation/src/trader/adapters/kraken/budget.py'
PYTHON = ROOT/'.venv/Scripts/python.exe'
RUNNER = EVIDENCE/'run_checks.py'
DEST = EVIDENCE/'K6-5'
DEST.mkdir(parents=True, exist_ok=True)
original = SOURCE.read_bytes()
before = hashlib.sha256(original).hexdigest()
baseline = json.loads((EVIDENCE/'pytest-outcomes-final/receipt.json').read_text(encoding='utf-8'))
assert baseline['returncode'] == 0 and baseline['pins_unchanged']
assert baseline['pins_after']['src/trader/adapters/kraken/budget.py'] == before
(DEST/'budget-original.py').write_bytes(original)
text = original.decode('utf-8')
old = 'public_stop = outcome.http_status in {403, 429} or ('
new = 'public_stop = outcome.http_status in {403} or ('
assert text.count(old) == 1
mutant = text.replace(old, new)
ast.parse(mutant)
(DEST/'budget-mutant.py').write_text(mutant, encoding='utf-8', newline='\n')
(DEST/'mutant.patch').write_text(''.join(difflib.unified_diff(text.splitlines(keepends=True), mutant.splitlines(keepends=True), fromfile='original/budget.py', tofile='mutant/budget.py')), encoding='utf-8')
try:
    SOURCE.write_text(mutant, encoding='utf-8', newline='\n')
    result = subprocess.run([str(PYTHON), '-I', str(RUNNER), 'mutant-429'], cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding='utf-8', errors='replace', timeout=180)
    (DEST/'mutant-driver.log').write_text(result.stdout, encoding='utf-8')
    mutant_code = result.returncode
finally:
    SOURCE.write_bytes(original)
    assert SOURCE.read_bytes() == original
restored = subprocess.run([str(PYTHON), '-I', str(RUNNER), 'restored-429'], cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding='utf-8', errors='replace', timeout=180)
(DEST/'restored-driver.log').write_text(restored.stdout, encoding='utf-8')
failed_cases = ET.parse(EVIDENCE/'mutant-429/junit.xml').findall('.//testcase')
good_cases = ET.parse(EVIDENCE/'restored-429/junit.xml').findall('.//testcase')
assert mutant_code == 1 and len(failed_cases) == 1
failure = failed_cases[0].find('failure')
assert failure is not None and 'DID NOT RAISE' in (failure.text or '')
assert failed_cases[0].find('error') is None
assert restored.returncode == 0 and len(good_cases) == 1
assert good_cases[0].find('failure') is None and good_cases[0].find('error') is None
after = hashlib.sha256(SOURCE.read_bytes()).hexdigest()
assert after == before
receipt = {'status': 'BASELINE_GREEN_MUTANT_ACTUAL_FAILURE_RESTORED_GREEN', 'node': 'tests/unit/adapters/kraken/test_budget.py::test_http_429_stops_the_shared_public_pool_for_600_seconds', 'baseline': 'pytest-outcomes-final/junit.xml', 'baseline_result': '82PASS includes exact429 node', 'mutant_result': '1FAIL 0ERROR 0SKIP; native BudgetRefusal not raised', 'restored_result': '1PASS 0FAIL 0ERROR 0SKIP', 'mutant_returncode': mutant_code, 'restored_returncode': restored.returncode, 'original_sha256': before, 'mutant_sha256': hashlib.sha256(mutant.encode('utf-8')).hexdigest(), 'restored_sha256': after, 'source_restored_byte_exact': True, 'scope': 'Single own-file one-token documented429-stop removal; no new unique test credit for rechecks'}
(DEST/'receipt.json').write_text(json.dumps(receipt, indent=2)+'\n', encoding='utf-8')
print(json.dumps(receipt))
