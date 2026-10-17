"""Property tests of the writer/reader pair against a plain Python model (AR-DB-01, DB-01).

Model: a list of committed values. A transaction either commits all of its inserts or none of
them; a reader sees exactly the committed list, in insertion order, after every step.
"""

import itertools
from pathlib import Path

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from tests.unit.store.support import STEP_1B_NS, windows_only
from trader.store import (
    DatabaseSettings,
    InvariantStatus,
    Store,
    SynchronousMode,
    WriterConnection,
)
from trader_domain.clock import ManualClock

pytestmark = windows_only

# One transaction: the values it inserts and whether it ends in COMMIT (True) or ROLLBACK.
transactions = st.lists(
    st.tuples(
        st.lists(st.text(max_size=12), max_size=4),
        st.booleans(),
    ),
    max_size=8,
)


class _Rollback(Exception):  # noqa: N818 - control flow marker for the test only
    """Raised inside a transaction block to make it roll back."""


def _abort() -> None:
    """Leave the transaction block by an exception, which rolls the transaction back."""
    raise _Rollback


def run_transaction(writer: WriterConnection, values: list[str], *, commit: bool) -> bool:
    """Insert ``values`` in one transaction that ends in COMMIT or ROLLBACK; True if committed."""
    try:
        with writer.transaction():
            for value in values:
                writer.execute("INSERT INTO kv (v) VALUES (?)", (value,))
            if not commit:
                _abort()
    except _Rollback:
        return False
    return True


@pytest.fixture(scope="module")
def base_dir(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """One directory for every generated example; each example uses its own file name."""
    return tmp_path_factory.mktemp("properties")


@pytest.fixture(scope="module")
def names() -> "itertools.count[int]":
    """A counter that gives every example its own database file."""
    return itertools.count()


# Each example opens a Store with fsync (synchronous=FULL on core.db): capped at 40 examples so the
# unit suite stays quick; the cap is explicit and overrides the Hypothesis profile.
FILESYSTEM_EXAMPLES = 40


@settings(max_examples=FILESYSTEM_EXAMPLES)
@given(transactions, st.sampled_from(list(SynchronousMode)))
def test_property_reader_sees_exactly_the_committed_values(
    base_dir: Path,
    names: "itertools.count[int]",
    plan: list[tuple[list[str], bool]],
    synchronous: SynchronousMode,
) -> None:
    db_settings = DatabaseSettings(
        path=base_dir / f"prop-{next(names)}.db", synchronous=synchronous
    )
    model: list[str] = []
    with Store(ManualClock(STEP_1B_NS)) as store:
        writer = store.open_writer(db_settings)
        writer.execute("CREATE TABLE kv (id INTEGER PRIMARY KEY, v TEXT NOT NULL) STRICT")
        reader = store.open_reader(db_settings)
        for values, commit in plan:
            if run_transaction(writer, values, commit=commit):
                model.extend(values)
            assert [row[0] for row in reader.query("SELECT v FROM kv ORDER BY id")] == model
        assert all(row.status is not InvariantStatus.VIOLATED for row in store.verify_handles())


@settings(max_examples=FILESYSTEM_EXAMPLES)
@given(st.lists(st.text(max_size=12), max_size=10))
def test_property_values_round_trip_unchanged(
    base_dir: Path, names: "itertools.count[int]", values: list[str]
) -> None:
    """Text goes in as bound parameters and comes out byte for byte (including odd Unicode)."""
    db_settings = DatabaseSettings(
        path=base_dir / f"round-{next(names)}.db", synchronous=SynchronousMode.NORMAL
    )
    with Store(ManualClock(STEP_1B_NS)) as store:
        writer = store.open_writer(db_settings)
        writer.execute("CREATE TABLE kv (id INTEGER PRIMARY KEY, v TEXT NOT NULL) STRICT")
        writer.executemany("INSERT INTO kv (v) VALUES (?)", [(value,) for value in values])
        reader = store.open_reader(db_settings)
        assert [row[0] for row in reader.query("SELECT v FROM kv ORDER BY id")] == values
