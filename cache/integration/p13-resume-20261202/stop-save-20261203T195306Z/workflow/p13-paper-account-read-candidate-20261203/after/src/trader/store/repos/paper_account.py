"""Bounded display projection of original PAPER objects, kept on the Store side."""

from collections.abc import Callable
from dataclasses import asdict, dataclass
from decimal import Decimal

from trader.store.audit_db import AuditHead
from trader_domain.canonical_json import canonical_bytes
from trader_domain.paper_account_read import (
    PaperAccountFrame,
    PaperAccountReadCut,
    PaperAccountSourceRef,
    PaperAmountView,
    PaperBalanceView,
    PaperFillView,
    PaperGapView,
    PaperOrderView,
    PaperPositionView,
    PaperResultView,
)
from trader_domain.paper_cash import PaperCashAmount, PaperCashScalarUnavailableError, cash_scalar
from trader_domain.paper_financial import PaperFinancialCut
from trader_domain.paper_money import paper_decimal_text
from trader_domain.paper_ports import PaperSaved
from trader_domain.paper_results import PaperResultBatch
from trader_domain.venue_models import VenueAlgo, VenueOrder
from trader_domain.venue_profile import VenueProfile
from trader_domain.venues import InstrumentKey


class PaperAccountReadLimitError(ValueError):
    """The caller's original source or selected-frame budget cannot admit this read."""


class PaperAccountCursorChangedError(ValueError):
    """Valid caller continuation no longer describes the original source cut (409)."""


class PaperAccountUnknownScopeError(ValueError):
    """No original configured or retained PAPER scope matches this selection (400)."""


class PaperAccountUnavailableError(RuntimeError):
    """The original PAPER owner/service cannot currently serve this read (503)."""


@dataclass(frozen=True, slots=True)
class PaperAccountPage:
    """Core-only original objects plus the ONE selected public transport frame."""

    financial: PaperFinancialCut | None
    batches: tuple[PaperResultBatch, ...]
    audit_head: AuditHead
    frame: PaperAccountFrame
    frame_bytes: bytes


def _amount(value: Decimal | PaperCashAmount | None) -> PaperAmountView:
    if value is None:
        return PaperAmountView(None, "UNKNOWN")
    try:
        scalar = cash_scalar(value)
    except PaperCashScalarUnavailableError:
        return PaperAmountView(None, "SCALAR_UNAVAILABLE")
    return PaperAmountView(paper_decimal_text(scalar), "KNOWN")


def _balances(
    financial: PaperFinancialCut | None, cut: PaperAccountReadCut, check: Callable[[], None]
) -> tuple[PaperBalanceView, ...]:
    result: list[PaperBalanceView] = []
    if financial is not None:
        for pool in financial.pools:
            check()
            if pool.venue.value == cut.venue_id and pool.segment.value == cut.segment:
                result.append(
                    PaperBalanceView(
                        pool.venue.value,
                        pool.segment.value,
                        pool.pool_id,
                        pool.asset,
                        _amount(pool.wallet_terms),
                        _amount(pool.available_cash_terms),
                        _amount(pool.margin_terms),
                        _amount(pool.realized_pnl_terms),
                        _amount(pool.unrealized_pnl_terms),
                        _amount(pool.commissions_terms),
                        _amount(pool.funding_terms),
                    )
                )
    return tuple(result)


def _positions(
    latest: PaperSaved | None, cut: PaperAccountReadCut, check: Callable[[], None]
) -> tuple[PaperPositionView, ...]:
    result: list[PaperPositionView] = []
    if latest is None or cut.scope_head is None:
        return ()
    for engine in latest.transition.state.engines:
        check()
        result.append(
            PaperPositionView(
                engine.profile.key.text,
                engine.profile.qty_unit.value,
                _amount(engine.quantity),
                _amount(engine.entry_price),
                _amount(None if engine.frame is None else engine.frame.mark_price),
                None if engine.frame is None else engine.frame.utc_ns,
                engine.leverage,
                cut.scope_head,
            )
        )
    return tuple(result)


def _normal_order(
    native: VenueOrder, profile: VenueProfile | None, source: PaperAccountSourceRef
) -> PaperOrderView:
    return PaperOrderView(
        native.key.text, "ORDER", native.order_id, native.client_id, native.side.value,
        None if profile is None else profile.qty_unit.value,
        None if profile is None else profile.margin_asset,
        native.order_type.value, native.status.value, _amount(native.quantity),
        _amount(native.executed_quantity), _amount(native.price), _amount(None),
        native.update_time_ms, source,
    )


def _conditional_order(
    native: VenueAlgo, profile: VenueProfile | None, source: PaperAccountSourceRef
) -> PaperOrderView:
    return PaperOrderView(
        native.key.text, "ALGO", native.algo_id, native.client_id, native.side.value,
        None if profile is None else profile.qty_unit.value,
        None if profile is None else profile.margin_asset,
        native.algo_type.value, native.status.value, _amount(native.quantity),
        _amount(None), _amount(native.limit_price), _amount(native.trigger_price),
        native.update_time_ms, source,
    )


def _orders(
    batch: PaperResultBatch,
    source: PaperAccountSourceRef,
    profiles: dict[InstrumentKey, VenueProfile],
    check: Callable[[], None],
) -> tuple[PaperOrderView, ...]:
    result: list[PaperOrderView] = []
    for facts in batch.saved.transition.orders:
        check()
        if facts.normal is not None:
            native = facts.normal
            result.append(_normal_order(native, profiles.get(native.key), source))
        elif facts.conditional is not None:
            conditional = facts.conditional
            result.append(
                _conditional_order(conditional, profiles.get(conditional.key), source)
            )
        else:
            raise ValueError("PAPER_ACCOUNT_ORIGINAL_ORDER_REQUIRED")
    return tuple(result)


