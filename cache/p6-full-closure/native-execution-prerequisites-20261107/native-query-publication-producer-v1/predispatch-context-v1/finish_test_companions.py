import ast
from pathlib import Path

root = Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/p5-native-query-publication')
p = root / 'tests/unit/service/test_order_records.py'
text = p.read_text(encoding='utf-8')
needle = '                        report = await current.engine.submit(intent, deadline_ns=DEADLINE)'
assert text.count(needle) == 1
block = '''                        original_stage = current.records._machine._stage_plan_origin

                        def stage(
                            token: object,
                            prepared: machine_module.PreparedEntry,
                            record: DispatchRecord,
                            order: OrderRecord,
                            origin: bytes,
                            *,
                            retained_read_context: object | None = None,
                        ) -> machine_module._PlanOrigin:
                            # Complete genuine native frame, changing ONLY the
                            # registered opaque reference. A DTO/shell is no issuer.
                            with pytest.raises(machine_module.OrderMachineError, match="NATIVE_READ_CONTEXT_REQUIRED"):
                                original_stage(token, prepared, record, order, origin, retained_read_context=object())
                            assert current.records._machine._plan_origin is None
                            return original_stage(token, prepared, record, order, origin, retained_read_context=retained_read_context)

                        monkeypatch.setattr(current.records._machine, "_stage_plan_origin", stage)
'''
text = text.replace(needle, block + needle)
ast.parse(text)
p.write_text(text, encoding='utf-8', newline='\n')
# All additions belong at the verified module end; no old assertion/body moves.
for rel, first, last in (
    ('tests/unit/service/test_runtime_inputs.py', '_predispatch_projection_data', 'test_predispatch_original_deadline_after_each_private_await_never_issues_context'),
    ('tests/unit/store/test_order_machine.py', '_predispatch_context_codec_data', 'test_closed_predispatch_context_refuses_shape_or_position_binding'),
):
    p = root / rel
    text = p.read_text(encoding='utf-8')
    nodes = {n.name: n for n in ast.parse(text).body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))}
    begin = min([nodes[first].lineno] + [d.lineno for d in nodes[first].decorator_list]) - 1
    end = nodes[last].end_lineno
    assert end is not None
    lines = text.splitlines(keepends=True)
    added = ''.join(lines[begin:end])
    del lines[begin:end]
    result = ''.join(lines).rstrip() + '\n\n\n' + added.rstrip() + '\n'
    ast.parse(result)
    p.write_text(result, encoding='utf-8', newline='\n')
