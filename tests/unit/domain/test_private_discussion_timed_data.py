"""Supplied timing DATA crosses the original private codec without producer authority."""

import json
from typing import Literal

import pytest
from pydantic import ValidationError

from tests.unit.brain.record_builders import AT_NS
from tests.unit.brain.test_readviews import _legacy_decision
from trader_domain import brain_adminwire as aw
from trader_domain.brain_portal_view import (
    DiscussionRead,
    PortalDiscussionDecision,
    PortalDiscussionOpening,
    PortalDiscussionRow,
    PortalDiscussionView,
)
from trader_domain.brain_records import (
    DecisionMode,
    ExchangeTimingV1,
    FinalDecisionOrigin,
    OriginalDeadlineV1,
)
from trader_domain.canonical_json import canonical_bytes
from trader_domain.clock import (
    ClockOffsetState,
    OffsetEstimate,
    OffsetObservation,
    OffsetReason,
    OffsetSample,
)
from trader_domain.clock_service import OwnedExchangeObservation
from trader_domain.venues import VenueId

CORRECTED_NS = 1_700_000_000_000_000_123
CORRECTED_MS = 1_700_000_000_000


def _timing(offset_ns: int = 0) -> ExchangeTimingV1:
    """Original arithmetic constructors accept signed, unbounded supplied clock DATA."""
    host_ns = CORRECTED_NS - offset_ns
    sample = OffsetSample(offset_ns, 2, 1, host_ns, 10, CORRECTED_MS)
    estimate = OffsetEstimate(
        ClockOffsetState.NO_TRADE if offset_ns else ClockOffsetState.OK,
        (OffsetReason.OFFSET_ALARM,) if offset_ns else (),
        offset_ns,
        1,
        2,
        0,
        1,
        1,
    )
    return ExchangeTimingV1.from_owned(
        OwnedExchangeObservation(VenueId.BINANCE, OffsetObservation(host_ns, 10, sample, estimate))
    )


def _timed_row(*, origin_known: bool = False, offset_ns: int = 0) -> PortalDiscussionRow:
    record = _legacy_decision()
    timing = _timing(offset_ns)
    origin = (
        FinalDecisionOrigin(
            settings_generation=7, settings_record_hash="a" * 64, settings_sha256="b" * 64
        )
        if origin_known
        else None
    )
    opening = PortalDiscussionOpening(
        source_record_hash="c" * 64,
        at_utc_ns=AT_NS,
        opened=timing,
        deadline=OriginalDeadlineV1(
            deadline_utc_ns=1_700_000_001_000_000_123,
            deadline_exch_ms=1_700_000_001_000,
            origin=timing,
        ),
        started_record_hash="d" * 64,
        candidate_record_hash="e" * 64,
        final_origin=origin,
    )
    decision = PortalDiscussionDecision(
        source_record_hash="f" * 64,
        at_utc_ns=AT_NS,
        version=3,
        decision_id=record.decision_id,
        mode=DecisionMode.EARLY,
        book=None,
        outcome=record.outcome,
        published=timing,
        episode_opened_record_hash=opening.source_record_hash,
        final_call_record_hash="1" * 64,
        final_origin=origin,
    )
    return PortalDiscussionRow(
        episode_id=record.episode_id,
        cycle_id=record.cycle_id,
        symbol=record.outcome.symbol,
        pack_ref=record.outcome.pack_ref,
        opening=opening,
        decision=decision,
    )


def _reply(row: PortalDiscussionRow) -> aw.AdminDiscussionStateV2:
    return aw.AdminDiscussionStateV2(
        v=2,
        request_id="timed-data-read1",
        verb="brain.reply",
        projection="private-discussion/v1",
        query=DiscussionRead(limit=1),
        view=PortalDiscussionView(
            source_entry_count=5, source_tip_hash="f" * 64, rows=(row,), total=1
        ),
    )


@pytest.mark.parametrize("offset_ns", [2**80, -(2**80)])
def test_signed_unbounded_clock_data_survives_native_reply_exactly(offset_ns: int) -> None:
    row = _timed_row(offset_ns=offset_ns)
    reply = _reply(row)
    frame = aw.encode_reply(reply)
    decoded = aw.decode_reply(frame)
    assert isinstance(decoded, aw.AdminDiscussionStateV2)
    assert decoded == reply
    assert decoded.query == DiscussionRead(limit=1)
    assert decoded.request_id == "timed-data-read1"
    decision = decoded.view.rows[0].decision
    assert decision is not None
    assert decision.version == 3
    timing = decision.published
    assert timing is not None
    assert timing.observation is not None
    assert timing.exchange_ms == 1_700_000_000_000
    assert timing.unavailable_reason is None
    assert timing.observation.host_utc_ns == 1_700_000_000_000_000_123 - offset_ns
    assert timing.observation.estimate.offset_ns == offset_ns
    assert timing.observation.estimate.state is ClockOffsetState.NO_TRADE
    assert timing.observation.estimate.reasons == (OffsetReason.OFFSET_ALARM,)
    sample = timing.observation.selected_sample
    assert sample is not None
    assert sample.offset_ns == offset_ns
    assert sample.to_sample().server_time_ms == 1_700_000_000_000
    body = json.loads(frame[4:])
    encoded_timing = body["view"]["rows"][0]["decision"]["published"]
    assert encoded_timing["observation"]["selected_sample"]["offset_ns"] == offset_ns
    assert encoded_timing["exchange_ms"] == 1_700_000_000_000
    assert int.from_bytes(frame[:4], "big") == len(frame) - 4


