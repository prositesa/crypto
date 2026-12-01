"""GuardFacts: published every 1 s and on every change, with facts_seq, the 120 s snapshot store
and the 24 h hash list (SI6).

Owner document: .cache/si-design/PLAN.md section 4.5 ("Categorical means wrong against the facts
    core was shown": the guard keeps every snapshot it published so the snapshot rule can re-run a
    failed check on the cited one; an envelope citing a hash sbox never published is
    ENVELOPE_MISMATCH), section 6.A section 2 (every GuardFacts field: gap_exposure_usd,
    headroom_gap_usd, gap_budget_on, steps_pending, b3_steps, the hwm basis, release_suspect) and
    task SI6 ("GuardFacts published every 1 s, with facts_seq, the 120 s snapshot store and the
    24 h hash list"; "Must also: publish every GuardFacts field of 6.A section 2").
Filled in: task SI6 of the SAFE BOX plan.

``FactsPublisher.publish`` builds one ``wire.GuardFacts`` from ``GuardRuntime`` (sbox's own view,
never a core number), encodes it, and keeps (sha256, facts_seq) -> CitedFacts for 120 s and the
sha256 list for 24 h. ``cited`` is the lookup the guard gives the snapshot rule. Stale facts are
never reported fresh: a venue's ``stale`` and ``state_age_ms`` come from its own read times.
"""

import hashlib
import threading
from collections import deque
from dataclasses import dataclass, replace
from decimal import Decimal
from fractions import Fraction
from types import MappingProxyType
from typing import Final, cast

from trader_safebox import wire
from trader_safebox.codes import GuardCode
from trader_safebox.guard.accounting import (
    FastHeld,
    GapHeld,
    GapPending,
    daily_headroom,
    drawdown_headroom,
    fast_used,
    gap_terms,
    venue_equity,
)
from trader_safebox.guard.cover import has_whole_cover, x_pos
from trader_safebox.guard.money import PAR, down, up, usd_factors
from trader_safebox.guard.rules import (
    CANARY_CAP_SHARE,
    CANARY_POSITIONS,
    KRAKEN_FX_MAX_AGE_MS,
    CitedFacts,
    CitedVenue,
    GuardView,
    VenueView,
    venue_at_risk,
)
from trader_safebox.guard.staleness import NS_PER_MS, freshness_refusal
from trader_safebox.guard.view import GuardRuntime
from trader_safebox.wire import CeilingKey, Ladder, PermissionState, Venue

NS_PER_SECOND: Final = 1_000_000_000
PUBLISH_EVERY_NS: Final = NS_PER_SECOND
SNAPSHOT_KEEP_NS: Final = 120 * NS_PER_SECOND
HASH_KEEP_NS: Final = 86_400 * NS_PER_SECOND


@dataclass(frozen=True, slots=True, kw_only=True)
class Published:
    """One publication: its bytes, sha256, facts_seq and the snapshot the rules cite."""

    facts: wire.GuardFacts
    raw: bytes
    sha256: str
    cited: CitedFacts


def _ceiling(view: wire.CeilingView, key: CeilingKey) -> Decimal:
    value = view.values[key]
    if not isinstance(value, Decimal):
        raise TypeError(f"{key} holds a number")
    return value


def _equity(item: VenueView) -> Decimal:
    if item.kraken is not None:
        base = min(item.kraken.flex.collateral_value, item.kraken.flex.margin_equity)
    else:
        base = venue_equity(item.pools)
    return down(Fraction(base) + Fraction(item.equity_adjustment_usd))


def _state_age(item: VenueView, now_ns: int) -> int:
    """The age of the venue's own state: the older of its equity and position reads (never
    reported fresh when either was never read: the age since the epoch of the clock)."""
    ages = (item.freshness.equity_age_ms, item.freshness.positions_age_ms)
    if any(age is None for age in ages):
        return now_ns // NS_PER_MS
    return max(age for age in ages if age is not None)


