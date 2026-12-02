"""New-only discussion display codecs preserve real legacy journal facts."""

from dataclasses import asdict
from pathlib import Path
from typing import Literal

import pytest
from pydantic import ValidationError

from tests.unit.brain.record_builders import AT_NS
from tests.unit.brain.test_readviews import _legacy_decision
from trader.agent.brain.journal import BrainJournal
from trader.agent.brain.providers_state import provider_state_digest
from trader.agent.brain.readviews import BrainReadProjection
from trader_domain import brain_adminwire as aw
from trader_domain.brain_portal_view import (
    DiscussionRead,
    PortalDiscussionDecision,
    PortalDiscussionOpening,
    PortalDiscussionRow,
    PortalDiscussionView,
)
from trader_domain.brain_records import (
    GENESIS_HASH,
    DecisionMode,
    ExchangeTimingV1,
    FinalDecisionOrigin,
    OriginalDeadlineV1,
    OutcomeView,
)
from trader_domain.canonical_json import canonical_bytes
from trader_domain.clock import (
    NS_PER_MS,
    NS_PER_S,
    ClockOffsetPolicy,
    ClockOffsetSnapshot,
    ManualClock,
    OffsetSample,
)
from trader_domain.clock_service import OwnedExchangeObservation
from trader_domain.health_wire import WireError
from trader_domain.venues import VenueId


def test_discussion_request_has_exact_new_tag_and_legacy_bytes() -> None:
    request = aw.AdminDiscussionReadV2(
        v=2,
        request_id="discussion-read1",
        verb="brain.discussion",
        projection="private-discussion/v1",
        query=DiscussionRead(),
    )
    payload = (
        b'{"projection":"private-discussion/v1","query":{"limit":64},'
        b'"request_id":"discussion-read1","v":2,"verb":"brain.discussion"}'
    )
    encoded = len(payload).to_bytes(4, "big") + payload
    assert aw.encode_request(request) == encoded
    assert aw.decode_request(encoded) == request
    legacy = aw.AdminReadV2(v=2, request_id="discussion-read1", verb="brain.discussion")
    old = b'{"request_id":"discussion-read1","v":2,"verb":"brain.discussion"}'
    assert aw.encode_request(legacy) == len(old).to_bytes(4, "big") + old
    assert type(aw.decode_request(aw.encode_request(legacy))) is aw.AdminReadV2


@pytest.mark.parametrize("limit", [True, 0, 129, 2.0, "2"])
def test_discussion_read_rejects_non_native_or_unbounded_limit(limit: object) -> None:
    with pytest.raises(ValidationError):
        DiscussionRead.model_validate({"limit": limit}, strict=True)


@pytest.mark.parametrize("extra", ["provider_id", "cursor", "as_of", "source_tip_hash"])
def test_discussion_read_never_selects_a_source_or_authority(extra: str) -> None:
    with pytest.raises(ValidationError):
        DiscussionRead.model_validate({"limit": 64, extra: "unrequested"}, strict=True)


@pytest.mark.parametrize("book", [None, "PAPER"])
def test_discussion_roundtrip_keeps_real_prefix_and_legacy_unknowns(
    tmp_path: Path, book: Literal["PAPER"] | None
) -> None:
    with BrainJournal.open(
        tmp_path, ManualClock(AT_NS), state_digest=provider_state_digest
    ) as journal:
        record = _legacy_decision(book)
        entry = journal.append(record)
        projection = BrainReadProjection(journal.replay())
        view = PortalDiscussionView.model_validate(
            asdict(projection.discussion_view(limit=1)), strict=True
        )
        reply = aw.AdminDiscussionStateV2(
            v=2,
            request_id="discussion-read1",
            verb="brain.reply",
            projection="private-discussion/v1",
            query=DiscussionRead(limit=1),
            view=view,
        )
        assert aw.decode_reply(aw.encode_reply(reply)) == reply
        assert view.source_tip_hash == entry.record_hash == journal.tip
        assert view.source_entry_count == projection.entry_count
        assert view.total == 1
        decision = view.rows[0].decision
        assert decision is not None
        assert decision.book == book
        assert decision.outcome == record.outcome
        assert view.rows[0].opening is None
        assert decision.published is None
        assert decision.episode_opened_record_hash is None
        assert decision.final_call_record_hash is None
        assert "output_json" not in decision.model_dump()


