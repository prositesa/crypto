"""B7's real journal-derived provider history; recorded state grants no live authority.

All account ids, statuses and paths are synthetic. The two literal digest oracles
were computed from explicitly written B0 field values using standard JSON/SHA256,
not generated from ProviderBook output. No provider/identity collector is run.
"""

from pathlib import Path
from typing import TYPE_CHECKING, Final, cast

import pytest
from pydantic import ValidationError

from tests.unit.brain.test_record_v2 import terminal
from trader.agent.brain import journal as journal_module
from trader.agent.brain.journal import BrainJournal, JournalBrokenError
from trader.agent.brain.providers_state import ProviderBook, provider_state_digest
from trader_domain.brain_catalog import ProviderId
from trader_domain.brain_identity import (
    EmailState,
    IdentityBinding,
    IdentityObservation,
    IdentityReason,
    IdentitySource,
)
from trader_domain.brain_records import (
    GENESIS_HASH,
    CheckpointRecord,
    JournalEntry,
    ProviderBookState,
    ProviderStateRecord,
    SecurityEventKind,
    SecurityEventRecord,
    verify_chain,
)
from trader_domain.brain_wire import ProviderStatusReport
from trader_domain.clock import NS_PER_S, SECONDS_PER_DAY, ManualClock, utc_datetime_from_ns

if TYPE_CHECKING:
    from collections.abc import Callable


DAY_NS: Final = NS_PER_S * SECONDS_PER_DAY
START_NS: Final = 20_000 * DAY_NS + NS_PER_S
ACCOUNT: Final = "acc_01JABCDEFGHJKMNPQRSTVWXYZ0"
SECOND: Final = "acc_01JABCDEFGHJKMNPQRSTVWXYZ1"
UNKNOWN: Final = "acc_01JABCDEFGHJKMNPQRSTVWXYZ2"
EMPTY_DIGEST: Final = "4f53cda18c2baa0c0354bb5f9a3ecbe5ed12ab4d8e11ba873c2f11161202b945"
LAST_ROW_DIGEST: Final = "f46c4bdb61c307d529b47f7fc8a9102b136f89483fcc34804a52f6c07b80c319"


def transition(
    clock: ManualClock,
    *,
    provider: ProviderId = ProviderId.CLAUDE_CLI,
    account: str | None = ACCOUNT,
    previous: ProviderBookState | None = None,
    state: ProviderBookState = ProviderBookState.NEW,
) -> ProviderStateRecord:
    return ProviderStateRecord(
        at_utc_ns=clock.now_utc_ns(),
        provider_id=provider,
        account_id=account,
        previous=previous,
        state=state,
        until_utc_ns=None,
        disabled_reason=None,
        cause=None,
        consecutive_faults=0,
    )


def path_of(directory: Path, clock: ManualClock) -> Path:
    return directory / utc_datetime_from_ns(clock.now_utc_ns()).strftime("brain-%Y%m%d.jsonl")


def test_real_empty_journal_has_no_guessed_account_or_state_and_literal_digest(
    tmp_path: Path,
) -> None:
    clock = ManualClock(START_NS)
    with BrainJournal.open(tmp_path, clock, state_digest=provider_state_digest) as journal:
        book = ProviderBook(journal)
        assert book.snapshot() == ()
        assert book.state_record(ProviderId.CLAUDE_CLI, ACCOUNT) is None
        assert book.history(ProviderId.CLAUDE_CLI, ACCOUNT) == ()
        assert provider_state_digest(journal.replay()) == EMPTY_DIGEST
        assert list(tmp_path.iterdir()) == []
        checkpoint = journal.checkpoint()
        assert isinstance(checkpoint.record, CheckpointRecord)
        assert checkpoint.record.state_sha256 == EMPTY_DIGEST
        book.rebuild()
        assert book.snapshot() == ()


