"""Bounded durable internal notifications, never replayed as exchange evidence.

A consumer commits idempotent work keyed by event_id before returning. A crash
before the subsequent cursor acknowledgement redelivers that same event.
"""

from collections.abc import Callable
from threading import Lock

from trader.store.repos.base import RepositoryConflictError
from trader.store.repos.events import MAX_CONSUMER_LENGTH, MAX_EVENT_BATCH, Outbox, OutboxEvent


class Bus:
    """One serial delivery lifetime for an explicit durable consumer identity."""

    def __init__(self, outbox: Outbox, consumer_id: str) -> None:
        if type(outbox) is not Outbox:
            raise ValueError("NATIVE_OUTBOX_REQUIRED")
        if (
            type(consumer_id) is not str
            or not consumer_id
            or len(consumer_id) > MAX_CONSUMER_LENGTH
        ):
            raise ValueError("OUTBOX_CONSUMER_ID_REQUIRED")
        self._outbox = outbox
        self._consumer_id = consumer_id
        self._delivering = Lock()

    def deliver(
        self, consume: Callable[[OutboxEvent], None], *, limit: int
    ) -> tuple[str, ...]:
        """Ack each successful event and propagate the first failure.

        New producer rows cannot extend this bounded call. Recursive and
        concurrent calls on this instance refuse; Store CAS remains authoritative
        across separate instances with the same consumer identity.
        """
        if type(limit) is not int or not 1 <= limit <= MAX_EVENT_BATCH:
            raise ValueError("OUTBOX_DELIVERY_BOUNDS_REQUIRED")
        if not callable(consume):
            raise TypeError("OUTBOX_CONSUMER_REQUIRED")
        if not self._delivering.acquire(blocking=False):
            raise RuntimeError("OUTBOX_DELIVERY_IN_PROGRESS")
        try:
            cursor = self._outbox.cursor(self._consumer_id)
            after, revision = (0, None) if cursor is None else cursor
            events = self._outbox.read(after=after, limit=limit)
            delivered = []
            for event in events:
                sequence, event_id = event.sequence, event.event_id
                if sequence != after + 1:
                    raise RepositoryConflictError("OUTBOX_DELIVERY_SEQUENCE_GAP")
                consume(event)
                after, revision = self._outbox.acknowledge(
                    self._consumer_id, through=sequence, expected_revision=revision
                )
                delivered.append(event_id)
            return tuple(delivered)
        finally:
            self._delivering.release()
