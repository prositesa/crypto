# --- direction labels -----------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class DirectionTarget:
    """What a forecast row is labelled against: the pack's time and theta, the answer's times.

    ``theta`` is the ``theta_h`` frozen in the pack (``theta_of`` for the 15m horizon).
    """

    as_of_ms: int
    receipt_ms: int
    recorded_ms: int
    horizon_s: int
    theta: Decimal

    def __post_init__(self) -> None:
        _check_record(self.as_of_ms, self.receipt_ms, self.recorded_ms)
        if self.horizon_s not in HORIZONS_S:
            raise ValueError(f"horizon_s is one of {HORIZONS_S}")
        _positive_decimal(self.theta, "theta")


@dataclass(frozen=True, slots=True)
class DirectionLabel:
    """The label of one forecast row at one horizon. Prices and ``r`` only when RESOLVED."""

    status: LabelStatus
    void_reason: VoidReason | None
    outcome: OutcomeClass | None
    log_return: Decimal | None
    p_ref: Decimal | None
    p_end: Decimal | None
    ref_open_ms: int
    end_ms: int
    ready_ms: int


def direction_label(
    target: DirectionTarget,
    bars_1m: Sequence[Candle],
    now_ms: int,
    *,
    policy: LabelPolicy = DEFAULT_LABEL_POLICY,
    sessions: Sequence[SessionSpan] = (),
    reference: LabelReference | None = None,
) -> DirectionLabel:
    """The direction label of ``target`` as the bars known at ``now_ms`` (exchange time) give it.

    Raises:
        ValueError: a bar is not a 1m ``TRADE`` candle, the open times are not strictly
            ascending, or ``reference`` belongs to another receipt time.
    """
    now = _whole(now_ms, 0, 2**63 - 1, "now_ms")
    ref_open = reference_open_ms(target.receipt_ms)
    end = ref_open + target.horizon_s * SECOND_MS
    ready = end + policy.embargo_s * SECOND_MS
    unresolved = DirectionLabel(
        status=LabelStatus.PENDING,
        void_reason=None,
        outcome=None,
        log_return=None,
        p_ref=None,
        p_end=None,
        ref_open_ms=ref_open,
        end_ms=end,
        ready_ms=ready,
    )
    if _is_late(target.as_of_ms, target.recorded_ms, policy):
        return replace(unresolved, status=LabelStatus.EXCLUDED_LATE)
    if now < ready:
        return unresolved
    if _session_closed(sessions, ref_open, end):
        return replace(unresolved, status=LabelStatus.VOID, void_reason=VoidReason.SESSION_CLOSED)
    by_open = _minute_bars(bars_1m, now)
    for open_ms in range(ref_open, end, MINUTE_MS):
        if open_ms not in by_open:
            status, reason = _missing_status(
                by_open, open_ms, end + policy.void_after_s * SECOND_MS, now
            )
            return replace(unresolved, status=status, void_reason=reason)
    p_ref = _reference_price(reference, ref_open, by_open[ref_open])
    p_end = by_open[end - MINUTE_MS].close
    r = log_return(p_end, p_ref)
    return replace(
        unresolved,
        status=LabelStatus.RESOLVED,
        outcome=outcome_class(r, target.theta),
        log_return=r,
        p_ref=p_ref,
        p_end=p_end,
    )


