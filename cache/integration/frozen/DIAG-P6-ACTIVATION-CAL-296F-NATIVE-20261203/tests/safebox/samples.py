"""One sample value of every wire record, built with trader_safebox.wire (task SI0).

The samples exercise every field type of the schema: Decimals (small, large, negative, zero), a
mapping keyed by an enum and one keyed by text, empty and non-empty tuples, every optional field
both present and absent (across the samples), both arms of the ``Venue | LadderScope`` union and
both arms of ``Decimal | MarginMode``. Text is ASCII except one field that holds Arabic and a CJK
symbol, so the ``\\uXXXX`` escapes are covered.
"""

from decimal import Decimal
from types import MappingProxyType

from trader_safebox import wire
from trader_safebox.codes import GuardCode, RefusalKind

SHA_A = "a" * 64
SHA_B = "b" * 64


def ceiling_view() -> wire.CeilingView:
    values: dict[wire.CeilingKey, Decimal | wire.MarginMode] = {
        wire.CeilingKey.RISK_PER_TRADE: Decimal("0.1"),
        wire.CeilingKey.DAILY_LOSS: Decimal("0.2"),
        wire.CeilingKey.DRAWDOWN_FLATTEN: Decimal("0.25"),
        wire.CeilingKey.DRAWDOWN_REST_S: Decimal(86400),
        wire.CeilingKey.TOTAL_LOSS: Decimal("0.4"),
        wire.CeilingKey.LEVERAGE: Decimal(50),
        wire.CeilingKey.LIQ_BUFFER_MULT: Decimal(3),
        wire.CeilingKey.FAST_DAILY_LOSS: Decimal("0.1"),
        wire.CeilingKey.OPEN_POSITIONS: Decimal(10),
        wire.CeilingKey.MARGIN_MODE: wire.MarginMode.ISOLATED,
    }
    return wire.CeilingView(
        values=values,
        liquidity=wire.LiquidityLimits(
            min_quote_volume_24h=Decimal(5_000_000),
            max_notional_share_of_volume_24h=Decimal("0.001"),
            new_listing_cooldown_hours=72,
            max_spread_bps={
                wire.Family.CRYPTO_PERPETUAL: Decimal(10),
                wire.Family.COIN_M_PERPETUAL: Decimal("12.5"),
            },
        ),
        max_slippage_bps={wire.Family.CRYPTO_PERPETUAL: Decimal(20)},
        allowed_families=(wire.Family.CRYPTO_PERPETUAL, wire.Family.COIN_M_PERPETUAL),
        gap_budget_on=True,
        f_v={
            wire.Venue.BINANCE: Decimal("0.0006"),
            wire.Venue.BYBIT: Decimal("0.0006"),
            wire.Venue.OKX: Decimal("0.0006"),
        },
        slippage_allowance=Decimal("0.002"),
        m_min=Decimal("0.005"),
        band_tol_bps=Decimal(5),
        version=3,
        sha256=SHA_A,
        as_of_ns=1_760_000_000_000_000_000,
    )


def venue_guard_facts(*, quiet: bool) -> wire.VenueGuardFacts:
    position = wire.PositionFact(
        symbol="币安人生USDT",
        s_star=Decimal("61234.5"),
        whole_cover=True,
        x_pos_usd=Decimal("-12.75"),
        f_next_usd=Decimal("0.31"),
    )
    return wire.VenueGuardFacts(
        entry_blocked=not quiet,
        block_reasons=() if quiet else (GuardCode.PERMISSION, GuardCode.VIEW_STALE),
        unrestored=False,
        stale=not quiet,
        equity_guard_usd=Decimal("10000.5"),
        day_start_equity_usd=Decimal(10_100),
        hwm_nav=Decimal("1.0213"),
        nav_units=Decimal("9876.54321"),
        open_at_risk_usd=Decimal(0),
        pending_entries=0 if quiet else 2,
        headroom_daily_usd=Decimal("1919.9"),
        headroom_drawdown_usd=Decimal(2400),
        daily_latch=False,
        drawdown_rest_until_ns=None if quiet else 1_760_000_086_400_000_000,
        fast_latch=False,
        headroom_fast_usd=Decimal(1010),
        withdrawal_permission=(wire.PermissionState.OFF if quiet else wire.PermissionState.UNKNOWN),
        permission_read_at_ns=None if quiet else 1_759_999_999_000_000_000,
        venue_switch=wire.VenueSwitch(
            state=wire.VenueSwitchState.STARTED if quiet else wire.VenueSwitchState.STOPPED,
            reason=None if quiet else "توقف يدوي",
        ),
        steps=wire.VenueSteps(
            risk_per_trade=Decimal("0.005"),
            daily_loss=Decimal("0.1"),
            drawdown=Decimal("0.15"),
            last_up_ns=None,
        ),
        steps_pending=wire.StepsPending(
            daily=None if quiet else Decimal("0.12"),
            drawdown=None,
        ),
        b3_steps=wire.B3Steps(daily_loss=Decimal("0.1"), drawdown=Decimal("0.15")),
        positions=() if quiet else (position,),
        funding_reserve_usd=Decimal("0.31"),
        leverage_in_force=MappingProxyType({} if quiet else {"币安人生USDT": 7, "BTCUSDT": 20}),
        canary=wire.CanaryFacts(
            active=not quiet,
            evidence_venue=None if quiet else wire.Venue.BYBIT,
            risk_cap_fraction=None if quiet else Decimal("0.00125"),
            max_positions_per_venue=2,
        ),
        state_age_ms=840,
        total_hwm_nav=Decimal("1.0213"),
        total_latch=False,
        headroom_total_usd=Decimal("4123.456789"),
        open_count=0 if quiet else 3,
        gap_exposure_usd=Decimal("812.5"),
        headroom_gap_usd=Decimal("3310.956789"),
        realized_day_net_usd=Decimal("-100.1"),
    )


