"""Reuse the recorded runner for only the five actual pre-repair failures."""
from pathlib import Path
import hashlib
import json
import xml.etree.ElementTree as ET

root = Path('C:/Users/NSDAA/CRYPTO/.cache/continuation-20261024')
original = root / 'hardening_shared_compat.py'
xml = root / 'hardening-recovery/shared/compat-windows/results.xml'
nodes = []
for case in ET.parse(xml).getroot().iter('testcase'):
    if case.find('failure') is not None:
        assert case.attrib['classname'] == 'tests.unit.risk.test_engine_execution_caps'
        nodes.append('tests/unit/risk/test_engine_execution_caps.py::' + case.attrib['name'])
assert len(nodes) == 5 and len(set(nodes)) == 5
code = original.read_text(encoding='utf-8')
code = code.replace('shared/compat-windows', 'shared/compat-five-repaired-r2')
needle = "paths = ['tests/unit/risk/' + name for name in tests]"
assert code.count(needle) == 1
code = code.replace(needle, 'paths = ' + repr(nodes))
code = code.replace('(tree / name for name in paths)', "(tree / name.split('::', 1)[0] for name in paths)")
receipt = {'original_runner_sha256': hashlib.sha256(original.read_bytes()).hexdigest(),
           'failure_xml_sha256': hashlib.sha256(xml.read_bytes()).hexdigest(),
           'derived_runner_sha256': hashlib.sha256(code.encode()).hexdigest(), 'nodes': nodes,
           'reason': 'Exact failed-node rerun after native whole-order pool rounding repair; no full305 repeat.'}
derived = root / 'hardening_shared_five_generated_r2.py'
assert not derived.exists()
derived.write_text(code, encoding='utf-8')
(root / 'hardening-recovery/shared/five-selection-r2.json').write_text(json.dumps(receipt, indent=2) + '\n', encoding='utf-8')
exec(compile(code, str(derived), 'exec'), {'__name__': '__main__', '__file__': str(derived)})
