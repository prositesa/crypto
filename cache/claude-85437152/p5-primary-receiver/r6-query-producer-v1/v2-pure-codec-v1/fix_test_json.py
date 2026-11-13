from pathlib import Path
p = Path(__file__).parent / 'candidate/tests/unit/store/test_paper_primary_effect_completion_v2.py'
s = p.read_text(encoding='utf-8')
s = s.replace('from trader_domain.risk_intent import OrderKind, RiskBook', 'from trader_domain.risk_intent import OrderKind, RiskBook\nfrom trader_domain.risk_records import plain_object')
s = s.replace('loads_strict(value.to_bytes()),', 'plain_object(loads_strict(value.to_bytes())),')
s = s.replace('loads_strict(completion.to_bytes())', 'plain_object(loads_strict(completion.to_bytes()))')
s = s.replace('loads_strict(value.plan_origin_json)', 'loads_strict(value.plan_origin_json.encode("ascii"))')
s = s.replace('loads_strict(completion.discharges_json)', 'loads_strict(completion.discharges_json.encode("ascii"))')
s = s.replace('    assert primary_effect_debt(debt.event_id, value).effects == (', '    pending = primary_effect_debt(debt.event_id, value)\n    assert pending is not None\n    assert pending.effects == (')
s = s.replace('    effects = primary_effect_debt("1" * 64, value).effects', '    pending = primary_effect_debt("1" * 64, value)\n    assert pending is not None\n    effects = pending.effects')
s = s.replace('    row = loads_strict(completion.discharges_json.encode("ascii"))[0]', '    rows = loads_strict(completion.discharges_json.encode("ascii"))\n    assert type(rows) is list\n    row = rows[0]')
s = s.replace('    data: dict[str, Any] = plain_object(loads_strict(completion.to_bytes()))', '    data = plain_object(loads_strict(completion.to_bytes()))')
s = s.replace('operation="SUBMIT_ORDER",', 'operation="CANCEL_ORDER" if canceled else "SUBMIT_ORDER",')
p.write_text(s, encoding='utf-8', newline='\n')