def guard_facts() -> wire.GuardFacts:
    return wire.GuardFacts(
        venues={
            wire.Venue.BINANCE: venue_guard_facts(quiet=False),
            wire.Venue.BYBIT: venue_guard_facts(quiet=True),
        },
        live_on=True,
        halt=False,
        total_latch=False,
        headroom_total_usd=Decimal("4123.456789"),
        fast_latch_total=False,
        headroom_fast_total_usd=Decimal(2000),
        sbox_unstable=False,
        open_count=1,
        open_count_max=10,
        steps=wire.GlobalSteps(fast=Decimal("0.02"), last_up_ns=1_759_000_000_000_000_000),
        human_resumes=(
            wire.HumanResume(
                resume_id="hr_01",
                kind=wire.HumanResumeKind.WITHDRAW_PERMISSION_OTHERS,
                scope=(wire.Venue.BYBIT, wire.Venue.OKX),
                at_ns=1_759_500_000_000_000_000,
            ),
        ),
        registered_authorities={
            "dec_0123456789ABCDEFGHJKMNPQRS": wire.RegisteredAuthority(
                kind=wire.AuthorityKind.PLAN,
                symbols=("BTCUSDT", "ETHUSDT"),
                families=(),
                excluded_symbols=(),
                exclude_venues=(wire.Venue.OKX,),
                sides=(wire.AuthoritySide.LONG,),
                size_factor=Decimal("0.75"),
                valid_until_utc_ns=1_760_086_400_000_000_000,
            )
        },
        gap_exposure_usd=Decimal("812.5"),
        headroom_gap_usd=Decimal("3310.956789"),
        gap_budget_on=True,
        release_suspect=wire.ReleaseSuspect(
            release_id="rel_7", trigger="S1", at_ns=1_759_900_000_000_000_000
        ),
        ceiling_set_sha256=SHA_A,
        consent_id="lva_42",
        facts_seq=1234567,
        as_of_ns=1_760_000_000_123_456_789,
    )


def write_request() -> wire.WriteRequest:
    return wire.WriteRequest(
        request_id="req_1",
        venue=wire.Venue.BINANCE,
        segment="USD_M",
        endpoint_id="binance.fapi.order.limit",
        params={"symbol": "BTCUSDT", "price": "61000.1", "quantity": "0.002"},
        client_id="x-ENTRY-1",
        intent_id="ti_0123",
        envelope=wire.GateEnvelope(
            origin=wire.GateOrigin.AI,
            effect=wire.GateEffect.RISK_INCREASING,
            reference_symbol="BTCUSDT",
            authority_ref="dec_0123456789ABCDEFGHJKMNPQRS",
            authority_kind=wire.AuthorityKind.PLAN,
            declared_stop=Decimal(60000),
            worst_entry_price=Decimal("61000.1"),
            target_leverage=12,
            margin_type=wire.MarginMode.ISOLATED,
            ceiling_set_sha256=SHA_A,
            guard_facts_sha256=SHA_B,
            facts_seq=1234567,
            mark_event_ms=1_760_000_000_100,
            bracket_sha256=SHA_B,
        ),
    )


def reducing_request() -> wire.WriteRequest:
    return wire.WriteRequest(
        request_id="req_2",
        venue=wire.Venue.OKX,
        segment="OKX_SWAP",
        endpoint_id="okx.trade.cancel",
        params={},
        client_id="x-PROTECT-2",
        intent_id=None,
        envelope=None,
    )


