"""Funding-cut witnesses using the original public Source and loopback producers."""

from __future__ import annotations

import asyncio

import pytest

from tests.unit.marketdata.support import run_async
from tests.unit.service.test_paper_funding_cut_currentness import (
    BTC,
    FUNCTIONAL_NS,
    MAX_AGE_NS,
    _actual_wire,
    _cut,
    _later_mark,
    _published,
)
from trader.sys.service import paper_funding
from trader.sys.service.paper_funding import PaperFundingUnavailableError
from trader_domain.clock import NS_PER_MS, NS_PER_S


def test_old_cut_with_fresh_original_forecast_and_same_period_remains_valid(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The elapsed age of an issued cut alone must not refuse an otherwise current pair."""

    async def scenario() -> None:
        async with _actual_wire(monkeypatch) as case:
            cut = _cut(case)
            await asyncio.sleep((MAX_AGE_NS + NS_PER_MS) / NS_PER_S)
            mark = await _later_mark(case, cut.mono_ns + MAX_AGE_NS)
            assert mark.mark_received_mono_ns is not None
            current = case.owner.capture(max_age_ns=MAX_AGE_NS)
            assert current.mono_ns - cut.mono_ns > MAX_AGE_NS
            assert current.periods == cut.periods
            assert mark.mark_received_mono_ns > cut.mono_ns + MAX_AGE_NS
            assert 0 <= current.mono_ns - mark.mark_received_mono_ns <= MAX_AGE_NS
            facts = {
                "cut_mono_ns": cut.mono_ns,
                "current_mono_ns": current.mono_ns,
                "mark_received_mono_ns": mark.mark_received_mono_ns,
                "max_age_ns": MAX_AGE_NS,
                "cut_periods": cut.periods,
                "current_periods": current.periods,
            }
            try:
                case.owner.validate(cut, max_age_ns=MAX_AGE_NS)
            except PaperFundingUnavailableError as error:
                pytest.fail(
                    f"same-period fresh pair refused: {error}; facts={facts}", pytrace=False
                )

    run_async(scenario())


def test_actual_stale_mark_is_still_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    """The age of the real received mark remains a mandatory current-data check."""

    async def scenario() -> None:
        async with _actual_wire(monkeypatch) as case:
            cut = _cut(case)
            point = paper_funding._point(case.owner._origin)
            published = _published(case)
            assert published is not None
            assert published.mark_received_mono_ns is not None
            actual_age = point.mono_ns - published.mark_received_mono_ns
            assert actual_age > 1
            max_age_ns = actual_age - 1
            with pytest.raises(
                PaperFundingUnavailableError, match=r"^PAPER_FUNDING_CURRENT_PAIR_UNAVAILABLE$"
            ):
                case.owner.validate(cut, max_age_ns=max_age_ns)

    run_async(scenario())


def test_real_stream_and_http_new_settlement_period_still_refuse(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Both current public producers issue a genuinely different settlement period."""

    async def scenario() -> None:
        async with _actual_wire(monkeypatch) as case:
            cut = _cut(case)
            case.advance_settlement()
            previous = cut.mono_ns
            deadline = case.clock.monotonic_ns() + FUNCTIONAL_NS
            while True:
                assert case.clock.monotonic_ns() < deadline, "new period STREAM unavailable"
                updated = await _later_mark(case, previous)
                assert updated.mark is not None
                assert updated.mark_received_mono_ns is not None
                if updated.mark.next_funding_ms != cut.periods[0][1]:
                    break
                previous = updated.mark_received_mono_ns
            await case.owner.refresh(
                BTC,
                deadline_ns=case.clock.monotonic_ns() + FUNCTIONAL_NS,
                max_age_ns=MAX_AGE_NS,
            )
            fresh = case.owner.capture(max_age_ns=MAX_AGE_NS)
            assert fresh.periods != cut.periods
            with pytest.raises(
                PaperFundingUnavailableError, match=r"^PAPER_FUNDING_CUT_NO_LONGER_CURRENT$"
            ):
                case.owner.validate(cut, max_age_ns=MAX_AGE_NS)

    run_async(scenario())
