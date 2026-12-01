"""Explicit revision2 journal pairs; legacy bytes and release rollback stay separate."""

from pathlib import Path

import pytest
from pydantic import ValidationError

from tests.unit.brain.record_builders import AT_NS, sample_records
from trader.agent.brain.journal import BrainJournal
from trader.agent.brain.providers_state import provider_state_digest
from trader_domain.brain_catalog import ProviderId, TermsStatus, VendorPlan
from trader_domain.brain_records import (
    GENESIS_HASH,
    RECORD_PAIRS,
    RECORD_READER_REVISION,
    AccountOperationRecordV1,
    AdminVerb,
    BrainAdminRecord,
    BrainAdminRecordV2,
    BrainRecord,
    ChainError,
    CheckpointRecord,
    CheckpointRecordV2,
    CycleFinishedRecord,
    CycleFinishState,
    CycleStartedRecord,
    CycleStartedRecordV2,
    JournalEntry,
    KindCount,
    RecordKind,
    read_entry,
    verify_chain,
)
from trader_domain.canonical_json import canonical_bytes, canonical_sha256
from trader_domain.clock import NS_PER_S, SECONDS_PER_DAY, ManualClock

ADDED = "acc_01JABCDEFGHJKMNPQRSTVWXYZ0"


def account_add(**changes: object) -> dict[str, object]:
    """A brain.account.add body of version2: the version1 fields plus the vendor plan."""
    fields: dict[str, object] = {
        "kind": RecordKind.BRAIN_ADMIN,
        "v": 2,
        "at_utc_ns": AT_NS,
        "verb": AdminVerb.ACCOUNT_ADD,
        "actor": "HUMAN",
        "device_id": "synthetic-portal-device",
        "provider_id": ProviderId.CLAUDE_CLI,
        "account_id": ADDED,
        "before_sha256": "a" * 64,
        "after_sha256": "b" * 64,
        "terms_status": TermsStatus.NOT_ALLOWED,
        "switch_reason": None,
        "code_chars": None,
        "plan": VendorPlan.CLAUDE_PRO,
    }
    fields.update(changes)
    return fields


def test_v2_brain_admin_records_the_plan_of_an_added_account_and_v1_stays_readable() -> None:
    record = BrainAdminRecordV2.model_validate(account_add(), strict=True)
    entry = JournalEntry.seal(GENESIS_HASH, record)
    assert read_entry(entry.line()) == entry
    assert type(read_entry(entry.line()).record) is BrainAdminRecordV2
    assert RECORD_PAIRS[RecordKind.BRAIN_ADMIN, 2] is BrainAdminRecordV2
    assert RECORD_PAIRS[RecordKind.BRAIN_ADMIN, 1] is BrainAdminRecord
<<<<<<< HEAD
    assert RECORD_READER_REVISION == 8
=======
    assert RECORD_READER_REVISION == 7
>>>>>>> 52bf72685b20c5be6a90872b6d5e046986bd32c3
    legacy = BrainAdminRecord.model_validate(
        {k: v for k, v in account_add(v=1).items() if k != "plan"}, strict=True
    )
    old = JournalEntry.seal(GENESIS_HASH, legacy)
    assert type(read_entry(old.line()).record) is BrainAdminRecord
    assert BrainRecord not in type(record).__mro__


@pytest.mark.parametrize(
    "changes",
    [
        {"verb": AdminVerb.ACCOUNT_REMOVE},
        {"verb": AdminVerb.PROVIDER_ENABLE, "account_id": None},
        {"plan": VendorPlan.GEMINI_FREE},
        {"plan": None},
        {"provider_id": None},
        {"account_id": None},
        {"actor": "SYSTEM"},
        {"code_chars": 12},
        {"v": 1},
        {"v": True},
    ],
)
def test_v2_brain_admin_refuses_a_plan_outside_an_add_or_its_provider(
    changes: dict[str, object],
) -> None:
    with pytest.raises(ValidationError):
        BrainAdminRecordV2.model_validate(account_add(**changes), strict=True)


def terminal(at: int = 100) -> CycleFinishedRecord:
    return CycleFinishedRecord(
        at_utc_ns=at,
        cycle_id="cyc_" + "0" * 26,
        started_record_hash="a" * 64,
        pack_sha256="b" * 64,
        state=CycleFinishState.INCOMPLETE,
        requests=(),
        prediction_ids=(),
    )


def test_v2_terminal_has_an_independent_literal_golden_and_exact_pair() -> None:
    record = terminal()
    entry = JournalEntry.seal(GENESIS_HASH, record)
    assert entry.record_hash == "3527fd4fd0f173f95087a59b5d911b04ce81952b23d1fdbe4eb9afe020037b6e"
    assert read_entry(entry.line()) == entry
<<<<<<< HEAD
    assert len(RECORD_PAIRS) == 27
=======
    assert len(RECORD_PAIRS) == 25
>>>>>>> 52bf72685b20c5be6a90872b6d5e046986bd32c3
    assert RECORD_PAIRS[RecordKind.ACCOUNT_OPERATION, 1] is AccountOperationRecordV1
    assert RECORD_PAIRS[RecordKind.CYCLE_FINISHED, 2] is CycleFinishedRecord
    assert (RecordKind.CYCLE_FINISHED, 1) not in RECORD_PAIRS
    assert BrainRecord not in type(record).__mro__


