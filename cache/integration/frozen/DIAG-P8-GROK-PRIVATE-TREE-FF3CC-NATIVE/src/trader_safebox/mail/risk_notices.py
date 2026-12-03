"""Durable per-venue total-loss notices through the existing safe-box outbox."""

from trader_safebox.ledger import Ledger
from trader_safebox.mail.budget import URGENT_REPEAT_NS
from trader_safebox.mail.queue import Outbox
from trader_safebox.mail.templates import checked_fields, condition_key
from trader_safebox.vault.clock import Clock
from trader_safebox.wire import Venue


def queue_total_loss_notice(
    ledger: Ledger,
    outbox: Outbox,
    clock: Clock,
    *,
    venue: Venue,
    generation: int,
) -> bool:
    """Queue now and every approved six hours for this durable stop generation.

    The caller supplies an actually active, committed total-loss stop. A new
    generation comes from its durable venue-switch record, never from a tick,
    process start or the global GO LIVE record. Queuing and the due check share
    one existing Ledger transaction, so restart/concurrent ticks cannot duplicate it.
    """
    venue_value: object = venue
    generation_value: object = generation
    if not isinstance(venue_value, Venue) or type(generation_value) is not int or generation <= 0:
        raise ValueError("a total-loss notice requires its venue and durable stop generation")
    template = outbox.templates.get("VENUE_TOTAL_LOSS")
    fields = {"venue": venue.value, "generation": generation}
    condition = condition_key(template, checked_fields(template, fields))
    now_ns = clock.now_utc_ns()
    with ledger.atomic() as tx:
        rows = tx.execute(
            "SELECT MAX(queued_ns) FROM outbox WHERE template_id = ? AND condition = ?",
            (template.template_id, condition),
        )
        previous = rows[0][0]
        if previous is not None and now_ns - int(str(previous)) < URGENT_REPEAT_NS:
            return False
        outbox.queue(tx, template.template_id, fields)
    return True
