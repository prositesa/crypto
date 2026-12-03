"""P5 synthetic PAPER reconstruction on SAME Venue/actual FULL, never a quality clear.

Native GAP_REPLAY Source remains a separate owner port. The same original
Writer enforces caller H before money COMMIT; no native permission or FM2 replay.
"""

import asyncio
import threading
from collections.abc import AsyncIterator, Awaitable, Callable, Iterator
from contextlib import asynccontextmanager, contextmanager, suppress
from decimal import Decimal
from pathlib import Path

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.paper import Intents, Rig, order, rig
from trader.adapters.paper.gap_replay import (
    GapReplayBounds,
    PaperGapFundingHistory,
    PaperGapHistoryLoader,
    PaperGapReconstruction,
)
from trader.adapters.paper.settings import PaperSettings
from trader.adapters.paper.venue import PaperVenue
from trader.store.audit_db import AuditLog
from trader.store.connection import WriterConnection
from trader.store.errors import StatementRefusedError
from trader.store.migrate import paper_database_settings
from trader.store.repos.paper import PaperRepository
from trader.store.writer_thread import WriterThread
from trader_domain.clock import NS_PER_MS
from trader_domain.contract_family import ContractVenue
from trader_domain.exchange_models import Side
from trader_domain.exec_ids import BookLetter, ClientIdRole, DispatchKey, DispatchPurpose, client_id
from trader_domain.mark_price_klines import MarkPriceBar, MarkPriceKlinePage
from trader_domain.market_models import KlineBar, KlinePage
from trader_domain.paper_gap import PaperGapHistoryUnavailableError, PaperGapRange
from trader_domain.paper_ports import PaperSaved, PaperTransition, encode_transition
from trader_domain.paper_queue import QueuePolicy
from trader_domain.paper_results import PaperResultQuality
from trader_domain.venue_gap import GapFundingPrint
from trader_domain.venue_models import (
    AlgoRequest,
    AlgoType,
    RespType,
    StpMode,
    WorkingType,
)
from trader_domain.venue_ports import DispatchToken
from trader_domain.venue_profile import VenueProfile

D = Decimal
MINUTE_NS = 60_000_000_000


def horizon(r: Rig) -> int:
    return r.clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS


@contextmanager
def original_rig(directory: Path, *, rtt_ms: float = 0.0) -> Iterator[Rig]:
    with rig(directory, rtt_ms=rtt_ms) as r:
        # Original Writer/Repository/fixture, with the approved functional wait.
        r.owner.close()
        r.owner = WriterThread(
            paper_database_settings(directory, busy_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS), r.clock
        )
        r.repo = PaperRepository(r.owner)
        r.venue = PaperVenue(r.settings, r.market, r.wire, r.repo, Intents(), r.waiter)
        yield r


