"""Only named original P14 fixture declarations; no unrelated test campaign."""

from __future__ import annotations

from decimal import Decimal

from trader_domain.brain_catalog import ProviderId, Role
from trader_domain.brain_outputs import ObjectionLevel, Stance
from trader_domain.brain_pack import RegimeBucket
from trader_domain.contract_family import ContractFamily, ContractVenue
from trader_domain.exchange_models import PositionDirection
from trader_domain.learn_records import (
    CashEvent,
    EntryLeg,
    ExactRatio,
    ExecutionRecord,
    ExitLeg,
    FrozenContext,
    FrozenPlan,
    MultiplierRecord,
    RoleBrainRecord,
    ShortfallInput,
    TradeIdentity,
    TradeOutcome,
    TradePath,
    TradeTiming,
    TrainingExample,
    TrainingOrigin,
    shortfall,
)
from trader_domain.manage_vocab import ExitCategory, Truth
from trader_domain.market_quality import VerdictStatus
from trader_domain.risk_intent import RiskBook
from trader_domain.risk_sizing import KellyPhase
from trader_domain.venues import InstrumentKey, MarginModel, VenueId

D = Decimal


HASH = "a" * 64


BODY = "0" * 26


def cash(amount: str, *, funding: bool = False, asset: str = "USDT") -> CashEvent:
    return CashEvent(
        event_ref="funding" if funding else "fee",
        asset=asset,
        amount=D(amount),
        at_ns=7,
        liquidity="FUNDING" if funding else "TAKER",
    )


def execution(
    *,
    side: PositionDirection = PositionDirection.LONG,
    legs: int = 1,
) -> ShortfallInput:
    # One entry/exit may be split without changing economics; three exits are multi-TP.
    prices = (D(110),) if legs == 1 else (D(109), D(111)) if legs == 2 else (D(108), D(110), D(112))
    quantity = D(6) / legs
    asset = "USDT"
    return ShortfallInput(
        margin_model=MarginModel.BINANCE_USDM,
        side=side,
        settlement_asset=asset,
        contract_multiplier=D(1),
        planned_entry=D(100),
        planned_stop=D(90) if side is PositionDirection.LONG else D(110),
        decision_mark=D(100),
        entries=tuple(
            EntryLeg(
                quantity=quantity, fill_price=D(101), arrival_mark=D("100.5"), exchange_ns=3 + i
            )
            for i in range(legs)
        ),
        exits=tuple(
            ExitLeg(
                quantity=quantity, fill_price=price, decision_mark=price + D(1), exchange_ns=10 + i
            )
            for i, price in enumerate(prices)
        ),
        fees=(cash("0.6", asset=asset),),
        funding=(cash("-0.12", funding=True, asset=asset),),
        observed_net_pnl=D("53.28"),
        observed_ledger_ref="ledger-actual",
    )


def training_example() -> TrainingExample:
    data = execution()
    return TrainingExample(
        example_id="tex_" + BODY,
        release_id="release-observed",
        identity=TradeIdentity(
            trade_id="trade",
            book=RiskBook.PAPER,
            venue=VenueId.BINANCE,
            key=InstrumentKey(ContractVenue.USD_M, "BTCUSDT"),
            family=ContractFamily.CRYPTO_PERPETUAL,
            side=PositionDirection.LONG,
            origin=TrainingOrigin.RULE,
            lineage_id="lineage",
            strategy_version_id="strategy",
            rule_version="rv_" + BODY,
            plan_id="plan",
            plan_family_id=None,
            decision_id="decision",
            trade_intent_id="intent",
            limit_set_hash=HASH,
            adapt_set_id="ads_" + BODY,
            brain_weight_snapshot_hash=HASH,
            fill_model_version="fill-v1",
            cost_model_version="cost-v1",
            cluster_id="cluster",
        ),
        timing=TradeTiming(
            trigger_event_t=1,
            decision_ns=2,
            order_send_ns=3,
            first_fill_t=4,
            exit_trigger_t=5,
            last_fill_t=6,
            holding_s=D(2),
            entry_to_stop_window_ms=None,
        ),
        context=FrozenContext(
            regime_entry=RegimeBucket.RANGE_NORMAL,
            regime_exit="UNKNOWN",
            bocpd_alarm=Truth.UNKNOWN,
            session="UTC",
            sigma_1h=None,
            atr14=None,
            spread_bps=None,
            depth_half_percent=None,
            imbalance=None,
            btc_shock_state="UNKNOWN",
            funding=None,
            oi_change=None,
            event_window=Truth.UNKNOWN,
            dq_verdict=VerdictStatus.PASS,
            liquidity_tercile=1,
            pack_hash=HASH,
        ),
        brains=(
            RoleBrainRecord(
                role=Role.FORECASTER,
                provider=ProviderId.OLLAMA,
                model="observed-model",
                cli_version="1",
                stance=Stance.LONG,
                probability_up=D(50),
                probability_flat=D(30),
                probability_down=D(20),
                p_tp_first_pct=D(60),
                objection_level=ObjectionLevel.NONE,
                stated_ev_r=None,
                confidence_pct=D(99),
                weight_in_force=D(1),
                latency_ns=1,
                dissent=False,
                self_critique_answer_refs=(),
                original_output_ref="stored-answer",
            ),
        ),
        plan=FrozenPlan(
            trigger_spec_hash=HASH,
            planned_entry=D(100),
            planned_stop=D(90),
            planned_tps=(D(110),),
            invalidation_spec_hash=HASH,
            valid_until_ns=100,
            planned_r=D(1),
            requested_risk_fraction=D("0.01"),
            approved_risk_fraction=D("0.01"),
            multiplier_chain=(
                MultiplierRecord(name="m_learn", value=D(1), source_ref="adapt-snapshot"),
            ),
            kelly_phase=KellyPhase.BOOTSTRAP,
            kelly_state_ref="kelly-state",
        ),
        execution=ExecutionRecord(
            shortfall_input=data,
            entry_vwap=ExactRatio(numerator=101, denominator=1),
            exit_vwap=ExactRatio(numerator=110, denominator=1),
            rejects=(),
            latency_segment_refs=(),
            protection_incident_refs=(),
        ),
        path=TradePath(
            mfe_r=None,
            mfe_at_ns=None,
            mae_r=None,
            mae_at_ns=None,
            barrier_label="UNKNOWN",
            post_exit_1h_r=None,
            post_exit_4h_r=None,
            post_exit_24h_r=None,
            path_complete=False,
        ),
        outcome=TradeOutcome(
            observed_pnl=D("53.28"),
            observed_pnl_asset="USDT",
            gross_r=D("0.9"),
            net_r=D("0.888"),
            shortfall=shortfall(data),
            exit_reason=ExitCategory.TARGET_REACHED,
            loss_class=None,
            causes=(),
            quality_flags=(),
            excluded_from_learning=False,
        ),
    )