@pytest.mark.parametrize(
    "attack", ["old_v2", "new_v1", "bool_version", "string_version", "unknown_kind"]
)
def test_exact_version_pairs_refuse_forged_envelopes(attack: str) -> None:
    source = sample_records()[RecordKind.CYCLE_ABORTED] if attack == "old_v2" else terminal()
    record = source.body()
    if attack == "old_v2":
        record["v"] = 2
    elif attack == "new_v1":
        record["v"] = 1
    elif attack == "bool_version":
        record["v"] = True
    elif attack == "string_version":
        record["v"] = "2"
    else:
        record["kind"] = "UNPUBLISHED"
    line = canonical_bytes({"prev_hash": GENESIS_HASH, "record_hash": "0" * 64, "record": record})
    with pytest.raises(ChainError):
        read_entry(line)


def test_v1_count_template_does_not_admit_the_new_kind() -> None:
    with pytest.raises(ValidationError):
        KindCount.model_validate({"kind": RecordKind.CYCLE_FINISHED, "count": 1}, strict=True)


def test_mixed_history_checkpoint_rotation_and_actual_reopen(tmp_path: Path) -> None:
    clock = ManualClock(AT_NS)
    with BrainJournal.open(tmp_path, clock, state_digest=provider_state_digest) as owner:
        before = owner.checkpoint()
        assert type(before.record) is CheckpointRecord
        owner.append(terminal(clock.now_utc_ns()))
        after = owner.checkpoint()
        assert type(after.record) is CheckpointRecordV2
        assert {r.kind: r.count for r in after.record.kind_counts}[RecordKind.CYCLE_FINISHED] == 1
        assert sum(r.count for r in after.record.kind_counts) == after.record.records
        clock.advance_ns(SECONDS_PER_DAY * NS_PER_S)
        owner.append(terminal(clock.now_utc_ns()))
        owner.checkpoint()
        expected = owner.replay()
        assert verify_chain(tuple(e.line() for e in expected)) == expected
    with BrainJournal.open(tmp_path, clock, state_digest=provider_state_digest) as reopened:
        assert reopened.replay() == expected
        assert provider_state_digest(expected) == provider_state_digest(())


@pytest.mark.parametrize("field", ["kind", "v"])
def test_native_journal_guard_refuses_string_kind_and_boolean_version(
    tmp_path: Path, field: str
) -> None:
    record = sample_records()[RecordKind.CYCLE_ABORTED]
    object.__setattr__(record, field, record.kind.value if field == "kind" else True)
    with BrainJournal.open(
        tmp_path, ManualClock(AT_NS), state_digest=provider_state_digest
    ) as owner:
        before = owner.replay()
        with pytest.raises(ValueError, match="native"):
            owner.append(record)
        assert owner.replay() == before


def test_v1_count_preserves_native_python_enum_and_json_acceptance() -> None:
    native = KindCount.model_validate({"kind": RecordKind.AI_CALL, "count": 1}, strict=True)
    assert native.kind is RecordKind.AI_CALL
    encoded = b'{"count":1,"kind":"AI_CALL"}'
    assert KindCount.model_validate_json(encoded, strict=True) == native
    assert canonical_bytes(native.model_dump(mode="python")) == encoded
    with pytest.raises(ValidationError):
        KindCount.model_validate({"kind": "AI_CALL", "count": 1}, strict=True)


def started_policy() -> CycleStartedRecordV2:
    original = sample_records()[RecordKind.CYCLE_STARTED]
    fields = {
        name: getattr(original, name) for name in CycleStartedRecord.model_fields if name != "v"
    }
    return CycleStartedRecordV2.model_validate(
        {**fields, "horizons_s": (3600, 14400), "pool_min_ok": 1}, strict=True
    )


def test_start_policy_v2_is_exact_native_pair_and_legacy_start_bytes_are_held() -> None:
    original = sample_records()[RecordKind.CYCLE_STARTED]
    before = original.body()
    row = started_policy()
    assert RECORD_PAIRS[RecordKind.CYCLE_STARTED, 1] is CycleStartedRecord
    assert RECORD_PAIRS[RecordKind.CYCLE_STARTED, 2] is CycleStartedRecordV2
    assert original.body() == before
    entry = JournalEntry.seal(GENESIS_HASH, row)
    assert read_entry(entry.line()) == entry
    assert row.horizons_s == (3600, 14400)
    assert row.pool_min_ok == 1


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("v", True),
        ("v", "2"),
        ("v", 1),
        ("horizons_s", ()),
        ("horizons_s", (900,)),
        ("horizons_s", (3600, 3600)),
        ("horizons_s", (14400, 3600)),
        ("horizons_s", (True,)),
        ("pool_min_ok", 0),
        ("pool_min_ok", 10),
        ("pool_min_ok", True),
    ],
)
def test_start_policy_native_versions_horizons_and_minimum_never_coerce(
    field: str, value: object
) -> None:
    row = started_policy()
    fields = {name: getattr(row, name) for name in CycleStartedRecordV2.model_fields}
    with pytest.raises(ValidationError):
        CycleStartedRecordV2.model_validate({**fields, field: value}, strict=True)


def test_start_v2_has_independent_literal_body_golden() -> None:
    # Existing B1 golden cycle id of boundary1792000800000, unchanged.
    row = CycleStartedRecordV2(
        at_utc_ns=1792000820000000000,
        cycle_id="cyc_FKMEK42F3KGJT9RWC5GW9T5YKC",
        boundary_exch_ms=1792000800000,
        pack_sha256="b" * 64,
        pack_ref="pk_" + "b" * 16,
        symbols=("BTCUSDT",),
        providers=(ProviderId.CLAUDE_CLI,),
        horizons_s=(3600,),
        pool_min_ok=2,
    )
    assert (
        canonical_sha256(row.body())
        == "aded6c7c182586796439a5b71c7174224818f3b7a34d698390d565bd16e7c99e"
    )
    assert read_entry(JournalEntry.seal(GENESIS_HASH, row).line()).record == row
