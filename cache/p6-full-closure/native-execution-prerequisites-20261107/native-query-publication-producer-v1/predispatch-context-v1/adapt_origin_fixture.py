import ast
from pathlib import Path

root = Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/p5-native-query-publication')
p = root / 'tests/unit/service/test_order_records.py'
text = p.read_text(encoding='utf-8')
name = 'test_actual_native_market_plan_origin_reaches_same_tx1_and_keeps_original_reference'
tree = ast.parse(text)
node = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == name)
lines = text.splitlines(keepends=True)
body = ''.join(lines[node.lineno-1:node.end_lineno])
start = body.index('                plans = NativeMarketPlans(')
end = body.index('\n        asyncio.run(run())', start)
block = body[start:end]
assert block.count('terms=_terms(policy),') == 1
block = block.replace('terms=_terms(policy),', 'terms=_terms(policy),\n                    projection=projection,')
old = 'assert payload["format"] == "trader.native-plan-origin.v1"'
assert block.count(old) == 1
block = block.replace(old, 'assert payload["format"] == "trader.native-plan-origin.v2"')
marker = '                    assert facts.capabilities.scope == capabilities._scope\n'
assert block.count(marker) == 1
extra = '''                    read_context = loads_strict(payload["read_context_json"].encode("ascii"))
                    assert isinstance(read_context, dict)
                    assert set(payload) == {"format", "approval_json", "spec_json", "facts_json", "request_json", "record_json", "read_context_json"}
                    assert set(read_context) == {"format", "dispatch_key", "request_sha256", "boot_id", "position_json", "fills_cursor", "fills_until_ms", "pre_fill_ids", "position_received_mono_ns", "fills_received_mono_ns", "position_result_sha256", "fills_result_sha256"}
                    assert read_context["dispatch_key"] == key_text(current.key)
                    assert read_context["fills_cursor"] == read_calls[-1][1]["startTime"]
                    assert read_context["fills_until_ms"] == int(read_calls[-1][1]["endTime"])
                    assert read_context["pre_fill_ids"] == []
                    persisted = await asyncio.to_thread(current.records._machine.read, current.key)
                    assert persisted.fills_cursor == read_context["fills_cursor"]
                    assert persisted.pre_dispatch_position == TypeAdapter(VenuePosition).validate_json(read_context["position_json"], strict=True)
                    assert current.records._machine._plan_origin is None
                    assert not plans._dispatch_reads
                    # Exact legacy six-field codec stays readable; it does not
                    # retrofill any historical None baseline or grant custody.
                    legacy = {key: value for key, value in payload.items() if key != "read_context_json"}
                    legacy["format"] = "trader.native-plan-origin.v1"
                    record = DispatchRecord.from_body(loads_strict(payload["record_json"].encode("ascii")))
                    encoded_legacy = canonical_bytes(legacy)
                    assert machine_module._validated_plan_origin(encoded_legacy, record, approved).encode("ascii") == encoded_legacy
                    assert loads_strict(encoded_legacy)["format"] == "trader.native-plan-origin.v1"
'''
block = block.replace(marker, marker + extra)
replacement = ('                async with _predispatch_projection_data(\n'
               '                    monkeypatch, settings, actual.runtime, financial, key\n'
               '                ) as (projection, read_calls):\n' +
               ''.join('    ' + line if line.strip() else line for line in block.splitlines(keepends=True)))
body = body[:start] + replacement + body[end:]
insertion = '    from tests.unit.service.test_runtime_inputs import _predispatch_projection_data  # noqa: PLC0415\n    from trader_domain.exec_journal import DispatchRecord  # noqa: PLC0415\n    from trader_domain.venue_models import VenuePosition  # noqa: PLC0415\n'
marker = '    _publish_data(monkeypatch)'
assert body.count(marker) == 1
body = body.replace(marker, insertion + '\n' + marker)
body = body.replace('native_machine_risk(directory, requested_leverage=1)', 'native_machine_risk(directory, requested_leverage=1, journal_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)')
lines[node.lineno-1:node.end_lineno] = [body]
new = ''.join(lines)
ast.parse(new)
p.write_text(new, encoding='utf-8', newline='\n')