@pytest.mark.parametrize("origin_known", [False, True])
def test_timed_opening_keeps_supplied_pair_and_optional_origin(origin_known: bool) -> None:
    reply = _reply(_timed_row(origin_known=origin_known))
    frame = aw.encode_reply(reply)
    decoded = aw.decode_reply(frame)
    assert isinstance(decoded, aw.AdminDiscussionStateV2)
    assert decoded == reply
    opening = decoded.view.rows[0].opening
    decision = decoded.view.rows[0].decision
    assert opening is not None
    assert decision is not None
    assert opening.deadline.deadline_utc_ns == 1_700_000_001_000_000_123
    assert opening.deadline.deadline_exch_ms == 1_700_000_001_000
    assert opening.deadline.origin == opening.opened == decision.published
    assert decision.episode_opened_record_hash == opening.source_record_hash == "c" * 64
    assert opening.started_record_hash == "d" * 64
    assert opening.candidate_record_hash == "e" * 64
    assert decision.final_call_record_hash == "1" * 64
    assert (b'"final_origin"' in frame) is origin_known
    if origin_known:
        assert decision.final_origin == opening.final_origin
        assert opening.final_origin is not None
        assert opening.final_origin.settings_generation == 7
        assert opening.final_origin.settings_record_hash == "a" * 64
        assert opening.final_origin.settings_sha256 == "b" * 64
    else:
        assert decision.final_origin is opening.final_origin is None


@pytest.mark.parametrize("source_present", [False, True])
def test_missing_timing_stays_unknown_and_cannot_supply_original_deadline(
    source_present: bool,
) -> None:
    if source_present:
        observed = OwnedExchangeObservation(
            VenueId.BINANCE,
            OffsetObservation(
                CORRECTED_NS,
                10,
                None,
                OffsetEstimate(
                    ClockOffsetState.NO_TRADE,
                    (OffsetReason.NO_SAMPLE, OffsetReason.INVALIDATED),
                    None,
                    None,
                    None,
                    None,
                    0,
                    0,
                ),
            ),
        )
        timing = ExchangeTimingV1.from_owned(observed)
    else:
        timing = ExchangeTimingV1.unavailable("SOURCE_UNAVAILABLE")
    row_data = _timed_row().model_dump(mode="python")
    row_data["decision"]["published"] = timing
    row = PortalDiscussionRow.model_validate(row_data, strict=True)
    frame = aw.encode_reply(_reply(row))
    decoded = aw.decode_reply(frame)
    assert isinstance(decoded, aw.AdminDiscussionStateV2)
    decision = decoded.view.rows[0].decision
    assert decision is not None
    assert decision.published == timing
    assert timing.exchange_ms is None
    if source_present:
        assert timing.unavailable_reason == "OFFSET_UNAVAILABLE"
        assert timing.observation is not None
        assert timing.observation.selected_sample is None
        assert timing.observation.estimate.reasons == (
            OffsetReason.NO_SAMPLE,
            OffsetReason.INVALIDATED,
        )
        assert timing.observation.estimate.offset_ns is None
        assert timing.observation.estimate.sample_age_ns is None
    else:
        assert timing.unavailable_reason == "SOURCE_UNAVAILABLE"
        assert timing.observation is None
    assert json.loads(frame[4:])["view"]["rows"][0]["decision"]["published"]["exchange_ms"] is None
    with pytest.raises(ValidationError, match="actual known origin"):
        OriginalDeadlineV1(
            deadline_utc_ns=1_700_000_001_000_000_123,
            deadline_exch_ms=1_700_000_001_000,
            origin=timing,
        )