class History:
    """Explicit original page DATA; no financial/Store acknowledgement."""

    def __init__(self, window: PaperGapRange) -> None:
        self.window = window
        self.calls: list[str] = []
        self.before_contract: Callable[[], Awaitable[None]] | None = None
        self.after_contract: Callable[[], None] | None = None
        self.empty = False
        self.inflight = False

    async def fetch_klines(
        self, venue: ContractVenue, symbol: str, timeframe: str, limit: int, end_ms: int | None
    ) -> KlinePage:
        self.calls.append("contract")
        self.inflight = True
        try:
            if self.before_contract is not None:
                await self.before_contract()
            if self.after_contract is not None:
                self.after_contract()
            return KlinePage(
                venue=venue,
                symbol=symbol,
                interval=timeframe,
                bars=()
                if self.empty
                else (
                    KlineBar(
                        open_time_ms=self.window.start_open_ms,
                        close_time_ms=self.window.stop_open_ms - 1,
                        open=D(100),
                        high=D(105),
                        low=D(90),
                        close=D(100),
                        volume=D(3),
                        quote_volume=D(300),
                        trades=3,
                        taker_buy_volume=D(1),
                        taker_buy_quote_volume=D(100),
                    ),
                ),
                forming_dropped=False,
                requested_limit=limit,
                end_ms=end_ms,
                fetched_utc_ns=self.window.stop_open_ms * NS_PER_MS,
            )
        finally:
            self.inflight = False

    async def fetch_mark_price_klines(
        self, venue: ContractVenue, symbol: str, timeframe: str, limit: int, end_ms: int | None
    ) -> MarkPriceKlinePage:
        self.calls.append("mark")
        return MarkPriceKlinePage(
            venue=venue,
            symbol=symbol,
            interval=timeframe,
            bars=(
                MarkPriceBar(
                    open_time_ms=self.window.start_open_ms,
                    close_time_ms=self.window.stop_open_ms - 1,
                    open=D(100),
                    high=D(105),
                    low=D(90),
                    close=D(100),
                ),
            ),
            forming_dropped=False,
            requested_limit=limit,
            end_ms=end_ms,
            fetched_utc_ns=self.window.stop_open_ms * NS_PER_MS,
            exchange_now_ms=self.window.stop_open_ms,
            uncertainty_ms=0,
        )


class Funding:
    def __init__(self, value: PaperGapFundingHistory | None) -> None:
        self.value = value
        self.calls: list[tuple[PaperGapRange, int, int]] = []

    async def read(
        self, window: PaperGapRange, *, deadline_ns: int, max_prints: int
    ) -> PaperGapFundingHistory | None:
        self.calls.append((window, deadline_ns, max_prints))
        return self.value


def request(r: Rig) -> PaperGapReconstruction:
    saved = r.repo.latest(r.settings.scope)
    assert saved is not None
    start = saved.transition.state.engines[0].last_time_ns // NS_PER_MS
    return PaperGapReconstruction(
        saved,
        PaperGapRange(r.settings.profiles[0].key, start, start + 60_000),
        GapReplayBounds(max_bars=1, max_pages=2, max_rows=2, max_funding_prints=1),
    )


async def resting(r: Rig) -> PaperGapReconstruction:
    value = order(r.settings.profiles[0], price="97")
    await r.venue.submit_order(DispatchToken(value.dispatch_key), value, deadline_ns=horizon(r))
    cut = request(r)
    r.clock.advance_ns(MINUTE_NS)
    return cut


def stop(r: Rig) -> AlgoRequest:
    p = r.settings.profiles[0]
    dispatch = DispatchKey("ti_" + "0" * 25 + "2", DispatchPurpose.PROTECT_STOP, 0, 0)
    return AlgoRequest(
        scope=p.capabilities.scope,
        key=p.key,
        dispatch_key=dispatch,
        envelope=None,
        client_id=client_id(dispatch, ClientIdRole.STP, BookLetter.PAPER, p.key.segment, 0),
        side=Side.SELL,
        stp=StpMode.NONE,
        resp_type=RespType.RESULT,
        algo_type=AlgoType.STOP_MARKET,
        quantity=None,
        trigger_price=D(91),
        limit_price=None,
        tif=None,
        good_till_date_ms=None,
        working_type=WorkingType.MARK_PRICE,
        reduce_only=False,
        close_position=True,
        price_protect=False,
        callback_rate=None,
        activation_price=None,
    )


async def rebuild(r: Rig, cut: PaperGapReconstruction, source: History) -> PaperSaved:
    return await r.venue.reconstruct_gap(
        cut,
        PaperGapHistoryLoader(source),
        Funding(PaperGapFundingHistory(cut.window, ())),
        deadline_ns=horizon(r),
    )