def test_actual_append_checkpoint_reopen_rebuilds_exact_native_rows_and_literal_state(
    tmp_path: Path,
) -> None:
    clock = ManualClock(START_NS)
    first = transition(clock)
    checking = transition(clock, previous=ProviderBookState.NEW, state=ProviderBookState.CHECKING)
    recorded_ok = transition(clock, previous=ProviderBookState.CHECKING, state=ProviderBookState.OK)
    with BrainJournal.open(tmp_path, clock, state_digest=provider_state_digest) as journal:
        for record in (first, checking, recorded_ok):
            journal.append(record)
        book = ProviderBook(journal)
        assert book.state_record(ProviderId.CLAUDE_CLI, ACCOUNT) == recorded_ok
        assert book.history(ProviderId.CLAUDE_CLI, ACCOUNT) == (first, checking, recorded_ok)
        assert book.snapshot() == (recorded_ok,)
        prefix = journal.replay()
        checkpoint = journal.checkpoint()
        assert isinstance(checkpoint.record, CheckpointRecord)
        assert checkpoint.record.state_sha256 == LAST_ROW_DIGEST
        assert provider_state_digest(prefix) == LAST_ROW_DIGEST
        assert not any(
            hasattr(book, name) for name in ("ready", "may_call", "active_account", "activate")
        )
    before = path_of(tmp_path, clock).read_bytes()
    with BrainJournal.open(tmp_path, clock, state_digest=provider_state_digest) as journal:
        rebuilt = ProviderBook(journal)
        assert rebuilt.snapshot() == (recorded_ok,)
        assert rebuilt.history(ProviderId.CLAUDE_CLI, ACCOUNT) == (first, checking, recorded_ok)
        assert provider_state_digest(journal.replay()) == LAST_ROW_DIGEST
    assert path_of(tmp_path, clock).read_bytes() == before


def test_provider_account_and_provider_level_none_are_distinct_native_keys(tmp_path: Path) -> None:
    clock = ManualClock(START_NS)
    provider_row = transition(clock, account=None)
    first = transition(clock, state=ProviderBookState.CHECKING)
    second = transition(clock, account=SECOND)
    other = transition(clock, provider=ProviderId.AGY_CLI, account=ACCOUNT)
    with BrainJournal.open(tmp_path, clock, state_digest=provider_state_digest) as journal:
        for record in (second, first, other, provider_row):
            journal.append(record)
        book = ProviderBook(journal)
        assert book.state_record(ProviderId.CLAUDE_CLI, None) == provider_row
        assert book.state_record(ProviderId.CLAUDE_CLI, ACCOUNT) == first
        assert book.state_record(ProviderId.CLAUDE_CLI, SECOND) == second
        assert book.state_record(ProviderId.AGY_CLI, ACCOUNT) == other
        assert book.state_record(ProviderId.CLAUDE_CLI, UNKNOWN) is None
        assert book.snapshot() == (other, provider_row, first, second)
        assert book.history(ProviderId.CLAUDE_CLI, None) == (provider_row,)
        assert book.history(ProviderId.CLAUDE_CLI, ACCOUNT) == (first,)


def test_rebuild_is_idempotent_without_writes_and_publishes_one_added_transition(
    tmp_path: Path,
) -> None:
    clock = ManualClock(START_NS)
    first = transition(clock)
    second = transition(clock, previous=ProviderBookState.NEW, state=ProviderBookState.CHECKING)
    with BrainJournal.open(tmp_path, clock, state_digest=provider_state_digest) as journal:
        journal.append(first)
        book = ProviderBook(journal)
        old = book.history(ProviderId.CLAUDE_CLI, ACCOUNT)
        before_entries, before_raw = journal.replay(), path_of(tmp_path, clock).read_bytes()
        book.rebuild()
        book.rebuild()
        assert book.history(ProviderId.CLAUDE_CLI, ACCOUNT) == old == (first,)
        assert journal.replay() == before_entries
        assert path_of(tmp_path, clock).read_bytes() == before_raw
        journal.append(second)
        after_append = journal.replay()
        raw = path_of(tmp_path, clock).read_bytes()
        book.rebuild()
        assert book.history(ProviderId.CLAUDE_CLI, ACCOUNT) == (first, second)
        assert book.snapshot() == (second,)
        assert old == (first,)
        assert len(after_append) == len(before_entries) + 1
        assert journal.replay() == after_append
        assert path_of(tmp_path, clock).read_bytes() == raw