def _fills(
    batch: PaperResultBatch,
    source: PaperAccountSourceRef,
    profiles: dict[InstrumentKey, VenueProfile],
    check: Callable[[], None],
) -> tuple[PaperFillView, ...]:
    result: list[PaperFillView] = []
    for facts in batch.saved.transition.fills:
        check()
        fill = facts.fill
        profile = profiles.get(fill.key)
        result.append(
            PaperFillView(
                fill.key.text,
                fill.trade_id,
                fill.order_id,
                fill.client_id,
                fill.side.value,
                None if profile is None else profile.qty_unit.value,
                _amount(fill.quantity),
                _amount(fill.price),
                _amount(fill.commission),
                fill.commission_asset,
                _amount(fill.realized_pnl),
                None if profile is None else profile.margin_asset,
                fill.event_time_ms,
                facts.gap_replay,
                source,
            )
        )
    return tuple(result)


def account_frame(
    financial: PaperFinancialCut | None,
    latest: PaperSaved | None,
    batches: tuple[PaperResultBatch, ...],
    sources: tuple[PaperAccountSourceRef, ...],
    cut: PaperAccountReadCut,
    *,
    after_sequence: int,
    has_more: bool,
    source_bytes: int,
    check: Callable[[], None],
) -> PaperAccountFrame:
    """Project selected original facts; history order rows are changes, not a census."""
    if len(batches) != len(sources):
        raise ValueError("PAPER_ACCOUNT_ORIGINAL_BATCH_REFERENCES_REQUIRED")
    orders: list[PaperOrderView] = []
    fills: list[PaperFillView] = []
    results: list[PaperResultView] = []
    for batch, source in zip(batches, sources, strict=True):
        check()
        profiles = {row.profile.key: row.profile for row in batch.saved.transition.state.engines}
        orders.extend(_orders(batch, source, profiles, check))
        fills.extend(_fills(batch, source, profiles, check))
        gaps: list[PaperGapView] = []
        for gap in batch.unreplayed_gaps:
            check()
            gaps.append(
                PaperGapView(
                    gap.key.text,
                    gap.saved_event_id,
                    gap.saved_sequence,
                    gap.saved_revision,
                    gap.processed_utc_ns,
                    gap.restart_utc_ns,
                )
            )
        results.append(
            PaperResultView(
                source,
                batch.from_utc_ns,
                batch.through_utc_ns,
                batch.quality.value,
                batch.coverage_complete,
                tuple(gaps),
            )
        )
    return PaperAccountFrame(
        cut,
        financial is not None,
        after_sequence,
        after_sequence if not batches else batches[-1].saved.sequence,
        has_more,
        _balances(financial, cut, check),
        _positions(latest, cut, check),
        tuple(orders),
        tuple(fills),
        tuple(results),
        source_bytes,
        "ORIGINAL_REPLAY_PAYLOAD_PREFIX",
    )


def encode_account_frame(
    frame: PaperAccountFrame, *, max_frame_bytes: int, check: Callable[[], None]
) -> bytes:
    """Use the original canonical encoder per selected field/row, then bounded join.

    No whole FinancialCut, Saved.transition or combined over-budget frame is
    serialized. Each row is encoded with the single original scalar/JSON codec.
    This is a transport-byte limit, not a claim about Python peak memory.
    """
    if type(max_frame_bytes) is not int or max_frame_bytes <= 0:
        raise ValueError("PAPER_ACCOUNT_ORIGINAL_FRAME_BOUND_REQUIRED")
    arrays: dict[str, tuple[PaperBalanceView | PaperPositionView | PaperOrderView | PaperFillView | PaperResultView, ...]] = {
        "balances": frame.balances,
        "positions": frame.positions,
        "orders": frame.orders,
        "fills": frame.fills,
        "results": frame.results,
    }
    scalars = {
        "schema": frame.schema,
        "book": frame.book,
        "cut": asdict(frame.cut),
        "initialized": frame.initialized,
        "after_sequence": frame.after_sequence,
        "next_sequence": frame.next_sequence,
        "has_more": frame.has_more,
        "source_bytes": frame.source_bytes,
        "source_budget_basis": frame.source_budget_basis,
    }
    fields: list[bytes] = []
    size = 2

    def admit(piece: bytes) -> None:
        nonlocal size
        check()
        size += len(piece)
        if size > max_frame_bytes:
            raise PaperAccountReadLimitError("PAPER_ACCOUNT_FRAME_BYTES_EXCEEDED")

    for index, name in enumerate(sorted((*scalars, *arrays))):
        key = (b"," if index else b"") + canonical_bytes(name) + b":"
        admit(key)
        if name in arrays:
            admit(b"[]")
            parts: list[bytes] = []
            for row_index, row in enumerate(arrays[name]):
                check()
                part = (b"," if row_index else b"") + canonical_bytes(asdict(row))
                admit(part)
                parts.append(part)
            fields.append(key + b"[" + b"".join(parts) + b"]")
        else:
            value = canonical_bytes(scalars[name])
            admit(value)
            fields.append(key + value)
    check()
    result = b"{" + b"".join(fields) + b"}"
    if len(result) != size:
        raise ValueError("PAPER_ACCOUNT_FRAME_LENGTH_CHANGED")
    return result