def test_same_venue_adverse_fill_is_full_before_reply_and_survives_reopen(tmp_path: Path) -> None:
    async def scenario() -> None:
        with original_rig(tmp_path / "paper") as r:
            cut = await resting(r)
            source = History(cut.window)
            saved = await rebuild(r, cut, source)
            assert saved.revision == cut.saved.revision + 1
            assert saved.transition.operation == "GAP_REPLAY"
            assert saved.transition.format_version == 2
            engine = saved.transition.state.engines[0]
            assert (engine.quantity, engine.entry_price, engine.wallet) == (
                D(1),
                D(97),
                D("99999.9806"),
            )
            assert len(engine.fills) == 1
            assert (
                engine.fills[0].price,
                engine.fills[0].commission,
                engine.fills[0].gap_replay,
            ) == (D(97), D("0.0194"), True)
            assert engine.frame is not None
            assert engine.frame.bids == engine.frame.asks == ()
            assert source.calls == ["contract", "mark"]
            r.owner.call(
                lambda writer: AuditLog(writer, r.clock).verify(),
                wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
            )
            r.restart()
            assert r.repo.latest(r.settings.scope) == saved
            recovered = r.repo.latest(r.settings.scope)
            assert recovered is not None
            assert encode_transition(recovered.transition) == encode_transition(saved.transition)

    asyncio.run(scenario())


def test_actual_funding_then_stop_and_gap_quality_remain_durable_incomplete(tmp_path: Path) -> None:
    async def scenario() -> None:
        with original_rig(tmp_path / "paper") as r:
            value = order(r.settings.profiles[0])
            await r.venue.submit_order(
                DispatchToken(value.dispatch_key), value, deadline_ns=horizon(r)
            )
            protective = stop(r)
            await r.venue.submit_algo(
                DispatchToken(protective.dispatch_key), protective, deadline_ns=horizon(r)
            )
            cut = request(r)
            r.repo.result_baseline()
            r.clock.advance_ns(MINUTE_NS)
            deadline = horizon(r)
            r.repo.record_restart_results(r.clock.now_utc_ns(), deadline_ns=deadline)
            source = History(cut.window)
            funding = Funding(
                PaperGapFundingHistory(
                    cut.window,
                    (
                        GapFundingPrint(
                            "recorded-funding-1",
                            D("0.01"),
                            cut.window.start_open_ms * NS_PER_MS,
                            D(100),
                        ),
                    ),
                )
            )
            saved = await r.venue.reconstruct_gap(
                cut, PaperGapHistoryLoader(source), funding, deadline_ns=deadline
            )
            engine = saved.transition.state.engines[0]
            assert engine.quantity == 0
            assert engine.wallet == D("99988.904")
            assert engine.income[0].amount == D(-1)
            assert (engine.fills[-1].price, engine.fills[-1].gap_replay) == (D(91), True)
            assert funding.calls == [(cut.window, deadline, 1)]
            affected = tuple(
                row
                for row in r.repo.result_batches(r.settings.scope, after=0, limit=64)
                if row.saved.revision >= cut.saved.revision
            )
            assert affected
            assert all(row.quality is PaperResultQuality.INCOMPLETE for row in affected)
            assert not r.repo.learning_batches(r.settings.scope, after=cut.saved.sequence, limit=64)
            r.restart()
            assert r.repo.latest(r.settings.scope) == saved
            results = r.repo.result_batches(r.settings.scope, after=cut.saved.sequence, limit=64)
            assert len(results) == 1
            assert results[0].quality is PaperResultQuality.INCOMPLETE

    asyncio.run(scenario())


def test_completed_duplicate_replays_before_expired_clock_or_history(tmp_path: Path) -> None:
    async def scenario() -> None:
        with original_rig(tmp_path / "paper") as r:
            cut = await resting(r)
            source = History(cut.window)
            saved = await rebuild(r, cut, source)
            r.restart()
            # An unavailable new read cannot supersede the first acknowledged input.
            unavailable = History(cut.window)
            unavailable.empty = True
            repeated = await r.venue.reconstruct_gap(
                cut, PaperGapHistoryLoader(unavailable), Funding(None), deadline_ns=0
            )
            assert repeated == saved
            assert unavailable.calls == []
            assert r.repo.latest(r.settings.scope) == saved

    asyncio.run(scenario())


