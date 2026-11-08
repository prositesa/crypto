"""Original absence row primitive and owned corrected clock; no pass authority.

The native Store and owned clock probe are real. Fixture server time, proof and
position DATA do not create an actual Source pass, an absent exchange position,
financial release, restoration permission or a LIVE request.
"""

from __future__ import annotations

import asyncio
from dataclasses import replace
from typing import TYPE_CHECKING

import pytest
from pydantic import ValidationError

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.execution.test_ownership_supplier import _absence_codec_data, ownership_rig
from trader.risk.inputs import RepositoryClock
from trader.store.audit_db import AuditContext, AuditLog
from trader.store.repos.base import Repository, RepositoryConflictError
from trader.store.repos.models import MAX_SQL_INT, PositionRow
from trader_domain.risk_intent import RiskBook

if TYPE_CHECKING:
    from pathlib import Path

    from tests.unit.execution.test_ownership_supplier import OwnershipRig
    from trader.store.connection import WriterConnection


def _publish_original_absence(rig: OwnershipRig, captured: int) -> PositionRow:
    """Exercise the actual original fully qualified Store consumer, not a mapper."""
    owner = rig.runtime.intents.owner
    repository = Repository(owner, AuditContext("SYSTEM", "test.absence-cut-data", RiskBook.LIVE))
    data = _absence_codec_data()
    before = PositionRow.model_validate(
        {**vars(data.before), "book": RiskBook.LIVE, "ts_utc_ns": rig.clock.now_utc_ns()},
        strict=True,
    )
    repository.insert(before, event_kind=None)
    projection = PositionRow.model_validate(
        {**vars(data.projection), "book": RiskBook.LIVE, "ts_utc_ns": captured}, strict=True
    )

    def write(writer: WriterConnection) -> None:
        with writer.transaction():
            rows = writer.query("SELECT audit_seq FROM position")
            assert len(rows) == 1
            assert type(rows[0][0]) is int
            proof = replace(
                data,
                before=before,
                before_audit_sequence=rows[0][0],
                projection=projection,
                as_of_utc_ns=captured,
            )
            # This exact original function contains the raw-host comparison.
            reference = rig.intents.position_absence_pending(writer, proof)
            AuditLog(writer, rig.clock).append_pending(
                "reconciliation.native.full_pass",
                {
                    "format": "trader.native-reconciliation-publication.v1",
                    "native_pass_sha256": proof.native_pass_sha256,
                    "financial_before_sha256": proof.financial_before_sha256,
                    "financial_after_sha256": proof.financial_after_sha256,
                    "position_absence_effects": [reference],
                },
                repository.context,
            )

    financial = rig.financial.repository.financial_snapshot()
    owner.call(write, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    observed = rig.intents.ownership_snapshot(RiskBook.LIVE, financial)
    assert observed.positions == (projection,)
    assert observed.position_history[-1].absence is not None
    assert observed.position_history[-1].absence.as_of_utc_ns == captured
    assert observed.position_history[-1].row.ts_utc_ns == captured
    assert rig.financial.repository.financial_snapshot() == financial
    return projection


@pytest.mark.parametrize(
    "host_advance_ns", [0, 2_000_000], ids=["positive-offset", "negative-offset"]
)
def test_original_absence_consumer_preserves_actual_owned_corrected_cut(
    tmp_path: Path, host_advance_ns: int
) -> None:
    """Before/after causal control for this consumer; UNRUN is not measured proof."""
    with ownership_rig(tmp_path, observe=False, probe=False) as rig:
        rig.clock.advance_ns(host_advance_ns)
        source = rig.financial.repository.clock_source()
        assert RepositoryClock(rig.financial.repository).now_utc_ns() is None
        asyncio.run(source.probe_once())
        corrected = RepositoryClock(rig.financial.repository).now_utc_ns()
        assert type(corrected) is int
        raw = rig.clock.now_utc_ns()
        if host_advance_ns == 0:
            assert corrected > raw
        else:
            assert corrected < raw
        row = _publish_original_absence(rig, corrected)
        assert row.ts_utc_ns == corrected
        assert row.ts_utc_ns != raw


@pytest.mark.parametrize(
    "malformed", [True, -1, MAX_SQL_INT + 1], ids=["bool", "negative", "overflow"]
)
def test_original_absence_consumer_refuses_bypassed_count_before_any_effect(
    tmp_path: Path, malformed: int
) -> None:
    """An object bypass cannot donate SQL Count, even with matching proof DATA."""
    with ownership_rig(tmp_path, observe=False) as rig:
        owner = rig.runtime.intents.owner
        repo = Repository(owner, AuditContext("SYSTEM", "test.absence-count-data", RiskBook.LIVE))
        data = _absence_codec_data()
        before = PositionRow.model_validate(
            {**vars(data.before), "book": RiskBook.LIVE}, strict=True
        )
        repo.insert(before, event_kind=None)
        # Keep the original proof's exact-int cut for the bool equality edge;
        # malformed projection fields deliberately bypass the normal row codec.
        projection = PositionRow.model_validate(
            {**vars(data.projection), "book": RiskBook.LIVE}, strict=True
        )
        object.__setattr__(projection, "ts_utc_ns", malformed)
        captured = 1 if type(malformed) is bool else malformed

        def refuse(writer: WriterConnection) -> None:
            with writer.transaction():
                [(sequence,)] = writer.query("SELECT audit_seq FROM position")
                assert type(sequence) is int
                proof = replace(
                    data,
                    before=before,
                    before_audit_sequence=sequence,
                    projection=projection,
                    as_of_utc_ns=captured,
                )
                head = AuditLog(writer, rig.clock).head()
                changes = writer.query("SELECT total_changes()")
                if malformed < 0:
                    with pytest.raises(
                        RepositoryConflictError,
                        match=r"^OWNERSHIP_POSITION_ABSENCE_DATA_CHANGED$",
                    ):
                        rig.intents.position_absence_pending(writer, proof)
                else:
                    # Original proof hashing revalidates the strict row before
                    # the primitive can reach its SQL effect or captured-cut guard.
                    with pytest.raises(ValidationError) as refused:
                        rig.intents.position_absence_pending(writer, proof)
                    assert refused.value.title == "PositionRow"
                    errors = refused.value.errors(include_url=False)
                    code = "int_type" if type(malformed) is bool else "less_than_equal"
                    assert [(error["loc"], error["type"]) for error in errors] == [
                        (("ts_utc_ns",), code)
                    ]
                    assert type(errors[0]["input"]) is type(malformed)
                    assert errors[0]["input"] == malformed
                    if type(malformed) is not bool:
                        assert errors[0]["ctx"] == {"le": MAX_SQL_INT}
                assert writer.query("SELECT total_changes()") == changes
                assert AuditLog(writer, rig.clock).head() == head

        owner.call(refuse, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
        assert (
            repo.get(
                PositionRow,
                before.book.value,
                before.venue_id.value,
                before.venue.value,
                before.symbol,
            )
            == before
        )


def test_original_absence_consumer_accepts_inclusive_sql_count_max_as_data(tmp_path: Path) -> None:
    """Storage bound only; the caller's max integer is not a genuine pass cut."""
    with ownership_rig(tmp_path, observe=False) as rig:
        assert _publish_original_absence(rig, MAX_SQL_INT).ts_utc_ns == MAX_SQL_INT