# --- barrier labels -------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class BarrierPlan:
    """A plan as its barriers see it: side, entry kind, prices (TP1 only) and windows in seconds.

    ``fill_window_s`` is how long a LIMIT entry may wait to fill (0 for MARKET).

    Raises:
        ValueError: the side or kind is NONE, a price is not above zero, the stop or the take-profit
            is on the wrong side of the entry, or a window is out of range.
    """

    side: PlanSide
    entry_kind: EntryKind
    entry: Decimal
    stop: Decimal
    take_profit: Decimal
    max_hold_s: int
    fill_window_s: int

    def __post_init__(self) -> None:
        if self.side not in {PlanSide.LONG, PlanSide.SHORT}:
            raise ValueError("a barrier plan is LONG or SHORT")
        if self.entry_kind not in {EntryKind.MARKET, EntryKind.LIMIT}:
            raise ValueError("a barrier plan enters at MARKET or with a LIMIT")
        entry = _positive_decimal(self.entry, "entry")
        stop = _positive_decimal(self.stop, "stop")
        target = _positive_decimal(self.take_profit, "take_profit")
        if self.side is PlanSide.LONG and not stop < entry < target:
            raise ValueError("a LONG plan needs stop < entry < take_profit")
        if self.side is PlanSide.SHORT and not target < entry < stop:
            raise ValueError("a SHORT plan needs take_profit < entry < stop")
        _minutes(self.max_hold_s, MINUTE_MS // SECOND_MS, MAX_HOLD_S, "max_hold_s")
        if self.entry_kind is EntryKind.MARKET:
            _whole(self.fill_window_s, 0, 0, "fill_window_s of a MARKET entry")
        else:
            _minutes(
                self.fill_window_s, MINUTE_MS // SECOND_MS, MAX_FILL_WINDOW_S, "fill_window_s"
            )

    @property
    def is_long(self) -> bool:
        """True for a LONG plan."""
        return self.side is PlanSide.LONG


def _minutes(value: object, low: int, high: int, name: str) -> None:
    if _whole(value, low, high, name) % (MINUTE_MS // SECOND_MS):
        raise ValueError(f"{name} is whole minutes")


@dataclass(frozen=True, slots=True)
class BarrierTarget:
    """A plan and its times: the pack's ``as_of``, the answer's receipt and its record time."""

    plan: BarrierPlan
    as_of_ms: int
    receipt_ms: int
    recorded_ms: int

    def __post_init__(self) -> None:
        if not isinstance(self.plan, BarrierPlan):
            raise TypeError("plan must be a BarrierPlan")
        _check_record(self.as_of_ms, self.receipt_ms, self.recorded_ms)


@dataclass(frozen=True, slots=True)
class BarrierLabel:
    """The barrier label of one plan. ``scored_as`` is STOP_FIRST for AMBIGUOUS.

    ``fill_open_ms`` is the open of the fill bar and ``exit_open_ms`` that of the deciding bar (or
    of the last held bar for TIMEOUT); both are None for NOT_FILLED. ``r_multiple``, ``mfe_r``
    and ``mae_r`` are in R (``|fill - stop|``) at 1E-9.
    """

    status: LabelStatus
    void_reason: VoidReason | None
    outcome: BarrierOutcome | None
    scored_as: BarrierOutcome | None
    ambiguous: bool
    fill_open_ms: int | None
    fill_price: Decimal | None
    exit_open_ms: int | None
    r_multiple: Decimal | None
    mfe_r: Decimal | None
    mae_r: Decimal | None
    ready_ms: int


@dataclass(slots=True)
class _Fill:
    """A filled entry and the excursions seen since (internal, mutable during the walk)."""

    open_ms: int
    price: Decimal
    risk: Decimal
    mfe: Decimal
    mae: Decimal


@dataclass(frozen=True, slots=True)
class _Missing:
    """The walk needs the bar that opens at ``open_ms`` and does not have it."""

    open_ms: int


@dataclass(frozen=True, slots=True)
class _Decided:
    """How the walk ended: the outcome, the fill (None for NOT_FILLED), the exit, and the end of
    the walked span (exclusive), for the session check."""

    outcome: BarrierOutcome
    fill: _Fill | None
    exit_open_ms: int | None
    exit_price: Decimal | None
    walked_end_ms: int


def _excursion(plan: BarrierPlan, fill: _Fill, price: Decimal, *, favourable: bool) -> Decimal:
    """How far ``price`` is from the fill in R, in the favourable or adverse direction (>= 0)."""
    move = price - fill.price if plan.is_long == favourable else fill.price - price
    with localcontext(_CTX):
        return max(Decimal(0), move / fill.risk)


def _touches(plan: BarrierPlan, bar: Candle) -> tuple[bool, bool]:
    """(stop touched, take-profit touched) by ``bar``."""
    if plan.is_long:
        return bar.low <= plan.stop, bar.high >= plan.take_profit
    return bar.high >= plan.stop, bar.low <= plan.take_profit


def _best(plan: BarrierPlan, bar: Candle) -> Decimal:
    return bar.high if plan.is_long else bar.low


def _worst(plan: BarrierPlan, bar: Candle) -> Decimal:
    return bar.low if plan.is_long else bar.high


def _hold(
    plan: BarrierPlan, fill: _Fill, by_open: Mapping[int, Candle], first_ms: int
) -> _Missing | _Decided:
    """Walk the held bars from ``first_ms`` to ``fill.open_ms + max_hold``: the first stop or
    take-profit touch decides; both in one bar is AMBIGUOUS; none is TIMEOUT."""
    last_ms = first_ms - MINUTE_MS
    for open_ms in range(first_ms, fill.open_ms + plan.max_hold_s * SECOND_MS, MINUTE_MS):
        bar = by_open.get(open_ms)
        if bar is None:
            return _Missing(open_ms)
        stop_hit, target_hit = _touches(plan, bar)
        if stop_hit:
            fill.mae = max(fill.mae, Decimal(1))
        if target_hit:
            fill.mfe = max(fill.mfe, _excursion(plan, fill, plan.take_profit, favourable=True))
        if stop_hit or target_hit:
            if stop_hit and target_hit:
                outcome = BarrierOutcome.AMBIGUOUS
            else:
                outcome = BarrierOutcome.STOP_FIRST if stop_hit else BarrierOutcome.TP_FIRST
            price = plan.take_profit if outcome is BarrierOutcome.TP_FIRST else plan.stop
            return _Decided(outcome, fill, open_ms, price, open_ms + MINUTE_MS)
        fill.mfe = max(fill.mfe, _excursion(plan, fill, _best(plan, bar), favourable=True))
        fill.mae = max(fill.mae, _excursion(plan, fill, _worst(plan, bar), favourable=False))
        last_ms = open_ms
    close = by_open[last_ms].close
    return _Decided(BarrierOutcome.TIMEOUT, fill, last_ms, close, last_ms + MINUTE_MS)


def _limit_walk(
    plan: BarrierPlan, by_open: Mapping[int, Candle], ref_open: int
) -> _Missing | _Decided:
    """A LIMIT entry fills at its price on the first bar that touches it. On the fill bar a stop
    touch decides (the price passed the entry to reach it); a take-profit touch there does not
    count, because it may have come before the fill."""
    fill_end = ref_open + plan.fill_window_s * SECOND_MS
    for open_ms in range(ref_open, fill_end, MINUTE_MS):
        bar = by_open.get(open_ms)
        if bar is None:
            return _Missing(open_ms)
        touched = bar.low <= plan.entry if plan.is_long else bar.high >= plan.entry
        if not touched:
            continue
        fill = _Fill(open_ms, plan.entry, abs(plan.entry - plan.stop), Decimal(0), Decimal(0))
        if _touches(plan, bar)[0]:
            fill.mae = Decimal(1)
            return _Decided(
                BarrierOutcome.STOP_FIRST, fill, open_ms, plan.stop, open_ms + MINUTE_MS
            )
        fill.mae = _excursion(plan, fill, _worst(plan, bar), favourable=False)
        return _hold(plan, fill, by_open, open_ms + MINUTE_MS)
    return _Decided(BarrierOutcome.NOT_FILLED, None, None, None, fill_end)


def _market_walk(
    plan: BarrierPlan,
    by_open: Mapping[int, Candle],
    ref_open: int,
    reference: LabelReference | None,
) -> _Missing | _Decided:
    """A MARKET entry fills at ``P_ref``; outside (stop, take-profit) it cannot be protected and
    is NOT_FILLED. The reference bar is held from its open, so all of it counts."""
    ref_bar = by_open.get(ref_open)
    if ref_bar is None:
        return _Missing(ref_open)
    price = _reference_price(reference, ref_open, ref_bar)
    low, high = (plan.stop, plan.take_profit) if plan.is_long else (plan.take_profit, plan.stop)
    if not low < price < high:
        return _Decided(BarrierOutcome.NOT_FILLED, None, None, None, ref_open + MINUTE_MS)
    fill = _Fill(ref_open, price, abs(price - plan.stop), Decimal(0), Decimal(0))
    return _hold(plan, fill, by_open, ref_open)


def _barrier_of(decided: _Decided, plan: BarrierPlan, ready_ms: int) -> BarrierLabel:
    fill = decided.fill
    if fill is None or decided.exit_price is None:
        return BarrierLabel(
            status=LabelStatus.RESOLVED,
            void_reason=None,
            outcome=decided.outcome,
            scored_as=decided.outcome,
            ambiguous=False,
            fill_open_ms=None,
            fill_price=None,
            exit_open_ms=None,
            r_multiple=None,
            mfe_r=None,
            mae_r=None,
            ready_ms=ready_ms,
        )
    move = decided.exit_price - fill.price if plan.is_long else fill.price - decided.exit_price
    with localcontext(_CTX):
        r_multiple = _quantised(move / fill.risk)
    ambiguous = decided.outcome is BarrierOutcome.AMBIGUOUS
    return BarrierLabel(
        status=LabelStatus.RESOLVED,
        void_reason=None,
        outcome=decided.outcome,
        scored_as=BarrierOutcome.STOP_FIRST if ambiguous else decided.outcome,
        ambiguous=ambiguous,
        fill_open_ms=fill.open_ms,
        fill_price=fill.price,
        exit_open_ms=decided.exit_open_ms,
        r_multiple=r_multiple,
        mfe_r=_quantised(fill.mfe),
        mae_r=_quantised(fill.mae),
        ready_ms=ready_ms,
    )


def barrier_label(
    target: BarrierTarget,
    bars_1m: Sequence[Candle],
    now_ms: int,
    *,
    policy: LabelPolicy = DEFAULT_LABEL_POLICY,
    sessions: Sequence[SessionSpan] = (),
    reference: LabelReference | None = None,
) -> BarrierLabel:
    """The barrier label of ``target.plan`` as the bars known at ``now_ms`` give it.

    The window is ``[P_ref time, + fill window + max_hold)``; the label is PENDING until its end
    plus the embargo, even when a barrier was touched earlier (never partial). VOID for a missing
    bar on the walked path with a later bar present, for a NO_TRADING or UNKNOWN session over the
    walked span, or when still unresolved ``void_after_s`` after the window.

    Raises:
        ValueError: as ``direction_label``.
    """
    plan = target.plan
    now = _whole(now_ms, 0, 2**63 - 1, "now_ms")
    ref_open = reference_open_ms(target.receipt_ms)
    window_end = ref_open + (plan.fill_window_s + plan.max_hold_s) * SECOND_MS
    ready = window_end + policy.embargo_s * SECOND_MS
    unresolved = BarrierLabel(
        status=LabelStatus.PENDING,
        void_reason=None,
        outcome=None,
        scored_as=None,
        ambiguous=False,
        fill_open_ms=None,
        fill_price=None,
        exit_open_ms=None,
        r_multiple=None,
        mfe_r=None,
        mae_r=None,
        ready_ms=ready,
    )
    if _is_late(target.as_of_ms, target.recorded_ms, policy):
        return replace(unresolved, status=LabelStatus.EXCLUDED_LATE)
    if now < ready:
        return unresolved
    by_open = _minute_bars(bars_1m, now)
    if plan.entry_kind is EntryKind.LIMIT:
        walked = _limit_walk(plan, by_open, ref_open)
    else:
        walked = _market_walk(plan, by_open, ref_open, reference)
    if isinstance(walked, _Missing):
        if _session_closed(sessions, ref_open, walked.open_ms + MINUTE_MS):
            return replace(unresolved, status=LabelStatus.VOID, void_reason=VoidReason.SESSION_CLOSED)
        unresolved_after = window_end + policy.void_after_s * SECOND_MS
        status, reason = _missing_status(by_open, walked.open_ms, unresolved_after, now)
        return replace(unresolved, status=status, void_reason=reason)
    if _session_closed(sessions, ref_open, walked.walked_end_ms):
        return replace(unresolved, status=LabelStatus.VOID, void_reason=VoidReason.SESSION_CLOSED)
    return _barrier_of(walked, plan, ready)


def tp_first_event(label: BarrierLabel) -> bool | None:
    """The binary event a plan's ``p_tp_first`` is scored on: True for TP_FIRST, False for
    STOP_FIRST, AMBIGUOUS and TIMEOUT, None when not scored (not RESOLVED, or NOT_FILLED)."""
    if label.status is not LabelStatus.RESOLVED or label.outcome is BarrierOutcome.NOT_FILLED:
        return None
    return label.outcome is BarrierOutcome.TP_FIRST
