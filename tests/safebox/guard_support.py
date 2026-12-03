"""Builders for the guard kernel's tests (task SI1): one passing baseline request and view.

The baseline: BINANCE BTCUSDT (linear), mark 100, a LIMIT BUY of 0.5 at 100 with its declared
stop at 99 (d 1%), E_v 200, every ladder at the step a test chooses (the start by default), L_g
10 written by sbox, a fresh view, his default ceilings (data/ceilings.default.json) and a
registered PLAN authority. ``check`` PASSES it; each test changes one thing.
"""

from dataclasses import replace
from decimal import Decimal
from pathlib import Path
from types import MappingProxyType

from trader_safebox.codes import GuardCode
from trader_safebox.guard.accounting import (
    TIER_BASIS,
    ArmingDay,
    CoinPool,
    KrakenFlex,
    PoolBalance,
    Tier,
    TierBasis,
    TierTable,
)
from trader_safebox.guard.cover import (
    Conditional,
    HeldPosition,
    StopExecution,
    StopKind,
    TriggerSource,
)
from trader_safebox.guard.latches import LatchMachine
from trader_safebox.guard.money import Side
from trader_safebox.guard.nav import NavLedger
from trader_safebox.guard.rules import (
    Action,
    CanaryPolicy,
    CanaryState,
    CeilingDefaults,
    CitedFacts,
    CitedVenue,
    GuardDecision,
    GuardRequest,
    GuardState,
    GuardView,
    Holding,
    Instrument,
    KrakenView,
    LeverageInForce,
    LeverageSource,
    Market,
    MarkHistory,
    MarkTick,
    OrderType,
    Role,
    VenueView,
    Verdict,
    WeightUse,
    check,
    parse_ceiling_defaults,
)
from trader_safebox.guard.staleness import CorrectedClock, MarkAge, SignedSince, VenueFreshness
from trader_safebox.guard.steps import LadderSpecs, LadderState, parse_ladders
from trader_safebox.wire import (
    AuthorityKind,
    AuthoritySide,
    CeilingView,
    Family,
    GateEffect,
    GateEnvelope,
    GateOrigin,
    Ladder,
    LiquidityLimits,
    MarginMode,
    PermissionState,
    RegisteredAuthority,
    Venue,
    VenueSwitchState,
)

DATA = Path(__file__).resolve().parents[2] / "src" / "trader_safebox" / "data"
NOW_NS = 1_792_000_000_000_000_000
NOW_MS = NOW_NS // 1_000_000
DAY_NS = 86_400 * 1_000_000_000
SYMBOL = "BTCUSDT"
SHA_FACTS = "f" * 64
SHA_CEILINGS = "c" * 64
TIERS_SHA = "1" * 64
AUTH = "auth-plan"
D = Decimal


def defaults() -> CeilingDefaults:
    return parse_ceiling_defaults(
        (DATA / "ceilings.default.json").read_bytes(),
        (DATA / "allowlist" / "kraken.json").read_bytes(),
    )


def specs() -> LadderSpecs:
    return parse_ladders((DATA / "ladders.json").read_bytes())


def ceilings(*, gap_budget_on: bool = True, spread_bps: str = "20") -> CeilingView:
    base = defaults()
    families: dict[Family, Decimal] = {
        family: D(spread_bps) for family in Family if family is not Family.UNKNOWN
    }
    return CeilingView(
        values=base.values,
        liquidity=LiquidityLimits(
            min_quote_volume_24h=D(5_000_000),
            max_notional_share_of_volume_24h=D("0.001"),
            new_listing_cooldown_hours=72,
            max_spread_bps=MappingProxyType(families),
        ),
        max_slippage_bps=MappingProxyType(
            {family: D(15) for family in Family if family is not Family.UNKNOWN}
        ),
        allowed_families=tuple(f for f in Family if f is not Family.UNKNOWN),
        gap_budget_on=gap_budget_on,
        f_v=base.f_v,
        slippage_allowance=base.slippage_allowance,
        m_min=base.m_min,
        band_tol_bps=base.band_tol,
        version=1,
        sha256=SHA_CEILINGS,
        as_of_ns=NOW_NS,
    )