class FactsPublisher:
    """Builds, numbers and keeps GuardFacts (thread safe)."""

    def __init__(self, runtime: GuardRuntime) -> None:
        self._runtime = runtime
        self._lock = threading.Lock()
        self._seq = 0
        self._snapshots: dict[tuple[str, int], tuple[int, CitedFacts]] = {}
        self._hashes: deque[tuple[int, str]] = deque()
        self._last_ns: int | None = None
        self._last_body: bytes | None = None
        self._last_gap_usd: Decimal | None = None
        self.consent_id: str | None = None

    @property
    def facts_seq(self) -> int:
        with self._lock:
            return self._seq

    @property
    def gap_exposure_usd(self) -> Decimal | None:
        """The gap exposure of the last published GuardFacts (None before the first)."""
        with self._lock:
            return self._last_gap_usd

    def due(self, now_ns: int, *, changed: bool = False) -> bool:
        """Every 1 s, and on every change."""
        with self._lock:
            return changed or self._last_ns is None or now_ns - self._last_ns >= PUBLISH_EVERY_NS

    def _venue_facts(
        self, venue: Venue, item: VenueView, guard_view: GuardView
    ) -> tuple[wire.VenueGuardFacts, CitedVenue, Decimal, Decimal]:
        runtime = self._runtime
        ceilings, steps, now = runtime.ceilings, runtime.steps, guard_view.clock.now_ns
        f_v = ceilings.f_v[venue]
        a = ceilings.slippage_allowance
        equity = _equity(item)
        risk_step = min(
            steps.step(venue, Ladder.RISK_PER_TRADE), _ceiling(ceilings, CeilingKey.RISK_PER_TRADE)
        )
        daily_step = min(
            steps.step(venue, Ladder.DAILY_LOSS), _ceiling(ceilings, CeilingKey.DAILY_LOSS)
        )
        dd_step = min(
            steps.step(venue, Ladder.DRAWDOWN), _ceiling(ceilings, CeilingKey.DRAWDOWN_FLATTEN)
        )
        stale_code = freshness_refusal(venue, item.freshness)
        stale = stale_code is not None or not item.fresh
        at_risk = (
            venue_at_risk(item, f_v=f_v, a=a, now_ns=now, q24_usd=guard_view.q24_usd)
            if item.fresh
            else Decimal(0)
        )
        positions = []
        for holding in item.holdings:
            position = holding.position
            market = item.markets.get(position.symbol)
            notional = position.qty * (position.contract_size or position.mark)
            f_next = Decimal(0)
            if market is not None:
                phi = max(
                    Fraction(0),
                    position.side.sign * Fraction(market.predicted_rate),
                    position.side.sign * Fraction(market.last_rate),
                )
                f_next = up(Fraction(notional) * phi)
            positions.append(
                wire.PositionFact(
                    symbol=position.symbol,
                    s_star=position.s_star,
                    whole_cover=has_whole_cover(position, position.s_star),
                    x_pos_usd=x_pos(position, f_v=f_v, a=a, now_ns=now),
                    f_next_usd=f_next,
                )
            )
        latches = runtime.latches.venues.get(venue)
        reasons: list[GuardCode] = []
        if stale_code is not None:
            reasons.append(stale_code)
        if item.permission in {PermissionState.ON, PermissionState.UNKNOWN}:
            reasons.append(GuardCode.PERMISSION)
        if runtime.latches.blocks(venue, arming=False):
            reasons.append(GuardCode.LATCHED)
        if item.realized_day_net_usd is None:
            reasons.append(GuardCode.VIEW_STALE)
        canary = runtime.canary.state()
        cap = (
            Decimal(CANARY_CAP_SHARE.numerator) / Decimal(CANARY_CAP_SHARE.denominator)
            if canary.active
            else None
        )
        hwm = item.nav.hwm_nav
        facts = wire.VenueGuardFacts(
            entry_blocked=bool(reasons),
            block_reasons=tuple(reasons),
            unrestored=item.freshness.unrestored,
            stale=stale,
            equity_guard_usd=equity,
            day_start_equity_usd=item.day_start_usd,
            hwm_nav=hwm,
            nav_units=item.nav.units,
            open_at_risk_usd=at_risk,
            pending_entries=len(item.pending),
            headroom_daily_usd=daily_headroom(
                step=daily_step,
                day_start=item.day_start_usd,
                realized_net=item.realized_day_net_usd,
            )
            if item.realized_day_net_usd is not None
            else Decimal(0),
            headroom_drawdown_usd=drawdown_headroom(
                equity=equity, step=dd_step, hwm_nav=hwm, units=item.nav.units
            )
            if item.nav.units > 0
            else Decimal(0),
            daily_latch=latches is not None and latches.daily_until_ns is not None,
            drawdown_rest_until_ns=None if latches is None else latches.drawdown_until_ns,
            fast_latch=latches is not None and latches.fast_until_ns is not None,
            fast_step=min(
                runtime.steps.step(venue, Ladder.FAST),
                _ceiling(ceilings, CeilingKey.FAST_DAILY_LOSS),
            ),
            headroom_fast_usd=self._fast_room(venue, item, now),
            withdrawal_permission=item.permission,
            permission_read_at_ns=runtime.permissions.read_at_ns(venue),
            venue_switch=wire.VenueSwitch(state=item.switch, reason=item.switch_reason),
            steps=wire.VenueSteps(
                risk_per_trade=risk_step, daily_loss=daily_step, drawdown=dd_step, last_up_ns=None
            ),
            steps_pending=wire.StepsPending(
                daily=daily_step if steps.is_pending(venue, Ladder.DAILY_LOSS) else None,
                drawdown=dd_step if steps.is_pending(venue, Ladder.DRAWDOWN) else None,
            ),
            b3_steps=wire.B3Steps(daily_loss=daily_step, drawdown=dd_step),
            positions=tuple(positions),
            funding_reserve_usd=sum((h.funding_reserve_usd for h in item.holdings), Decimal(0)),
            leverage_in_force=MappingProxyType(runtime.leverage.snapshot(venue)),
            canary=wire.CanaryFacts(
                active=canary.active and canary.evidence_venue is not None,
                evidence_venue=canary.evidence_venue,
                risk_cap_fraction=cap,
                max_positions_per_venue=CANARY_POSITIONS,
            ),
            state_age_ms=_state_age(item, now),
            total_hwm_nav=item.nav.total_hwm_nav,
            total_latch=runtime.latches.total or (latches is not None and latches.total),
            realized_day_net_usd=item.realized_day_net_usd,
        )
        flat = frozenset(
            symbol
            for symbol in item.markets
            if all(h.position.symbol != symbol for h in item.holdings)
            and symbol not in item.resting
            and symbol not in item.unresolved
        )
        cited = CitedVenue(
            equity_usd=equity,
            risk_step=risk_step,
            canary_cap=None if cap is None else cap * risk_step,
            unprotected=any(not p.whole_cover for p in positions),
            flat_symbols=flat,
        )
        gap = gap_terms(
            held=tuple(
                GapHeld(
                    isolated_margin_usd=h.position.isolated_margin_usd,
                    liquidation_fee_usd=h.position.liquidation_fee_usd,
                    entry_fee_usd=h.entry_fee_usd,
                    funding_reserve_usd=h.funding_reserve_usd,
                )
                for h in item.holdings
            ),
            pending=tuple(
                GapPending(notional_usd=p.notional_usd, leverage=p.leverage, f_v=f_v)
                for p in item.pending
            ),
        )
        factors = PAR
        if item.kraken is not None:
            age = item.kraken.p_age_ms
            factors = usd_factors(
                p_last=item.kraken.p_last,
                fresh=age is not None
                and age <= KRAKEN_FX_MAX_AGE_MS
                and item.kraken.p_last is not None,
                basis=guard_view.fx_basis,
            )
        total = Fraction(equity) * factors.equity
        total -= (
            (1 - Fraction(_ceiling(ceilings, CeilingKey.TOTAL_LOSS)))
            * Fraction(item.nav.total_hwm_equity())
            * factors.loss
        )
        facts = replace(
            facts,
            headroom_total_usd=down(total - Fraction(at_risk) * factors.loss),
            gap_exposure_usd=gap,
            headroom_gap_usd=down(total - Fraction(gap) * factors.loss),
            open_count=len(
                {h.position.symbol for h in item.holdings} | {p.symbol for p in item.pending}
            ),
        )
        return facts, cited, at_risk, gap

    def _fast_room(self, venue: Venue, item: VenueView, now_ns: int) -> Decimal:
        held = tuple(
            FastHeld(
                x_pos_usd=x_pos(
                    holding.position,
                    f_v=self._runtime.ceilings.f_v[venue],
                    a=self._runtime.ceilings.slippage_allowance,
                    now_ns=now_ns,
                ),
                arming=holding.arming,
            )
            for holding in item.holdings
        )
        used = Fraction(fast_used(day=item.arming_day, held=held))
        used += sum((Fraction(p.w_usd) for p in item.pending if p.arming), Fraction(0))
        step = min(
            Fraction(self._runtime.steps.step(venue, Ladder.FAST)),
            Fraction(_ceiling(self._runtime.ceilings, CeilingKey.FAST_DAILY_LOSS)),
        )
        return down(step * Fraction(item.day_start_usd) - used)

    def publish(self, now_ns: int) -> Published:
        """Build, number and keep one GuardFacts."""
        runtime = self._runtime
        guard_view = runtime.view()
        venue_facts: dict[Venue, wire.VenueGuardFacts] = {}
        cited_venues: dict[Venue, CitedVenue] = {}
        gap_total = Decimal(0)
        room = Fraction(0)
        gap_room = Fraction(0)
        open_count = 0
        for venue, item in sorted(guard_view.venues.items()):
            one, one_cited, at_risk, gap = self._venue_facts(venue, item, guard_view)
            venue_facts[venue], cited_venues[venue] = one, one_cited
            del at_risk
            room += Fraction(cast("Decimal", one.headroom_total_usd))
            gap_room += Fraction(cast("Decimal", one.headroom_gap_usd))
            gap_total += gap
            open_count += len({h.position.symbol for h in item.holdings})
        ceilings = runtime.ceilings
        latches = runtime.latches
        with self._lock:
            self._seq += 1
            seq = self._seq
            facts = wire.GuardFacts(
                venues=MappingProxyType(venue_facts),
                live_on=guard_view.live_on,
                halt=guard_view.halt,
                total_latch=any(item.total_latch for item in venue_facts.values()),
                headroom_total_usd=down(room),
                fast_latch_total=latches.fast_total_until_ns is not None,
                headroom_fast_total_usd=down(
                    sum(
                        (Fraction(item.headroom_fast_usd) for item in venue_facts.values()),
                        Fraction(0),
                    )
                ),
                sbox_unstable=latches.sbox_unstable,
                open_count=open_count,
                open_count_max=int(_ceiling(ceilings, CeilingKey.OPEN_POSITIONS)),
                steps=wire.GlobalSteps(
                    fast=min(
                        (runtime.steps.step(v, Ladder.FAST) for v in venue_facts),
                        default=Decimal(0),
                    ),
                    last_up_ns=None,
                ),
                human_resumes=guard_view.human_resumes,
                registered_authorities=guard_view.authorities,
                gap_exposure_usd=gap_total,
                headroom_gap_usd=down(gap_room),
                gap_budget_on=ceilings.gap_budget_on,
                release_suspect=runtime.canary.suspect,
                ceiling_set_sha256=ceilings.sha256,
                consent_id=self.consent_id,
                facts_seq=seq,
                as_of_ns=now_ns,
            )
            raw = wire.encode(facts)
            digest = hashlib.sha256(raw).hexdigest()
            cited = CitedFacts(
                as_of_ns=now_ns,
                venues=MappingProxyType(cited_venues),
                authorities=guard_view.authorities,
                manual=runtime.manual,
            )
            self._snapshots[digest, seq] = (now_ns, cited)
            self._hashes.append((now_ns, digest))
            self._expire(now_ns)
            self._last_ns, self._last_body, self._last_gap_usd = now_ns, raw, gap_total
        return Published(facts=facts, raw=raw, sha256=digest, cited=cited)

    def _expire(self, now_ns: int) -> None:
        for key in [k for k, (at, _) in self._snapshots.items() if now_ns - at > SNAPSHOT_KEEP_NS]:
            del self._snapshots[key]
        while self._hashes and now_ns - self._hashes[0][0] > HASH_KEEP_NS:
            self._hashes.popleft()

    def cited(self, sha: str | None, seq: int | None) -> CitedFacts | None:
        """The snapshot an envelope cites, if sbox published it within 120 s; None otherwise
        (the rules then answer ENVELOPE_MISMATCH for a RISK_INCREASING or SETTING request)."""
        if sha is None or seq is None:
            return None
        with self._lock:
            found = self._snapshots.get((sha, seq))
        return None if found is None else found[1]

    def published_within_24h(self, sha: str) -> bool:
        """The 24 h hash list (evidence and the digest's lookups)."""
        with self._lock:
            return any(digest == sha for _, digest in self._hashes)

    def attach(self) -> None:
        """Make this publisher the runtime's citation lookup (the snapshot rule)."""
        self._runtime.cited = self.cited
