from pathlib import Path
base=Path('C:/Users/NSDAA/CRYPTO/.cache/p6-full-closure/p5-financial-async-owner-20261104')
split=base/'split-goals'
a=split/'retained-job-v1/files/tests/unit/service/test_retained_job.py'
t=a.read_text(encoding='utf-8').replace('store, financial = current.risk.runtime, current.risk.durable','store = current.risk.runtime');a.write_bytes(t.encode('utf-8'))
b=split/'financial-facade-v1/files/tests/unit/service/test_financial_owner.py'
t=b.read_text(encoding='utf-8');start=t.index('def test_worker_failure');end=t.index('\n\ndef test_job_expiring',start)
t=t[:start]+'''@pytest.mark.parametrize("fault", ["native_conflict", "expired_deadline"])
def test_refusal_has_no_effect_and_retains_native_error_or_expired_admission_semantics(
    tmp_path: Path, fault: str,
) -> None:
    config = settings(tmp_path, 2000)
    with native_fill_rig(native_directory(tmp_path)) as current:
        before, events = financial_count(current), outbox(current.fill)
        bad = replace(current.fill.order, quantity=current.fill.order.quantity + Decimal(1))
        owners: list[FinancialOwner] = []

        async def case() -> None:
            owner = FinancialOwner(
                config, current.risk.runtime, current.risk.durable, current.publisher
            )
            owners.append(owner)
            now = current.risk.runtime.clock.monotonic_ns()
            deadline = now + 10_000_000_000 if fault == "native_conflict" else now
            try:
                if fault == "native_conflict":
                    with pytest.raises(OmsConflictError):
                        await owner.fill(
                            current.fill.dispatch.key, bad, partial(current), deadline_ns=deadline
                        )
                    assert owner.last_error == "OmsConflictError"
                    assert_empty(owner)
                    with pytest.raises(RuntimeError, match="FAILED"):
                        await owner.fill(
                            current.fill.dispatch.key, current.fill.order, partial(current),
                            deadline_ns=deadline,
                        )
                else:
                    with pytest.raises(TimeoutError, match="DEADLINE_EXPIRED"):
                        await owner.fill(
                            current.fill.dispatch.key, current.fill.order, partial(current),
                            deadline_ns=deadline,
                        )
                    assert_empty(owner)
                    assert owner.last_error is None
                assert await owner.close(deadline_ns=deadline) is None
                assert await owner.close(deadline_ns=deadline) is None
                assert owner.release_ready
            finally:
                await owner.quiesce()

        try:
            asyncio.run(case())
        finally:
            for owner in owners:
                owner._jobs._pool.shutdown(wait=True, cancel_futures=False)
        assert financial_count(current) == before
        assert outbox(current.fill) == events
        assert fill_count(current.fill) == 0
        assert_current(current)
'''+t[end:]
b.write_bytes(t.encode('utf-8'))
old=(base/'static_split_first.py').read_text(encoding='utf-8');offset=old.index('python=str(')
script=old[:old.index("p=a/'files/tests/")]+old[offset:]
script=script.replace('ruff-first.json','ruff-second.json').replace('mypy-first.log','mypy-second.log').replace('mypy-first.json','mypy-second.json').replace('mypy-cache-first','mypy-cache-second')
(base/'static_split_second.py').write_bytes(script.encode('utf-8'))