def steps_at(
    venues: tuple[Venue, ...] = (Venue.BINANCE,),
    *,
    risk: str | None = None,
    daily: str | None = None,
    drawdown: str | None = None,
    fast: str | None = None,
) -> LadderState:
    """Every venue's ladders at the given steps (the start when None)."""
    state = LadderState.start(specs(), venues)
    entries = dict(state.entries)
    wanted = {Ladder.RISK_PER_TRADE: risk, Ladder.DAILY_LOSS: daily, Ladder.DRAWDOWN: drawdown}
    for key, entry in state.entries.items():
        _scope, ladder = key
        value = fast if ladder is Ladder.FAST else wanted.get(ladder)
        if value is not None:
            index = specs().ladders[ladder].steps.index(D(value))
            entries[key] = replace(entry, index=index)
    return replace(state, entries=MappingProxyType(entries))


def clock(now_ns: int = NOW_NS, skew_ns: int = 0) -> CorrectedClock:
    return CorrectedClock(local_ns=now_ns + skew_ns, exchange_ns=now_ns)


def fresh(*, exposed: bool = False, mark_age_ms: int = 0, healthy: bool = True) -> VenueFreshness:
    return VenueFreshness(
        equity_age_ms=0,
        positions_age_ms=0,
        protect_age_ms=0,
        exposed=exposed,
        mark=MarkAge(age_ms=mark_age_ms, healthy=healthy),
        funding_age_ms=0,
        needs_funding=True,
        unrestored=False,
        journal_writable=True,
        kraken_margin_view_age_ms=0,
    )


def market(
    mark: str = "100",
    *,
    ask: str | None = None,
    bid: str | None = None,
    predicted: str = "0",
    last: str = "0",
) -> Market:
    m = D(mark)
    return Market(
        mark=m,
        mark_event_ms=NOW_MS - 100,
        ask=m * D("1.0001") if ask is None else D(ask),
        ask_age_ms=0,
        bid=m * D("0.9999") if bid is None else D(bid),
        bid_age_ms=0,
        predicted_rate=D(predicted),
        last_rate=D(last),
    )


def tiers(
    *rates: tuple[str, str],
    basis: TierBasis = TierBasis.USD_NOTIONAL,
    initial: str | None = None,
    sha: str = TIERS_SHA,
) -> TierTable:
    rows = rates or (("0", "0.004"),)
    return TierTable(
        basis=basis,
        tiers=tuple(
            Tier(
                floor=D(floor),
                maintenance_rate=D(rate),
                initial_rate=None if initial is None else D(initial),
            )
            for floor, rate in rows
        ),
        sha256=sha,
    )


def instrument(
    *,
    contract_size: str | None = None,
    table: TierTable | None = None,
    tick: str = "0.01",
    min_size: str = "0.001",
    kraken_multiplier: str | None = None,
) -> Instrument:
    return Instrument(
        contract_size=None if contract_size is None else D(contract_size),
        tick=D(tick),
        step=D(min_size),
        min_size=D(min_size),
        tiers=tiers() if table is None else table,
        tiers_age_ms=0,
        listed_at_ns=0,
        quote_volume_24h=D(1_000_000_000),
        kraken_im_multiplier=None if kraken_multiplier is None else D(kraken_multiplier),
    )