def outcomes() -> tuple[wire.GateOutcome, ...]:
    return (
        wire.GateOutcome(
            request_id="req_1",
            outcome=wire.GateOutcomeKind.SENT,
            sent=wire.SentAnswer(
                status=200,
                rate_headers={"X-MBX-USED-WEIGHT-1M": "12"},
                body='{"orderId":1}',
                sign_ts=1_760_000_000_200,
            ),
            refusal=None,
            not_ready=None,
            fault_phase=None,
        ),
        wire.GateOutcome(
            request_id="req_2",
            outcome=wire.GateOutcomeKind.REFUSED,
            sent=None,
            refusal=wire.GateRefusal(
                code=GuardCode.RATE, kind=RefusalKind.RACE, retry_after_ms=250
            ),
            not_ready=None,
            fault_phase=None,
        ),
        wire.GateOutcome(
            request_id="req_3",
            outcome=wire.GateOutcomeKind.REFUSED,
            sent=None,
            refusal=wire.GateRefusal(
                code=GuardCode.RISK_PER_TRADE, kind=RefusalKind.CATEGORICAL, retry_after_ms=None
            ),
            not_ready=None,
            fault_phase=None,
        ),
        wire.GateOutcome(
            request_id="req_4",
            outcome=wire.GateOutcomeKind.NOT_READY,
            sent=None,
            refusal=None,
            not_ready=wire.NotReadyReason.CLOCK,
            fault_phase=None,
        ),
        wire.GateOutcome(
            request_id="req_5",
            outcome=wire.GateOutcomeKind.FAULT,
            sent=None,
            refusal=None,
            not_ready=None,
            fault_phase=wire.FaultPhase.WRITE,
        ),
    )


def authority_statement() -> wire.AuthorityStatementV1:
    return wire.AuthorityStatementV1(
        kind=wire.AuthorityKind.TWO_LEG,
        symbols=("BTCUSDT", "BTCUSD_PERP"),
        families=(wire.Family.CRYPTO_PERPETUAL, wire.Family.COIN_M_PERPETUAL),
        excluded_symbols=("ETHUSDT",),
        exclude_venues=(),
        sides=(wire.AuthoritySide.LONG, wire.AuthoritySide.SHORT),
        size_factor=Decimal(1),
        valid_until_utc_ms=1_760_086_400_000,
    )


def attest_frame() -> wire.AttestFrame:
    return wire.AttestFrame(
        provider_id="claude",
        call_id="call_9",
        episode_id="ep_3",
        call_kind=wire.CallKind.FINAL,
        role="final",
        model="model-x",
        cli_version="2.1.0",
        charter_core_sha256=SHA_A,
        system_sha256=SHA_A,
        prompt_sha256=SHA_B,
        answer_sha256=SHA_B,
        answer_bytes='{"action":"ENTER_LONG","symbol":"BTCUSDT"}',
        t_start_ns=1,
        t_end_ns=2,
    )


def ladder_steps() -> tuple[wire.LadderStep, ...]:
    return (
        wire.LadderStep(
            scope=wire.Venue.BYBIT, ladder=wire.Ladder.RISK_PER_TRADE, step=Decimal("0.0075")
        ),
        wire.LadderStep(scope=wire.Venue.BINANCE, ladder=wire.Ladder.FAST, step=Decimal("0.04")),
    )


def band_tolerance_rule() -> wire.BandToleranceRule:
    return wire.BandToleranceRule(min_bps=Decimal(5), min_ticks=2)


def every_sample() -> tuple[object, ...]:
    """At least one sample of every record type of ``wire.RECORD_TYPES``, top-level."""
    facts = guard_facts()
    binance = facts.venues[wire.Venue.BINANCE]
    nested: tuple[object, ...] = (
        binance,
        binance.venue_switch,
        binance.steps,
        binance.steps_pending,
        binance.b3_steps,
        binance.positions[0],
        binance.canary,
        facts.steps,
        facts.human_resumes[0],
        facts.registered_authorities["dec_0123456789ABCDEFGHJKMNPQRS"],
        facts.release_suspect,
        ceiling_view().liquidity,
        write_request().envelope,
        outcomes()[0].sent,
        outcomes()[1].refusal,
    )
    return (
        ceiling_view(),
        facts,
        write_request(),
        reducing_request(),
        *outcomes(),
        authority_statement(),
        attest_frame(),
        *ladder_steps(),
        *nested,
        band_tolerance_rule(),
    )