@pytest.mark.parametrize("kind", ["funding", "history", "deadline", "page", "rows"])
def test_missing_or_bounded_inputs_never_commit_money(tmp_path: Path, kind: str) -> None:
    async def scenario() -> None:
        with original_rig(tmp_path / "paper") as r:
            cut = await resting(r)
            source = History(cut.window)
            funding = Funding(PaperGapFundingHistory(cut.window, ()))
            deadline = horizon(r)
            if kind == "funding":
                funding = Funding(None)
            elif kind == "history":
                source.empty = True
            elif kind == "deadline":
                source.after_contract = lambda: r.clock.advance_ns(
                    deadline - r.clock.monotonic_ns()
                )
            elif kind == "page":
                cut = PaperGapReconstruction(cut.saved, cut.window, GapReplayBounds(1, 1, 2, 1))
            else:
                cut = PaperGapReconstruction(cut.saved, cut.window, GapReplayBounds(1, 2, 1, 1))
            with pytest.raises((PaperGapHistoryUnavailableError, TimeoutError)):
                await r.venue.reconstruct_gap(
                    cut, PaperGapHistoryLoader(source), funding, deadline_ns=deadline
                )
            assert r.repo.latest(r.settings.scope) == cut.saved
            if kind == "deadline":
                assert source.calls == ["contract"]
                assert not funding.calls

    asyncio.run(scenario())


def test_fresh_cut_conflict_after_history_does_not_overwrite_new_live_state(tmp_path: Path) -> None:
    async def scenario() -> None:
        with original_rig(tmp_path / "paper") as r:
            cut = await resting(r)
            source = History(cut.window)

            async def publish() -> None:
                r.inputs.publish(new_book=True)
                await r.venue.refresh()

            source.before_contract = publish
            async with asyncio.timeout(FUNCTIONAL_JOURNAL_WAIT_MS / 1000):
                with pytest.raises(PaperGapHistoryUnavailableError, match="saved cut changed"):
                    await rebuild(r, cut, source)
            current = r.repo.latest(r.settings.scope)
            assert current is not None
            assert current.revision == cut.saved.revision + 1
            assert current.transition.operation == "MARKET"
            assert current.transition.state.engines[0].quantity == 0

    asyncio.run(scenario())


@asynccontextmanager
async def blocked_history(
    r: Rig, cut: PaperGapReconstruction, source: History
) -> AsyncIterator[asyncio.Task[PaperSaved]]:
    entered, release = asyncio.Event(), asyncio.Event()

    async def block() -> None:
        entered.set()
        await release.wait()

    source.before_contract = block
    task = asyncio.create_task(rebuild(r, cut, source))
    try:
        await entered.wait()
        yield task
    finally:
        release.set()
        if not task.done():
            task.cancel()
        with suppress(asyncio.CancelledError):
            await task


def test_history_cancellation_closes_owned_read_without_state_change(tmp_path: Path) -> None:
    async def scenario() -> None:
        with original_rig(tmp_path / "paper") as r:
            cut = await resting(r)
            source = History(cut.window)
            async with asyncio.timeout(FUNCTIONAL_JOURNAL_WAIT_MS / 1000):
                async with blocked_history(r, cut, source) as task:
                    task.cancel()
                    with pytest.raises(asyncio.CancelledError):
                        await task
                    assert not source.inflight
            assert r.repo.latest(r.settings.scope) == cut.saved

    asyncio.run(scenario())