def venue(
    v: Venue = Venue.BINANCE,
    *,
    equity: str = "200",
    symbol: str = SYMBOL,
    leverage: int = 10,
    mark: str = "100",
) -> VenueView:
    e = D(equity)
    kraken = None
    if v is Venue.KRAKEN:
        kraken = KrakenView(
            flex=KrakenFlex(
                collateral_value=e,
                margin_equity=e,
                portfolio_value=e,
                balance_value=e,
                total_unrealized=D(0),
                unrealized_funding=D(0),
            ),
            p_last=D(1),
            p_age_ms=0,
            unified_wallet_clear=True,
            unexpected_collateral=False,
            fee_sample=D("0.0005"),
            maker_protected_busy=False,
            pnl_usd_symbols=frozenset({symbol}),
        )
    return VenueView(
        venue=v,
        switch=VenueSwitchState.STARTED,
        permission=PermissionState.OFF,
        fingerprint_approved=True,
        freshness=fresh(),
        pools=(PoolBalance(pool_id=f"{v}.USDT", wallet_usd=e, margin_balance_usd=e),),
        coin_pools=MappingProxyType({}),
        kraken=kraken,
        equity_adjustment_usd=D(0),
        estimated=False,
        day_start_usd=e,
        nav=NavLedger(units=e, hwm_nav=D(1), total_hwm_nav=D(1)),
        reference_usd=e,
        arming_day=ArmingDay(realized_pnl_usd=D(0), fees_usd=D(0), funding_usd=D(0)),
        holdings=(),
        pending=(),
        markets=MappingProxyType({symbol: market(mark)}),
        instruments=MappingProxyType({symbol: instrument(table=tiers(basis=TIER_BASIS[v]))}),
        leverage=MappingProxyType(
            {symbol: LeverageInForce(value=leverage, source=LeverageSource.SBOX_WRITE)}
        ),
        margin_modes=MappingProxyType({symbol: MarginMode.ISOLATED}),
        resting=frozenset(),
        unresolved=frozenset(),
        own_orders=MappingProxyType({}),
        fresh=True,
        snapshot=None,
        since=SignedSince(w_usd=D(0), arming_w_usd=D(0), new_pairs=0),
        gap_snapshot_usd=None,
        journal_pairs=0,
        realized_day_net_usd=D(0),
    )


def authority(
    kind: AuthorityKind = AuthorityKind.PLAN, *, coins: tuple[str, ...] = ("BTC", "ETH", "XRP")
) -> RegisteredAuthority:
    return RegisteredAuthority(
        kind=kind,
        symbols=coins,
        families=(),
        excluded_symbols=(),
        exclude_venues=(),
        sides=(AuthoritySide.LONG, AuthoritySide.SHORT),
        size_factor=D(1),
        valid_until_utc_ns=NOW_NS + DAY_NS,
    )


def view(
    *venues: VenueView,
    now_ns: int = NOW_NS,
    q24_usd: bool = False,
    authorities: dict[str, RegisteredAuthority] | None = None,
) -> GuardView:
    found = venues or (venue(),)
    return GuardView(
        venues=MappingProxyType({item.venue: item for item in found}),
        live_on=True,
        halt=False,
        clock=clock(now_ns),
        fx_basis=D("0.02"),
        q24_usd=q24_usd,
        human_resumes=(),
        authorities=MappingProxyType(authorities or {AUTH: authority()}),
    )


def state(*venues: Venue) -> GuardState:
    found = venues or (Venue.BINANCE,)
    return GuardState(
        latches=LatchMachine.clear(tuple(Venue)),
        weight=MappingProxyType(
            {v: WeightUse(used=0, core_reduce_used=0, hold_until_ms=None) for v in found}
        ),
        manual=None,
        facts_max_age_ms=5_000,
    )


def canary_off() -> CanaryState:
    return CanaryState(
        active=False,
        evidence_venue=None,
        drill_slot_reserved=False,
        other_venues=CanaryPolicy.TRADE_AT_CAP,
        opened=MappingProxyType({}),
    )


def entry(
    *,
    v: Venue = Venue.BINANCE,
    symbol: str = SYMBOL,
    price: str = "100",
    size: str = "0.5",
    side: Side = Side.LONG,
    coin: str = "BTC",
    product: str = Family.CRYPTO_PERPETUAL.value,
) -> GuardRequest:
    return GuardRequest(
        venue=v,
        symbol=symbol,
        coin=coin,
        product=product,
        action=Action.ENTRY,
        role=Role.CORE,
        side=side,
        order_type=OrderType.LIMIT,
        price=D(price),
        size=D(size),
        reduce_only=False,
        attached_stop=None,
        conditional=None,
        target=None,
        leverage=None,
        margin_mode=None,
        mode_target=None,
        pnl_currency=None,
        weight=1,
    )


