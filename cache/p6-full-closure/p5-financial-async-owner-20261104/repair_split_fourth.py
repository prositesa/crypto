from pathlib import Path
base=Path('C:/Users/NSDAA/CRYPTO/.cache/p6-full-closure/p5-financial-async-owner-20261104');split=base/'split-goals'
p=split/'financial-facade-v1/files/tests/unit/service/test_financial_owner.py';t=p.read_text(encoding='utf-8')
end=t.index('from __future__')
t='''"""Actual native financial owners; business/settings/deadline facts DATA.

Real report-key registration required; no sender/LIVE/authenticated shim lease.
"""

'''+t[end:]
t=t.replace('    fault: str,\n) -> None:', '    fault: str,\n    action: str,\n) -> None:')
t=t.replace('if TYPE_CHECKING:\n    from pathlib import Path\n','if TYPE_CHECKING:\n    from pathlib import Path\n\n    from tests.unit.execution.test_native_oms_outcome import NativeFillRig\n')
anchor='\n\n@pytest.mark.parametrize(\n    ("fault", "action"),'
helper='''

def assert_no_effect(current: NativeFillRig, before: int, events: object) -> None:
    assert financial_count(current) == before
    assert outbox(current.fill) == events
    assert fill_count(current.fill) == 0
    assert_current(current)
'''
assert anchor in t;t=t.replace(anchor,helper+anchor)
t=t.replace('''                    assert financial_count(current) == before
                    assert outbox(current.fill) == events
                    assert fill_count(current.fill) == 0
                    assert_current(current)
''','''                    assert_no_effect(current, before, events)
''')
t=t.replace('''        assert financial_count(current) == before
        assert outbox(current.fill) == events
        assert fill_count(current.fill) == 0
        assert_current(current)
''','''        assert_no_effect(current, before, events)
''')
p.write_bytes(t.encode('utf-8'))
p=split/'financial-facade-v1/files/src/trader/sys/service/financial_owner.py';t=p.read_text(encoding='utf-8');end=t.index('# ruff:')
t='''"""SAME Store/publisher facade; original native financial policy/seals unchanged.

Borrowed Store lives until release_ready; retained cleanup awaits quiesce.
Deadlines are trusted DATA. Engine/shim/Stack binding, recovery and reap are OPEN.
"""

'''+t[end:];p.write_bytes(t.encode('utf-8'))
s=(base/'static_split_third.py').read_text(encoding='utf-8').replace('ruff-third.json','ruff-fourth.json').replace('mypy-third.log','mypy-fourth.log').replace('mypy-third.json','mypy-fourth.json').replace('mypy-cache-third','mypy-cache-fourth');(base/'static_split_fourth.py').write_bytes(s.encode('utf-8'))
