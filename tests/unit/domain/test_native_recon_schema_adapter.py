"""Closed Recon DATA schema reuse, never native Source or admission authority."""

from __future__ import annotations

import sys
from contextlib import contextmanager
from typing import TYPE_CHECKING

from pydantic import TypeAdapter

from trader_domain import exec_publication as publication
from trader_domain.recon_model import ReadSet, ReconLocalState, ReconPolicy, compare
from trader_domain.risk_intent import RiskBook
from trader_domain.risk_reservations import ReservationLedger
from trader_domain.venues import VenueId

if TYPE_CHECKING:
    from collections.abc import Iterator
    from types import CodeType


def _data() -> publication.ReconPublicationData:
    local = ReconLocalState(book=RiskBook.LIVE, venue_id=VenueId.BINANCE)
    read = ReadSet(
        book=local.book,
        venue_id=local.venue_id,
        boot_id="DECLARED_SCHEMA_DATA_ONLY",
        started_mono_ns=1,
        observed_mono_ns=2,
        as_of_utc_ns=3,
        full=False,
        segments=(),
        sbox_sent_cids=frozenset(),
    )
    policy = ReconPolicy()
    ledger = ReservationLedger(local.book)
    return publication.ReconPublicationData(
        "a" * 64, local, read, policy, compare(local, read, policy), (), (), ledger, ledger, ()
    )


@contextmanager
def _constructor_calls() -> Iterator[list[int]]:
    original_code = TypeAdapter.__init__.__code__
    calls: list[int] = []

    def entered(code: CodeType, offset: int) -> None:
        assert code is original_code
        calls.append(offset)

    available = tuple(i for i in range(6) if sys.monitoring.get_tool(i) is None)
    assert available
    tool = available[0]
    sys.monitoring.use_tool_id(tool, "fixed-recon-schema-construction")
    try:
        sys.monitoring.register_callback(tool, sys.monitoring.events.PY_START, entered)
        sys.monitoring.set_local_events(tool, original_code, sys.monitoring.events.PY_START)
        yield calls
    finally:
        sys.monitoring.set_local_events(tool, original_code, 0)
        sys.monitoring.register_callback(tool, sys.monitoring.events.PY_START, None)
        sys.monitoring.free_tool_id(tool)


def test_fixed_recon_codec_does_not_rebuild_schema_for_same_declaration() -> None:
    data = _data()
    original = TypeAdapter(publication.ReconPublicationData).dump_json(data, warnings="error")
    with _constructor_calls() as calls:
        for _ in range(5):
            assert publication._recon_bytes(data) == original
    assert calls == [], f"RECON_SCHEMA_CONSTRUCTIONS={len(calls)}"
