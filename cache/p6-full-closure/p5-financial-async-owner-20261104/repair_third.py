from pathlib import Path
out=Path('C:/Users/NSDAA/CRYPTO/.cache/p6-full-closure/p5-financial-async-owner-20261104')
p=out/'files/tests/unit/service/test_financial_owner.py'
t=p.read_text(encoding='utf-8')
t=t.replace('    from trader_domain.exec_machine import OrderEvidence\n    from trader.config.settings import Settings\n    from trader.store.connection import WriterConnection\n','    from trader.config.settings import Settings\n    from trader.store.connection import WriterConnection\n    from trader_domain.exec_machine import OrderEvidence\n')
t=t.replace('def assert_retained(owner: FinancialOwner, *, running: bool) -> None:', 'def assert_empty(owner: FinancialOwner) -> None:\n    assert not owner.uncollected\n    assert not owner.pending\n\n\ndef assert_retained(owner: FinancialOwner, *, running: bool) -> None:')
t=t.replace('                assert not owner.uncollected\n','                assert_empty(owner)\n')
p.write_bytes(t.encode('utf-8'))
first=(out/'static_second.py').read_text(encoding='utf-8').replace('ruff-second.json','ruff-third.json').replace('mypy-second.log','mypy-third.log').replace('mypy-second.json','mypy-third.json').replace('mypy-cache-second','mypy-cache-third')
(out/'static_third.py').write_bytes(first.encode('utf-8'))
