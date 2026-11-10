"""Physical PAPER fixtures whose imports leave execution_bootstrap genuinely cold.

These are audited fixture DATA and real unstarted public owners. They grant no
HUMAN publication, funding, financial startup, execution or LIVE permission.
"""

from collections.abc import AsyncIterator, Iterator
from contextlib import asynccontextmanager, contextmanager
from pathlib import Path

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.config.support import bootstrap_text, row
from tests.unit.store.test_native_configuration import _seed_data

from trader.adapters.base.transport.httpx2_transport import Httpx2Transport
from trader.admin.ctl.market_real_wiring import BinanceMarketWiring
from trader.admin.ctl.market_source import BinanceMarketSource
from trader.config.keys import EXEC_REPORT_WAIT_MS, PHASE_5_JOURNAL_KEYS
from trader.config.settings import Settings, build_settings, load_settings
from trader.store import core_database_settings
from trader.store.connection import WriterConnection
from trader.store.runtime import ExecutionStoreRuntime
from trader.store.writer_thread import WriterThread
from trader_domain.clock import SystemClock


@contextmanager
def actual_core(
    directory: Path, clock: SystemClock
) -> Iterator[tuple[Settings, ExecutionStoreRuntime, WriterThread]]:
    """Same functional wait/config rows and original physical Store as the warm fixture."""
    paths = {}
    for name in ("data_dir", "backups_dir", "logs_dir", "run_dir"):
        target = directory / name
        target.mkdir(mode=0o700, parents=True)
        paths[name] = str(target)
    bootstrap = directory / "bootstrap.toml"
    bootstrap.write_text(
        bootstrap_text(paths=paths, extra="[service]\nshutdown_timeout_s = 20\n"),
        encoding="utf-8",
    )
    base = load_settings(bootstrap)
    key = next(key for key in PHASE_5_JOURNAL_KEYS if key.name == "exec.journal.db_timeout_ms")
    rows = (
        row(key, str(FUNCTIONAL_JOURNAL_WAIT_MS)),
        row(EXEC_REPORT_WAIT_MS, str(FUNCTIONAL_JOURNAL_WAIT_MS)),
    )
    settings = build_settings(base.bootstrap, rows)
    store = ExecutionStoreRuntime(clock, journal_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    try:
        store.open_writer(
            core_database_settings(Path(settings.bootstrap.paths.data_dir)),
            wait_for_dead_holder=True,
        )

        def seed(_owner: WriterThread, writer: WriterConnection) -> None:
            for document in rows:
                _seed_data(writer, document, clock)

        store.startup_call(seed)
        owner = store.startup_call(lambda actual, _writer: actual)
        yield settings, store, owner
    finally:
        store.close()


@asynccontextmanager
async def actual_unstarted_public_source(clock: SystemClock) -> AsyncIterator[BinanceMarketSource]:
    """Original unstarted Source/Hub/HTTP; no substitute market or financial facts."""
    wiring = BinanceMarketWiring.production()
    async with wiring.runtime(clock) as runtime:
        source = runtime.hub._store._source_operations._sink
        assert type(source) is BinanceMarketSource
        assert not runtime.hub.running
        assert type(source._bundle._transport) is Httpx2Transport
        assert source._bundle._transport._in_flight == 0
        yield source