@pytest.mark.parametrize(
    "changed",
    ["opening_hash", "opening_absent", "decision_ref", "origin", "origin_absent", "symbol", "pack"],
)
def test_timed_row_refuses_changed_original_join(changed: str) -> None:
    fields = _timed_row(origin_known=True).model_dump(mode="python")
    if changed == "opening_hash":
        fields["opening"]["source_record_hash"] = "2" * 64
    elif changed == "opening_absent":
        fields["opening"] = None
    elif changed == "decision_ref":
        fields["decision"]["episode_opened_record_hash"] = "2" * 64
    elif changed == "origin":
        fields["decision"]["final_origin"]["settings_record_hash"] = "2" * 64
    elif changed == "origin_absent":
        fields["decision"].pop("final_origin")
    elif changed == "symbol":
        fields["symbol"] = "ETHUSDT"
    else:
        fields["pack_ref"] = "pk_00000000000000aa"
    with pytest.raises(ValidationError, match="PRIVATE_DISCUSSION_SCOPE_REFUSED"):
        PortalDiscussionRow.model_validate(fields, strict=True)


@pytest.mark.parametrize("version", [True, "3"])
def test_timed_revision_is_native_and_missing_final_reference_is_not_invented(
    version: object,
) -> None:
    row = _timed_row()
    assert row.decision is not None
    assert row.decision.outcome.final is not None
    fields = row.decision.model_dump(mode="python")
    with pytest.raises(ValidationError, match="PRIVATE_NATIVE_REVISION_REQUIRED"):
        PortalDiscussionDecision.model_validate({**fields, "version": version}, strict=True)
    with pytest.raises(ValidationError, match="PRIVATE_DISCUSSION_VERSION_REFUSED"):
        PortalDiscussionDecision.model_validate(
            {**fields, "final_call_record_hash": None}, strict=True
        )
    with pytest.raises(ValidationError):
        PortalDiscussionDecision.model_validate({**fields, "recovery_grant": True}, strict=True)


def test_original_request_goldens_are_unchanged_by_timed_reply_data() -> None:
    payload = (
        b'{"projection":"private-discussion/v1","query":{"limit":1},'
        b'"request_id":"timed-data-read1","v":2,"verb":"brain.discussion"}'
    )
    request = aw.AdminDiscussionReadV2(
        v=2,
        request_id="timed-data-read1",
        verb="brain.discussion",
        projection="private-discussion/v1",
        query=DiscussionRead(limit=1),
    )
    assert aw.encode_request(request) == len(payload).to_bytes(4, "big") + payload
    assert aw.decode_request(aw.encode_request(request)) == request
    legacy_payload = b'{"request_id":"timed-data-read1","v":2,"verb":"brain.discussion"}'
    legacy = aw.AdminReadV2(v=2, request_id="timed-data-read1", verb="brain.discussion")
    assert aw.encode_request(legacy) == len(legacy_payload).to_bytes(4, "big") + legacy_payload
    assert type(aw.decode_request(aw.encode_request(legacy))) is aw.AdminReadV2


@pytest.mark.parametrize("book", [None, "PAPER", "SIMULATION"])
def test_legacy_discussion_reply_keeps_exact_untimed_shape(
    book: Literal["PAPER", "SIMULATION"] | None,
) -> None:
    record = _legacy_decision(book)
    decision = PortalDiscussionDecision(
        source_record_hash="f" * 64,
        at_utc_ns=AT_NS,
        version=1 if book is None else 2,
        decision_id=record.decision_id,
        mode=DecisionMode.EARLY if book is None else None,
        book=book,
        outcome=record.outcome,
        published=None,
        episode_opened_record_hash=None,
        final_call_record_hash=None,
    )
    row = PortalDiscussionRow(
        episode_id=record.episode_id,
        cycle_id=record.cycle_id,
        symbol=record.outcome.symbol,
        pack_ref=record.outcome.pack_ref,
        opening=None,
        decision=decision,
    )
    reply = _reply(row)
    expected = {
        "v": 2,
        "request_id": "timed-data-read1",
        "verb": "brain.reply",
        "projection": "private-discussion/v1",
        "query": {"limit": 1},
        "view": {
            "source_entry_count": 5,
            "source_tip_hash": "f" * 64,
            "total": 1,
            "rows": [
                {
                    "episode_id": record.episode_id,
                    "cycle_id": record.cycle_id,
                    "symbol": record.outcome.symbol,
                    "pack_ref": record.outcome.pack_ref,
                    "opening": None,
                    "decision": {
                        "source_record_hash": "f" * 64,
                        "at_utc_ns": AT_NS,
                        "version": 1 if book is None else 2,
                        "decision_id": record.decision_id,
                        "mode": "EARLY" if book is None else None,
                        "book": book,
                        "outcome": record.outcome.model_dump(mode="json"),
                        "published": None,
                        "episode_opened_record_hash": None,
                        "final_call_record_hash": None,
                    },
                }
            ],
        },
    }
    payload = canonical_bytes(expected)
    assert aw.encode_reply(reply) == len(payload).to_bytes(4, "big") + payload
    assert aw.decode_reply(aw.encode_reply(reply)) == reply
    assert b'"final_origin"' not in payload
