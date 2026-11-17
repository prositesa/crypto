"""Old-source lifecycle witness using ONLY APIs already present at PR48@4c1386.

Queues and relay are the original explicitly synthetic unit rig. This proves
actual old ControlWorker.run handling, not native Core/Root authentication.
No account_control producer/module, new constructor keyword or new method is
needed for collection or execution. The original unsupported-control exception
must remain visible in the BEFORE run; cleanup does not catch or relabel it.
"""

import asyncio

import pytest

from tests.unit.brain.test_control_worker import relay, rig, run_unit, start
from tests.unit.brain.test_wire import ACCOUNT, SESSION
from trader_domain.brain_wire import AccountStatusCheckV1, LinkFrame, LinkVerb, SignInState, SignOut


@pytest.mark.parametrize("verb", [LinkVerb.ACCOUNT_CHECK, LinkVerb.SIGNOUT])
def test_account_control_preserves_original_worker_lifecycle(
    verb: LinkVerb,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def exercise() -> None:
        worker, core, transport = rig(monkeypatch)
        running = asyncio.create_task(worker.run())
        observed: asyncio.Task[LinkFrame] | None = None
        try:
            body = (
                AccountStatusCheckV1(
                    operation_version=1,
                    account_id=ACCOUNT,
                    session_id=SESSION,
                    operation_id="1" * 64,
                    context_sha256="2" * 64,
                )
                if verb is LinkVerb.ACCOUNT_CHECK
                else SignOut(account_id=ACCOUNT)
            )
            core.incoming.put_nowait(LinkFrame(verb, body))
            core.incoming.put_nowait(start())
            observed = asyncio.create_task(core.next())
            done, _ = await asyncio.wait({running, observed}, return_when=asyncio.FIRST_COMPLETED)
            if running in done:
                await running  # OLD source's genuine unsupported-control exception is preserved.
            event = relay(await observed)
            assert event.state is SignInState.STARTING
            assert not running.done()
            assert not core.closed.is_set()
            assert transport.accounts == [ACCOUNT]
            assert worker.last_refusal == (
                "status_operation_refused"
                if verb is LinkVerb.ACCOUNT_CHECK
                else "logout_producer_held"
            )
        finally:
            if observed is not None and not observed.done():
                observed.cancel()
                await asyncio.gather(observed, return_exceptions=True)
            await worker.shutdown()

    run_unit(exercise())