@pytest.mark.parametrize("origin_known", [False, True])
def test_timed_discussion_codec_preserves_original_opening_and_optional_paper_origin(
    origin_known: bool,
) -> None:
    """Synthetic typed timing and reference DATA exercise the private codec only."""
    record = _legacy_decision()
    offset = ClockOffsetSnapshot(
        policy=ClockOffsetPolicy(),
        samples=(OffsetSample(0, 2_000_000, 2_000_000, AT_NS, NS_PER_S, AT_NS // NS_PER_MS),),
        invalidated=False,
    )
    timing = ExchangeTimingV1.from_owned(
        OwnedExchangeObservation(
            VenueId.BINANCE, offset.project(host_utc_ns=AT_NS, monotonic_ns=NS_PER_S)
        )
    )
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
            deadline_utc_ns=AT_NS + NS_PER_S,
            deadline_exch_ms=(AT_NS + NS_PER_S) // NS_PER_MS,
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
    row = PortalDiscussionRow(
        episode_id=record.episode_id,
        cycle_id=record.cycle_id,
        symbol=record.outcome.symbol,
        pack_ref=record.outcome.pack_ref,
        opening=opening,
        decision=decision,
    )
    reply = aw.AdminDiscussionStateV2(
        v=2,
        request_id="discussion-read1",
        verb="brain.reply",
        projection="private-discussion/v1",
        query=DiscussionRead(limit=1),
        view=PortalDiscussionView(
            source_entry_count=5, source_tip_hash=decision.source_record_hash, rows=(row,), total=1
        ),
    )
    raw = aw.encode_reply(reply)
    assert aw.decode_reply(raw) == reply
    assert (b'"final_origin"' in raw) is origin_known
    if origin is not None:
        missing = decision.model_dump(mode="python", exclude={"final_origin"})
        with pytest.raises(ValidationError, match="PRIVATE_DISCUSSION_SCOPE_REFUSED"):
            PortalDiscussionRow.model_validate(
                {**row.model_dump(mode="python"), "decision": missing}, strict=True
            )


def test_only_verified_empty_source_produces_a_zero_history(tmp_path: Path) -> None:
    with BrainJournal.open(
        tmp_path, ManualClock(AT_NS), state_digest=provider_state_digest
    ) as journal:
        projection = BrainReadProjection(journal.replay())
        view = PortalDiscussionView.model_validate(
            asdict(projection.discussion_view()), strict=True
        )
        assert view.rows == ()
        assert view.total == view.source_entry_count == 0
        assert view.source_tip_hash == GENESIS_HASH
    with pytest.raises(ValidationError):
        PortalDiscussionView.model_validate({}, strict=True)


def large_reply(
    view: PortalDiscussionView, *, request_id: str, query: DiscussionRead
) -> aw.AdminDiscussionStateV2:
    row = view.rows[0]
    decision = row.decision
    assert decision is not None
    # A large, valid-shaped structured display tests encoding only, not source acceptance.
    outcome = OutcomeView.model_validate(
        {**decision.outcome.model_dump(mode="python"), "votes": decision.outcome.votes * 2_000},
        strict=True,
    )
    large_decision = PortalDiscussionDecision.model_validate(
        {**decision.model_dump(mode="python"), "outcome": outcome}, strict=True
    )
    large_row = PortalDiscussionRow.model_validate(
        {**row.model_dump(mode="python"), "decision": large_decision}, strict=True
    )
    large_view = PortalDiscussionView(
        source_entry_count=view.source_entry_count,
        source_tip_hash=view.source_tip_hash,
        rows=(large_row,),
        total=view.total,
    )
    return aw.AdminDiscussionStateV2(
        v=2,
        request_id=request_id,
        verb="brain.reply",
        projection="private-discussion/v1",
        query=query,
        view=large_view,
    )


def test_new_reply_uses_the_original_scalar_payload_cap(tmp_path: Path) -> None:
    with BrainJournal.open(
        tmp_path, ManualClock(AT_NS), state_digest=provider_state_digest
    ) as journal:
        journal.append(_legacy_decision())
        view = PortalDiscussionView.model_validate(
            asdict(BrainReadProjection(journal.replay()).discussion_view()), strict=True
        )
        reply = large_reply(view, request_id="discussion-read1", query=DiscussionRead(limit=1))
        assert len(canonical_bytes(reply.model_dump(mode="json"))) > 262_144
        with pytest.raises(aw.DiscussionFrameSizeError):
            aw.encode_reply(reply)
        assert (
            aw.decode_reply(
                aw.encode_reply(
                    aw.AdminRefusedV2(
                        v=2,
                        request_id="discussion-read1",
                        verb="brain.refused",
                        code="CAPABILITY_UNAVAILABLE",
                    )
                )
            ).request_id
            == "discussion-read1"
        )
        with pytest.raises(WireError):
            aw.decode_reply((262_145).to_bytes(4, "big") + b"x" * 262_145)


def test_positive_history_cannot_be_presented_as_verified_empty() -> None:
    with pytest.raises(ValidationError, match="PRIVATE_DISCUSSION_COUNT_REFUSED"):
        PortalDiscussionView(source_entry_count=1, source_tip_hash="a" * 64, rows=(), total=1)
    assert (
        PortalDiscussionView(source_entry_count=1, source_tip_hash="a" * 64, rows=(), total=0).total
        == 0
    )
