from pathlib import Path
base=Path('C:/Users/NSDAA/CRYPTO/.cache/p6-full-closure/p5-financial-async-owner-20261104');split=base/'split-goals'
a=split/'retained-job-v1/files/tests/unit/service/test_retained_job.py'
t=a.read_text(encoding='utf-8').replace('    asyncio.get_running_loop().call_soon(progress.append, "control yielded")\n    pending = asyncio.create_task(method())','    pending = asyncio.create_task(method())\n    asyncio.get_running_loop().call_soon(progress.append, "control yielded")');a.write_bytes(t.encode('utf-8'))
p=split/'financial-facade-v1/files/tests/unit/service/test_financial_owner.py'
t=p.read_text(encoding='utf-8')
t=t.replace('from tests.unit.config.support import row\n','').replace('from trader.config.keys import EXEC_REPORT_WAIT_MS\n','').replace('from trader.config.settings import build_settings\n','').replace('    from trader.config.settings import Settings\n','')
t=t.replace('from tests.unit.service.test_app import settings_at','from tests.unit.execution.test_order_table import native\nfrom tests.unit.service.test_app import settings_at')
t=t.replace('from trader_domain.clock import ManualClock','from trader_domain.clock import ManualClock\nfrom trader_domain.exchange_models import OrderStatus\nfrom trader_domain.exec_machine import OrderState')
start=t.index('def settings(');end=t.index('def native_directory',start);t=t[:start]+t[end:]
t=t.replace('config = settings(tmp_path, 2000)','config = settings_at(tmp_path / "settings-DATA")')
t=t.replace('@pytest.mark.parametrize("fault", ["native_conflict", "expired_deadline"])','@pytest.mark.parametrize(\n    ("fault", "action"),\n    [("native_conflict", "fill"), ("expired_deadline", "fill"), ("expired_deadline", "outcome")],\n)')
t=t.replace('tmp_path: Path, fault: str\n','tmp_path: Path, fault: str, action: str\n')
anchor='''                    assert_empty(owner)
                    assert owner.last_error is None
                assert await owner.close'''
replace='''                    assert_empty(owner)
                    assert owner.last_error is None
                    assert financial_count(current) == before
                    assert outbox(current.fill) == events
                    assert fill_count(current.fill) == 0
                    assert_current(current)
                    method = owner.fill if action == "fill" else owner.outcome
                    evidence = partial(current) if action == "fill" else native(
                        current.fill.order, OrderStatus.CANCELED, Decimal(0), exchange_ms=1200
                    )
                    result = await method(
                        current.fill.dispatch.key, current.fill.order, evidence,
                        deadline_ns=now + 10_000_000_000,
                    )
                    assert not result.duplicate
                    assert result.order.state is (
                        OrderState.PARTIALLY_FILLED if action == "fill" else OrderState.CANCELED
                    )
                assert await owner.close'''
assert anchor in t;t=t.replace(anchor,replace)
start=t.index('        assert financial_count(current) == before\n        assert outbox(current.fill) == events\n');end=t.index('\n\ndef test_job_expiring',start)
t=t[:start]+'''        added = int(fault == "expired_deadline")
        assert financial_count(current) == before + added
        if added:
            assert len(outbox(current.fill)) == len(events) + 1
        else:
            assert outbox(current.fill) == events
        assert fill_count(current.fill) == int(added and action == "fill")
        assert_current(current)
'''+t[end:]
p.write_bytes(t.encode('utf-8'))
s=(base/'static_split_second.py').read_text(encoding='utf-8').replace('ruff-second.json','ruff-third.json').replace('mypy-second.log','mypy-third.log').replace('mypy-second.json','mypy-third.json').replace('mypy-cache-second','mypy-cache-third')
(base/'static_split_third.py').write_bytes(s.encode('utf-8'))