def test_wrong_previous_refuses_whole_rebuild_without_partial_publication_or_raw_repair(
    tmp_path: Path,
) -> None:
    clock = ManualClock(START_NS)
    first = transition(clock)
    valid = transition(clock, previous=ProviderBookState.NEW, state=ProviderBookState.CHECKING)
    wrong = transition(clock, previous=ProviderBookState.NEW, state=ProviderBookState.OK)
    with BrainJournal.open(tmp_path, clock, state_digest=provider_state_digest) as journal:
        journal.append(first)
        book = ProviderBook(journal)
        accepted = book._histories
        journal.append(valid)
        journal.append(wrong)
        raw = path_of(tmp_path, clock).read_bytes()
        assert verify_chain(raw.splitlines()) == journal.replay()
        with pytest.raises(JournalBrokenError, match=r"^JOURNAL_BROKEN$"):
            book.rebuild()
        assert book._histories is accepted
        assert accepted[(ProviderId.CLAUDE_CLI, ACCOUNT)] == (first,)
        for getter in (book.snapshot, lambda: book.history(ProviderId.CLAUDE_CLI, ACCOUNT)):
            with pytest.raises(JournalBrokenError):
                getter()
        with pytest.raises(JournalBrokenError):
            book.state_record(ProviderId.CLAUDE_CLI, ACCOUNT)
        with pytest.raises(JournalBrokenError):
            book.rebuild()
        assert path_of(tmp_path, clock).read_bytes() == raw


@pytest.mark.parametrize("wrong_first", [True, False], ids=["missing_initial", "repeated_initial"])
def test_missing_or_repeated_initial_context_is_not_inferred_or_silently_skipped(
    tmp_path: Path, wrong_first: bool
) -> None:
    clock = ManualClock(START_NS)
    with BrainJournal.open(tmp_path, clock, state_digest=provider_state_digest) as journal:
        if not wrong_first:
            journal.append(transition(clock))
        journal.append(
            transition(
                clock,
                previous=ProviderBookState.CHECKING if wrong_first else None,
                state=ProviderBookState.OK,
            )
        )
        raw = path_of(tmp_path, clock).read_bytes()
        assert verify_chain(raw.splitlines()) == journal.replay()
        with pytest.raises(JournalBrokenError):
            ProviderBook(journal)
        assert path_of(tmp_path, clock).read_bytes() == raw


def test_unrelated_native_records_change_neither_provider_table_nor_state_digest(
    tmp_path: Path,
) -> None:
    clock = ManualClock(START_NS)
    with BrainJournal.open(tmp_path, clock, state_digest=provider_state_digest) as journal:
        record = transition(clock)
        journal.append(record)
        book = ProviderBook(journal)
        before = provider_state_digest(journal.replay())
        journal.append(
            SecurityEventRecord(
                at_utc_ns=START_NS,
                event=SecurityEventKind.FRAME_REFUSED,
                provider_id=None,
                peer_uid=None,
                request_id=None,
                detail_code=None,
            )
        )
        book.rebuild()
        assert book.history(ProviderId.CLAUDE_CLI, ACCOUNT) == (record,)
        assert book.snapshot() == (record,)
        assert provider_state_digest(journal.replay()) == before


class FakeJournal:
    __slots__ = ("calls",)

    def __init__(self) -> None:
        self.calls = 0

    def replay(self) -> tuple[JournalEntry, ...]:
        self.calls += 1
        return ()


@pytest.mark.parametrize(
    "kind", ["bool", "mapping", "record", "status", "identity", "fake_journal"]
)
def test_only_actual_journal_owner_can_construct_book_not_dto_or_verified_flag(kind: str) -> None:
    clock = ManualClock(START_NS)
    fake = FakeJournal()
    supplied: dict[str, object] = {
        "bool": True,
        "mapping": {"verified": True, "state": ProviderBookState.OK},
        "record": transition(clock, state=ProviderBookState.OK),
        "status": ProviderStatusReport(
            provider_id=ProviderId.CLAUDE_CLI,
            account_id=ACCOUNT,
            installed=True,
            cli_version="2.1.292",
            tree_sha256="a" * 64,
            version_ok=True,
            signed_in=True,
            auth_method=None,
            reason=None,
            observed_utc_ns=START_NS,
        ),
        "identity": IdentityObservation(
            binding=IdentityBinding(ProviderId.CLAUDE_CLI, ACCOUNT, "context-a", 1),
            auth_reported=None,
            email_state=EmailState.UNKNOWN,
            email=None,
            source=IdentitySource.UNSUPPORTED,
            observed_utc_ns=START_NS,
            reason=IdentityReason.UNSUPPORTED,
        ),
        "fake_journal": fake,
    }
    with pytest.raises(TypeError, match="actual Core BrainJournal"):
        ProviderBook(cast("BrainJournal", supplied[kind]))
    assert fake.calls == 0


