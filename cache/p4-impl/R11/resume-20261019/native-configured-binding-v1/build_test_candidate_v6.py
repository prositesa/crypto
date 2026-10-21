from pathlib import Path
import ast

HERE = Path(__file__).resolve().parent
names = ('tests/unit/ctl/test_paper_fee_wiring.py', 'tests/unit/ctl/test_native_risk_policy_binding.py')
for name in names:
    target = HERE / 'test-candidates-v6' / name
    assert not target.exists()
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes((HERE / 'test-candidates-v5' / name).read_bytes())
target = HERE / 'test-candidates-v6' / names[1]
source = target.read_text()
start = source.index('    if field == "limits":', source.index('def _changed('))
end = source.index('    if field == "method":', start)
source = source[:start] + '''    if field in {"limits", "decimal-limits"}:
        values = case[2].to_values()
        if field == "limits":
            values[keys.RISK_MAX_OPEN_POSITIONS.name] = case[2].max_open_positions + 1
        else:
            values[keys.RISK_MAX_NET_EXPOSURE_FRACTION.name] = (
                case[2].max_net_exposure_fraction - D(".001")
            )
        limits = RiskLimitSet.from_values(values, status=case[2].status)
        return case[0], case[1], limits, *case[3:]
''' + source[end:]
ast.parse(source)
target.write_text(source, newline='\n')
