"""Two new finite helper donation controls; no edits to the running v6 bundle."""
from pathlib import Path
import ast

HERE = Path(__file__).resolve().parent
names = ('tests/unit/ctl/test_paper_fee_wiring.py', 'tests/unit/ctl/test_native_risk_policy_binding.py')
for name in names:
    target = HERE / 'test-candidates-v7' / name
    assert not target.exists()
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes((HERE / 'test-candidates-v6' / name).read_bytes())
target = HERE / 'test-candidates-v7' / names[1]
source = target.read_text()
anchor = 'from trader.risk.memory_store import Committed, InvalidCommit, Stale'
assert source.count(anchor) == 1
source = source.replace(anchor, 'from trader.risk import paper_config as configured_source\n' + anchor)
anchor = '@pytest.mark.parametrize("name", ["_check_risk_model", "_risk_current"])'
assert source.count(anchor) == 1
source = source.replace(anchor, '@pytest.mark.parametrize("name", ["_check_risk_model", "_risk_current", "_same_context_risk_value"])')
anchor = '            mutation.setattr(PaperConfigurationOwner, name, donated)'
assert source.count(anchor) == 1
source = source.replace(anchor, '''            if name == "_same_context_risk_value":
                mutation.setattr(configured_source, name, donated)
            else:
                mutation.setattr(PaperConfigurationOwner, name, donated)''')
ast.parse(source)
target.write_text(source, newline='\n')
