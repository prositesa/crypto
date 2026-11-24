"""Fit an explicitly captured Trade universe page to the existing native wire budget."""

from dataclasses import replace

from trader_domain import health_wire as wire
from trader_domain.canonical_json import canonical_bytes
from trader_domain.trade_display import TradeUniversePage


def _reply(request_id: str, page: TradeUniversePage) -> wire.TradeUniverseReply:
    return wire.TradeUniverseReply(v=1, request_id=request_id, verb="trade.universe", page=page)


def fit_trade_universe_reply(request_id: str, page: TradeUniversePage) -> wire.TradeUniverseReply:
    """Return the largest fitting captured prefix, preserving its revision and observation time.

    A partial page points to its last actual symbol. The Core caller encodes this
    explicit reply with the ordinary codec; the codec never truncates a model.
    """
    full = _reply(request_id, page)
    document = full.model_dump(mode="python")
    page_document = document["page"]
    rows_document = page_document["rows"]
    page_document["rows"] = ()
    page_document["next_after"] = None
    empty_bytes = len(canonical_bytes(document))
    if not page.rows and empty_bytes <= wire.MAX_FRAME_BYTES:
        return full
    row_bytes, best_count = 0, 0
    for count, row_document in enumerate(rows_document, 1):
        row_bytes += len(canonical_bytes(row_document))
        cursor = page.next_after if count == len(page.rows) else page.rows[count - 1].record.symbol
        # Empty metadata already includes [] and null; add row bytes/commas and the actual cursor.
        body_bytes = (
            empty_bytes + row_bytes + count - 1 + len(canonical_bytes(cursor)) - len(b"null")
        )
        if body_bytes <= wire.MAX_FRAME_BYTES:
            best_count = count
    if best_count == len(page.rows) and best_count:
        return full
    if not best_count:
        raise wire.WireError("frame size refused")
    rows = page.rows[:best_count]
    return _reply(request_id, replace(page, rows=rows, next_after=rows[-1].record.symbol))