def test_partial_original_processed_minute_refuses_before_history(tmp_path: Path) -> None:
    async def scenario() -> None:
        with original_rig(tmp_path / "paper") as r:
            value = order(r.settings.profiles[0], price="97")
            await r.venue.submit_order(
                DispatchToken(value.dispatch_key), value, deadline_ns=horizon(r)
            )
            r.clock.advance_ns(1_000_000)
            r.inputs.publish(new_book=True)
            await r.venue.refresh()
            saved = r.repo.latest(r.settings.scope)
            assert saved is not None
            assert saved.transition.state.engines[0].last_time_ns % MINUTE_NS == 1_000_000
            minute = saved.transition.state.engines[0].last_time_ns // MINUTE_NS * 60_000
            cut = PaperGapReconstruction(
                saved,
                PaperGapRange(value.key, minute, minute + 60_000),
                GapReplayBounds(1, 2, 2, 1),
            )
            r.clock.advance_ns(MINUTE_NS)
            source = History(cut.window)
            with pytest.raises(PaperGapHistoryUnavailableError, match="partial/FM2"):
                await rebuild(r, cut, source)
            assert not source.calls
            assert r.repo.latest(r.settings.scope) == saved

    asyncio.run(scenario())


def test_fm2_original_profile_is_not_downgraded_to_ohlc(tmp_path: Path) -> None:
    async def scenario() -> None:
        with original_rig(tmp_path / "paper") as r:
            base = r.settings.profiles[0]
            configured = VenueProfile.model_validate(
                {**dict(base), "maker_queue": QueuePolicy("BASE", D(1), D("0.001"))},
                strict=True,
            )
            r.settings = PaperSettings.model_validate(
                {**dict(r.settings), "profiles": (configured,), "fill_model_version": 2},
                strict=True,
            )
            r.venue = PaperVenue(r.settings, r.market, r.wire, r.repo, Intents(), r.waiter)
            await r.venue.balances(deadline_ns=horizon(r))
            cut = request(r)
            r.clock.advance_ns(MINUTE_NS)
            source = History(cut.window)
            with pytest.raises(PaperGapHistoryUnavailableError, match="partial/FM2"):
                await rebuild(r, cut, source)
            assert not source.calls
            assert r.repo.latest(r.settings.scope) == cut.saved

    asyncio.run(scenario())


@asynccontextmanager
async def physical_full_before_ack(
    r: Rig,
    cut: PaperGapReconstruction,
    monkeypatch: pytest.MonkeyPatch,
    *,
    expected_error: type[BaseException] | None = None,
) -> AsyncIterator[tuple[asyncio.Task[PaperSaved], PaperSaved, asyncio.Event]]:
    """Delay only delivery of the actual original repository FULL result."""
    full, release = asyncio.Event(), asyncio.Event()
    original = r.repo.commit_with_deadline

    async def delayed(transition: PaperTransition, *, deadline_ns: int) -> PaperSaved:
        acknowledged = await original(transition, deadline_ns=deadline_ns)
        if transition.operation == "GAP_REPLAY":
            full.set()
            await release.wait()
        return acknowledged

    monkeypatch.setattr(r.repo, "commit_with_deadline", delayed)
    task = asyncio.create_task(rebuild(r, cut, History(cut.window)))
    try:
        await full.wait()
        physical = r.repo.latest(r.settings.scope)
        assert physical is not None
        assert physical.transition.operation == "GAP_REPLAY"
        yield task, physical, release
    finally:
        release.set()
        try:
            await task
        except BaseException as error:
            if expected_error is None or not isinstance(error, expected_error):
                raise


