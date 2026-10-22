"""Original byte-exact architecture AST scanners; metadata-only conftest, no product imports."""
import ast
import dataclasses
import hashlib
import json
from pathlib import Path
import sys
import types

ROOT = Path('C:/Users/NSDAA/CRYPTO')
HERE = Path(__file__).resolve().parent
SOURCE = HERE / 'candidates-v6'
OUT = HERE / 'original-scanners-v6'
HELPERS = OUT / 'architecture-helpers'
assert not OUT.exists()
OUT.mkdir()
sha = lambda raw: hashlib.sha256(raw).hexdigest()
reference = ROOT / '.cache/brain-design/quality-uplift-20261022/canonical-grounding-context-v1/actual-new5/architecture-helper-pins.json'
expected = json.loads(reference.read_bytes())
for relative, pin in expected.items():
    raw = (ROOT / relative).read_bytes()
    assert sha(raw) == pin, relative
    dest = HELPERS / relative
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(raw)
assert len(expected) == 7
sys.path.insert(0, str(HELPERS))
metadata = types.ModuleType('tests.conftest')
metadata.PROJECT_ROOT = SOURCE
sys.modules['tests.conftest'] = metadata
from tests.architecture.rules.hygiene import scan_import_time_state, scan_suppressions
from tests.architecture.rules.scope import scan_scope_law

rows = []
for path in sorted((SOURCE / 'src').rglob('*.py')):
    relative = path.relative_to(SOURCE).as_posix()
    raw = path.read_bytes()
    text = raw.decode('utf-8')
    tree = ast.parse(raw, filename=relative)
    findings = []
    for scanner in (scan_import_time_state, scan_scope_law):
        findings.extend(dataclasses.asdict(item) for item in scanner(tree, relative))
    findings.extend(dataclasses.asdict(item) for item in scan_suppressions(text, relative))
    rows.append({'path': relative, 'sha256': sha(raw), 'findings': findings})
assert len(rows) == 4
assert not any(name.startswith('trader') for name in sys.modules)
assert 'hypothesis' not in sys.modules
assert sys.modules['tests.conftest'] is metadata
assert not hasattr(metadata, '__file__')
for relative, pin in expected.items():
    assert sha((HELPERS / relative).read_bytes()) == pin
    assert sha((ROOT / relative).read_bytes()) == pin
receipt = {'status': 'ORIGINAL_HYG_SCOPE_PROJECTION_ONLY', 'targets': rows,
           'helper_pins': expected, 'reference_pinfile_sha256': sha(reference.read_bytes()),
           'helper_sha256': sha(Path(__file__).read_bytes()), 'scanner_exemptions_or_grants': [],
           'conftest_projection': 'metadata-only PROJECT_ROOT, no actual conftest or Hypothesis execution',
           'product_imports': False, 'functional_runtime': False, 'actual_architecture_acceptance': False}
(OUT / 'receipt.json').write_bytes((json.dumps(receipt, indent=2) + '\n').encode())
print(json.dumps({'targets': len(rows), 'findings': sum(len(row['findings']) for row in rows),
                  'receipt_sha256': sha((OUT/'receipt.json').read_bytes())}))
raise SystemExit(int(any(row['findings'] for row in rows)))