@pytest.mark.parametrize("method", ["snapshot", "state_record", "history", "rebuild"])
def test_closed_actual_journal_refuses_every_view_instead_of_serving_stale_state(
    tmp_path: Path, method: str
) -> None:
    clock = ManualClock(START_NS)
    journal = BrainJournal.open(tmp_path, clock, state_digest=provider_state_digest)
    journal.append(transition(clock))
    book = ProviderBook(journal)
    journal.close()
    getters: dict[str, Callable[[], object]] = {
        "snapshot": book.snapshot,
        "state_record": lambda: book.state_record(ProviderId.CLAUDE_CLI, ACCOUNT),
        "history": lambda: book.history(ProviderId.CLAUDE_CLI, ACCOUNT),
        "rebuild": book.rebuild,
    }
    with pytest.raises(JournalBrokenError):
        getters[method]()


def test_frozen_native_history_is_not_mutable_by_the_consumer(tmp_path: Path) -> None:
    clock = ManualClock(START_NS)
    record = transition(clock)
    with BrainJournal.open(tmp_path, clock, state_digest=provider_state_digest) as journal:
        journal.append(record)
        book = ProviderBook(journal)
        returned = book.history(ProviderId.CLAUDE_CLI, ACCOUNT)
        assert type(returned) is tuple
        for field, value in {"state": ProviderBookState.OK, "account_id": SECOND}.items():
            with pytest.raises(ValidationError, match="frozen_instance"):
                setattr(returned[0], field, value)
        assert book.state_record(ProviderId.CLAUDE_CLI, ACCOUNT) == record


def test_broken_actual_journal_prevents_provider_views_even_with_an_old_valid_snapshot(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    clock = ManualClock(START_NS)
    with BrainJournal.open(tmp_path, clock, state_digest=provider_state_digest) as journal:
        first = transition(clock)
        journal.append(first)
        book = ProviderBook(journal)
        old = book._histories

        def failed_sync(_fd: int) -> None:
            raise OSError("synthetic failure")

        monkeypatch.setattr(journal_module, "_sync", failed_sync)
        with pytest.raises(JournalBrokenError):
            journal.append(
                transition(clock, previous=ProviderBookState.NEW, state=ProviderBookState.CHECKING)
            )
        assert journal.broken
        with pytest.raises(JournalBrokenError):
            book.snapshot()
        assert book._histories is old
        assert old[(ProviderId.CLAUDE_CLI, ACCOUNT)] == (first,)


@pytest.mark.parametrize("fault", ["broken_link", "unsafe_native_record", "not_native_entry"])
def test_digest_refuses_non_native_or_invalid_chain_instead_of_hashing_an_unchecked_mapping(
    fault: str,
) -> None:
    clock = ManualClock(START_NS)
    first = transition(clock)
    entry = JournalEntry.seal(GENESIS_HASH, first)
    inputs: tuple[JournalEntry, ...]
    if fault == "broken_link":
        second = transition(clock, previous=ProviderBookState.NEW, state=ProviderBookState.CHECKING)
        inputs = (entry, JournalEntry.seal(GENESIS_HASH, second))
    elif fault == "unsafe_native_record":
        invalid = first.model_copy(update={"consecutive_faults": -1})
        inputs = (JournalEntry.seal(GENESIS_HASH, invalid),)
    else:
        inputs = cast("tuple[JournalEntry, ...]", ({"verified": True},))
    with pytest.raises(JournalBrokenError, match=r"^JOURNAL_BROKEN$"):
        provider_state_digest(inputs)


def test_native_mixed_revision_metadata_preserves_provider_projection(tmp_path: Path) -> None:
    clock = ManualClock(START_NS)
    with BrainJournal.open(tmp_path, clock, state_digest=provider_state_digest) as journal:
        before = provider_state_digest(journal.replay())
        journal.append(terminal(clock.now_utc_ns()))
        journal.checkpoint()
        book = ProviderBook(journal)
        assert book.snapshot() == ()
        assert provider_state_digest(journal.replay()) == before