def test_full_reply_order_never_reinstalls_older_gap_over_newer_current_cache(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def scenario() -> None:
        with original_rig(tmp_path / "paper") as r:
            cut = await resting(r)
            async with asyncio.timeout(FUNCTIONAL_JOURNAL_WAIT_MS / 1000):
                async with physical_full_before_ack(r, cut, monkeypatch) as (
                    task,
                    physical,
                    release,
                ):
                    r.inputs.publish(new_book=True)
                    await r.venue.refresh()
                    newer = r.repo.latest(r.settings.scope)
                    assert newer is not None
                    assert newer.revision == physical.revision + 1
                    assert newer.transition.operation == "MARKET"
                    release.set()
                    assert await task == physical
                    assert r.repo.latest(r.settings.scope) == newer
                    assert r.venue._saved == newer
                    repeated = await r.venue.reconstruct_gap(
                        cut,
                        PaperGapHistoryLoader(History(cut.window)),
                        Funding(None),
                        deadline_ns=0,
                    )
                    assert repeated == physical
                    assert r.venue._saved == newer

    asyncio.run(scenario())


def test_cancel_after_actual_full_finishes_owned_install_then_propagates(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def scenario() -> None:
        with original_rig(tmp_path / "paper") as r:
            cut = await resting(r)
            async with asyncio.timeout(FUNCTIONAL_JOURNAL_WAIT_MS / 1000):
                async with physical_full_before_ack(
                    r, cut, monkeypatch, expected_error=asyncio.CancelledError
                ) as (task, physical, release):
                    task.cancel()
                    # The acknowledgement below is the actual FULL, not task.done().
                    assert r.repo.latest(r.settings.scope) == physical
                    release.set()
                    with pytest.raises(asyncio.CancelledError):
                        await task
                    assert r.venue._saved == physical
                    assert (
                        await r.venue.reconstruct_gap(
                            cut,
                            PaperGapHistoryLoader(History(cut.window)),
                            Funding(None),
                            deadline_ns=0,
                        )
                        == physical
                    )

    asyncio.run(scenario())


def test_expiry_after_actual_full_retains_install_and_original_replay(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def scenario() -> None:
        with original_rig(tmp_path / "paper") as r:
            cut = await resting(r)
            async with asyncio.timeout(FUNCTIONAL_JOURNAL_WAIT_MS / 1000):
                async with physical_full_before_ack(
                    r, cut, monkeypatch, expected_error=TimeoutError
                ) as (task, physical, release):
                    r.clock.advance_ns(FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS)
                    release.set()
                    with pytest.raises(TimeoutError, match="PAPER_GAP_REPLAY_DEADLINE"):
                        await task
                    assert r.venue._saved == physical
                    assert r.repo.latest(r.settings.scope) == physical
                    assert (
                        await r.venue.reconstruct_gap(
                            cut,
                            PaperGapHistoryLoader(History(cut.window)),
                            Funding(None),
                            deadline_ns=0,
                        )
                        == physical
                    )

    asyncio.run(scenario())


def test_expired_queued_gap_cannot_begin_money_full(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def scenario() -> None:
        with original_rig(tmp_path / "paper") as r:
            cut = await resting(r)
            entered, release = threading.Event(), threading.Event()
            queued = asyncio.Event()
            original = r.repo.commit_with_deadline
            blocker: asyncio.Task[None] | None = None

            def hold_original_writer(_writer: WriterConnection) -> None:
                entered.set()
                if not release.wait(FUNCTIONAL_JOURNAL_WAIT_MS / 1000):
                    raise TimeoutError("test Writer barrier did not retire")

            async def enqueue(transition: PaperTransition, *, deadline_ns: int) -> PaperSaved:
                nonlocal blocker
                blocker = asyncio.create_task(r.owner.run(hold_original_writer))
                assert await asyncio.to_thread(entered.wait, FUNCTIONAL_JOURNAL_WAIT_MS / 1000)
                queued.set()
                return await original(transition, deadline_ns=deadline_ns)

            monkeypatch.setattr(r.repo, "commit_with_deadline", enqueue)
            caller = asyncio.create_task(rebuild(r, cut, History(cut.window)))
            try:
                async with asyncio.timeout(FUNCTIONAL_JOURNAL_WAIT_MS / 1000):
                    await queued.wait()
                    # The same H expires while the actual Writer is still occupied.
                    r.clock.advance_ns(FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS)
                    release.set()
                    with pytest.raises(TimeoutError, match="PAPER_COMMIT_DEADLINE"):
                        await caller
                    assert r.repo.latest(r.settings.scope) == cut.saved
                    r.owner.call(
                        lambda writer: AuditLog(writer, r.clock).verify(),
                        wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
                    )
            finally:
                release.set()
                if blocker is not None:
                    await blocker
                if not caller.done():
                    with pytest.raises(TimeoutError):
                        await caller

    asyncio.run(scenario())


def test_original_sql_then_expiry_before_commit_rolls_back(tmp_path: Path) -> None:
    with original_rig(tmp_path / "paper") as r:
        deadline = horizon(r)

        def check() -> None:
            if r.clock.monotonic_ns() >= deadline:
                raise TimeoutError("original transaction H")

        def operation(writer: WriterConnection) -> None:
            writer.execute("CREATE TABLE deadline_probe(value INTEGER NOT NULL)")

            def staged() -> None:
                with writer.transaction(check=check):
                    writer.execute("INSERT INTO deadline_probe(value) VALUES(?)", (7,))
                    r.clock.advance_ns(deadline - r.clock.monotonic_ns())

            with pytest.raises(TimeoutError, match="original transaction H"):
                staged()
            assert writer.query("SELECT value FROM deadline_probe") == []
            with writer.transaction():
                writer.execute("INSERT INTO deadline_probe(value) VALUES(?)", (8,))
            assert writer.query("SELECT value FROM deadline_probe") == [(8,)]

        r.owner.call(operation, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)


@pytest.mark.parametrize("nested", [False, True])
def test_original_sql_progress_remains_bound_after_nested_read(
    tmp_path: Path, nested: bool, monkeypatch: pytest.MonkeyPatch
) -> None:
    with original_rig(tmp_path / "paper") as r:
        deadline = horizon(r)
        querying = False
        in_original_sql = False
        query_checks = 0
        failure = TimeoutError("original SQL progress H")

        def check() -> None:
            nonlocal query_checks
            if querying and in_original_sql:
                query_checks += 1
                r.clock.advance_ns(deadline - r.clock.monotonic_ns())
            if r.clock.monotonic_ns() >= deadline:
                raise failure

        def operation(writer: WriterConnection) -> None:
            nonlocal querying
            writer.execute("CREATE TABLE deadline_progress(value INTEGER NOT NULL)")
            original_execution = writer._config_execution

            @contextmanager
            def execution(sql: str) -> Iterator[None]:
                nonlocal in_original_sql
                with original_execution(sql):
                    in_original_sql = True
                    try:
                        yield
                    finally:
                        in_original_sql = False

            # Observe the original SQLite execute span; keep its authorizer/SQL untouched.
            monkeypatch.setattr(writer, "_config_execution", execution)

            def staged() -> None:
                nonlocal querying
                with writer.transaction(check=check):
                    writer.execute("INSERT INTO deadline_progress(value) VALUES(?)", (7,))
                    if nested:
                        with writer.read_budget(check):
                            assert writer.query("SELECT value FROM deadline_progress") == [(7,)]
                    querying = True
                    writer.query(
                        "WITH RECURSIVE n(x) AS "
                        "(VALUES(1) UNION ALL SELECT x+1 FROM n WHERE x<1000000) "
                        "SELECT SUM(x) FROM n"
                    )

            with pytest.raises(TimeoutError) as caught:
                staged()
            querying = False
            assert caught.value is failure
            assert query_checks == 1
            assert writer.query("SELECT value FROM deadline_progress") == []
            with writer.transaction():
                writer.execute("INSERT INTO deadline_progress(value) VALUES(?)", (8,))
            assert writer.query("SELECT value FROM deadline_progress") == [(8,)]

        r.owner.call(operation, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)


def test_transaction_h_preserves_original_read_authorizer_and_retirement(tmp_path: Path) -> None:
    with original_rig(tmp_path / "paper") as r:
        deadline = horizon(r)

        def check() -> None:
            if r.clock.monotonic_ns() >= deadline:
                raise TimeoutError("original transaction H")

        def operation(writer: WriterConnection) -> None:
            writer.execute("CREATE TABLE deadline_authorizer(value INTEGER NOT NULL)")
            with writer.transaction(check=check):
                writer.execute("INSERT INTO deadline_authorizer(value) VALUES(?)", (7,))
                with writer.read_budget(check):
                    assert writer.query("SELECT value FROM deadline_authorizer") == [(7,)]
                    with pytest.raises(StatementRefusedError):
                        writer.execute("INSERT INTO deadline_authorizer(value) VALUES(?)", (99,))
                writer.execute("INSERT INTO deadline_authorizer(value) VALUES(?)", (8,))
            assert writer.query("SELECT value FROM deadline_authorizer") == [(7,), (8,)]

        r.owner.call(operation, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)


def test_original_commit_keeps_writer_only_transaction_instrumentation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def scenario() -> None:
        with original_rig(tmp_path / "paper") as r:
            calls: list[str] = []
            original = WriterConnection.transaction

            @contextmanager
            def pause(writer: WriterConnection) -> Iterator[None]:
                with original(writer):
                    yield
                calls.append("actual FULL returned")

            monkeypatch.setattr(WriterConnection, "transaction", pause)
            value = order(r.settings.profiles[0])
            await r.venue.submit_order(
                DispatchToken(value.dispatch_key), value, deadline_ns=horizon(r)
            )
            saved = r.repo.latest(r.settings.scope)
            assert saved is not None
            assert calls
            engine = saved.transition.state.engines[0]
            assert (engine.quantity, engine.entry_price, engine.wallet) == (
                D(1),
                D(101),
                D("99999.9495"),
            )
            r.owner.call(
                lambda writer: AuditLog(writer, r.clock).verify(),
                wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
            )

    asyncio.run(scenario())


@pytest.mark.parametrize("kind", ["body", "cleanup", "cancel"])
def test_observed_h_does_not_hide_distinct_body_cleanup_or_cancel(
    tmp_path: Path, kind: str
) -> None:
    with original_rig(tmp_path / "paper") as r:
        deadline = horizon(r)
        budget_error = TimeoutError("actual observed transaction H")
        distinct: BaseException
        if kind == "cancel":
            distinct = asyncio.CancelledError("actual caller cancellation after H")
        elif kind == "cleanup":
            distinct = OSError("actual owned cleanup failed after H")
        else:
            distinct = RuntimeError("actual body failed after H")

        def check() -> None:
            if r.clock.monotonic_ns() >= deadline:
                raise budget_error

        @contextmanager
        def owned_cleanup() -> Iterator[None]:
            try:
                yield
            finally:
                if kind == "cleanup":
                    raise distinct

        def operation(writer: WriterConnection) -> None:
            before = writer.query("SELECT COUNT(*) FROM audit_log")
            count = before[0][0]
            assert type(count) is int

            def append(action: str) -> None:
                AuditLog(writer, r.clock).append_pending(action, {"case": kind}, r.repo.context)

            def staged() -> None:
                with writer.transaction(check=check):
                    append("P13_DEADLINE_ERROR_STAGED")
                    with owned_cleanup():
                        r.clock.advance_ns(deadline - r.clock.monotonic_ns())
                        with pytest.raises(TimeoutError) as observed:
                            writer.check_transaction_budget()
                        assert observed.value is budget_error
                        if kind != "cleanup":
                            raise distinct

            with pytest.raises(BaseExceptionGroup) as caught:
                staged()
            assert caught.value.exceptions == (budget_error, distinct)
            assert writer.query("SELECT COUNT(*) FROM audit_log") == before
            with writer.transaction():
                append("P13_AFTER_DEADLINE_ERROR")
            assert writer.query("SELECT COUNT(*) FROM audit_log") == [(count + 1,)]
            AuditLog(writer, r.clock).verify()

        r.owner.call(operation, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