def envelope(  # noqa: PLR0913 - a builder with one keyword per baseline field
    *,
    stop: str = "99",
    leverage: int = 10,
    effect: GateEffect = GateEffect.RISK_INCREASING,
    kind: AuthorityKind = AuthorityKind.PLAN,
    ref: str = AUTH,
    origin: GateOrigin = GateOrigin.AI,
    symbol: str = SYMBOL,
    bracket: str = TIERS_SHA,
) -> GateEnvelope:
    return GateEnvelope(
        origin=origin,
        effect=effect,
        reference_symbol=symbol,
        authority_ref=ref,
        authority_kind=kind,
        declared_stop=D(stop),
        worst_entry_price=None,
        target_leverage=leverage,
        margin_type=MarginMode.ISOLATED,
        ceiling_set_sha256=SHA_CEILINGS,
        guard_facts_sha256=SHA_FACTS,
        facts_seq=7,
        mark_event_ms=NOW_MS - 100,
        bracket_sha256=bracket,
    )


def cited_from(
    guard_view: GuardView, guard_steps: LadderState, *, as_of_ns: int = NOW_NS - 1_000_000_000
) -> CitedFacts:
    """The snapshot the request cites, equal to the live view unless a test changes it."""
    venues = {}
    for v, item in guard_view.venues.items():
        flat = {s for s in item.markets if all(h.position.symbol != s for h in item.holdings)}
        venues[v] = CitedVenue(
            equity_usd=(
                item.pools[0].wallet_usd
                if item.kraken is None
                else item.kraken.flex.collateral_value
            ),
            risk_step=guard_steps.step(v, Ladder.RISK_PER_TRADE),
            canary_cap=None,
            unprotected=False,
            flat_symbols=frozenset(flat),
        )
    return CitedFacts(
        as_of_ns=as_of_ns,
        venues=MappingProxyType(venues),
        authorities=guard_view.authorities,
        manual=None,
    )


def marks(guard_view: GuardView) -> MarkHistory:
    ticks = {
        (v, symbol): (MarkTick(event_ms=m.mark_event_ms, mark=m.mark),)
        for v, item in guard_view.venues.items()
        for symbol, m in item.markets.items()
    }
    return MarkHistory(ticks=MappingProxyType(ticks))


def run(  # noqa: PLR0913 - a builder with one keyword per baseline field
    request: GuardRequest,
    guard_view: GuardView | None = None,
    *,
    env: GateEnvelope | None = None,
    guard_steps: LadderState | None = None,
    guard_state: GuardState | None = None,
    guard_ceilings: CeilingView | None = None,
    canary: CanaryState | None = None,
    cited: CitedFacts | bool | None = True,
    history: MarkHistory | None = None,
    with_envelope: bool = True,
) -> GuardDecision:
    """``check`` with the baseline for every argument a test leaves out (``cited=True``: the
    snapshot equal to the live view; ``cited=None``: an unpublished hash)."""
    gv = guard_view or view()
    gs = guard_steps or steps_at(tuple(gv.venues))
    snapshot = cited_from(gv, gs) if cited is True else (None if cited is False else cited)
    return check(
        request,
        envelope=(env or envelope()) if with_envelope else None,
        view=gv,
        state=guard_state or state(*gv.venues),
        ceilings=guard_ceilings or ceilings(),
        steps=gs,
        canary=canary or canary_off(),
        cited_facts=snapshot,
        mark_history=history or marks(gv),
    )


def code(decision: GuardDecision) -> GuardCode | None:
    return decision.code if decision.verdict is Verdict.REFUSED else None


def stop_order(  # noqa: PLR0913 - a builder with one keyword per baseline field
    *,
    client_id: str = "stop-1",
    closes: Side = Side.LONG,
    trigger: str = "99",
    quantity: str | None = None,
    kind: StopKind = StopKind.STOP,
    execution: StopExecution = StopExecution.MARKET,
    source: TriggerSource = TriggerSource.MARK,
    price_protect: bool = False,
    acknowledged: bool = True,
    reduce_only: bool = True,
) -> Conditional:
    return Conditional(
        client_id=client_id,
        closes=closes,
        kind=kind,
        execution=execution,
        trigger_source=source,
        trigger=D(trigger),
        quantity=None if quantity is None else D(quantity),
        whole=quantity is None,
        reduce_only=reduce_only,
        price_protect=price_protect,
        activation=False,
        expires=False,
        one_way=True,
        acknowledged=acknowledged,
    )


def held(  # noqa: PLR0913 - a builder with one keyword per baseline field
    *,
    symbol: str = SYMBOL,
    side: Side = Side.LONG,
    qty: str = "1",
    entry_price: str = "100",
    stop: str = "99",
    s_star: str | None = None,
    stops: tuple[Conditional, ...] | None = None,
    mark: str = "100",
    margin: str = "10",
    liq_fee: str = "0.06",
    grew_at_ns: int = NOW_NS - 60_000_000_000,
    contract_size: str | None = None,
    in_flight: bool = False,
) -> HeldPosition:
    return HeldPosition(
        symbol=symbol,
        side=side,
        qty=D(qty),
        entry=D(entry_price),
        contract_size=None if contract_size is None else D(contract_size),
        declared_stop=D(stop),
        s_star=D(stop if s_star is None else s_star),
        stops=(stop_order(closes=side, trigger=stop),) if stops is None else stops,
        mark=D(mark),
        isolated_margin_usd=D(margin),
        liquidation_fee_usd=D(liq_fee),
        grew_at_ns=grew_at_ns,
        whole_close_in_flight=in_flight,
    )


def holding(
    position: HeldPosition,
    *,
    pool: str = "BINANCE.USDT",
    arming: bool = False,
    liquidation_price: str | None = None,
    entry_fee: str = "0",
) -> Holding:
    return Holding(
        position=position,
        pool_id=pool,
        arming=arming,
        liquidation_price=None if liquidation_price is None else D(liquidation_price),
        entry_fee_usd=D(entry_fee),
        funding_reserve_usd=D(0),
    )


def coin_pool(pool_id: str, *, collateral: str, index: str) -> dict[str, CoinPool]:
    return {pool_id: CoinPool(collateral_coin=D(collateral), index_usd=D(index))}


def add_symbol(  # noqa: PLR0913 - a builder with one keyword per baseline field
    item: VenueView,
    symbol: str,
    *,
    mark: str = "100",
    leverage: int = 10,
    table: TierTable | None = None,
    contract_size: str | None = None,
    tick: str = "0.01",
    min_size: str = "0.001",
) -> VenueView:
    """``item`` with one more symbol in its market view, instruments, L_g and margin modes."""
    return replace(
        item,
        markets=MappingProxyType({**item.markets, symbol: market(mark)}),
        instruments=MappingProxyType(
            {
                **item.instruments,
                symbol: instrument(
                    contract_size=contract_size, table=table, tick=tick, min_size=min_size
                ),
            }
        ),
        leverage=MappingProxyType(
            {
                **item.leverage,
                symbol: LeverageInForce(value=leverage, source=LeverageSource.SBOX_WRITE),
            }
        ),
        margin_modes=MappingProxyType({**item.margin_modes, symbol: MarginMode.ISOLATED}),
    )


def kraken_venue(*, equity: str = "200", fee_sample: str | None = "0.0005") -> VenueView:
    """A KRAKEN view whose instrument carries its tier IM and extreme-volatility multiplier."""
    item = venue(Venue.KRAKEN, equity=equity)
    assert item.kraken is not None
    return replace(
        item,
        kraken=replace(item.kraken, fee_sample=None if fee_sample is None else D(fee_sample)),
        instruments=MappingProxyType(
            {SYMBOL: instrument(table=tiers(("0", "0.004"), initial="0.02"), kraken_multiplier="1")}
        ),
    )
