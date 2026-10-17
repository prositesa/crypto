from pathlib import Path

p = Path("src/trader_domain/order_book.py")
s = p.read_text(encoding="utf-8")


def rep(old, new):
    global s
    assert s.count(old) == 1, (s.count(old), old[:80])
    s = s.replace(old, new, 1)


# DepthSnapshot.fault()
rep(
    '''    def __post_init__(self) -> None:
        """Refuse a snapshot that no exchange would send."""
        if not _is_plain_int(self.last_update_id, 0, MAX_UPDATE_ID):
            raise ValueError(f"last_update_id must be an int from 0 to {MAX_UPDATE_ID}")
        for name, value in (("event_ms", self.event_ms), ("tx_ms", self.tx_ms)):
            if not _is_plain_int(value, 0, MAX_UPDATE_ID):
                raise ValueError(f"{name} must be a non-negative int")
        limit: object = self.requested_limit
        if limit is not None and not _is_plain_int(limit, 1, MAX_LEVELS_PER_SIDE):
            raise ValueError("requested_limit must be None or an int from 1 to the level bound")
        fault = _snapshot_levels_fault(self.bids, "bids", BookSide.BID) or (
            _snapshot_levels_fault(self.asks, "asks", BookSide.ASK)
        )
        if fault is not None:
            raise ValueError(fault)
        if self.requested_limit is not None and (
            len(self.bids) > self.requested_limit or len(self.asks) > self.requested_limit
        ):
            raise ValueError("a side holds more levels than the requested limit")
''',
    '''    def __post_init__(self) -> None:
        """Refuse a snapshot that no exchange would send."""
        fault = self.fault()
        if fault is not None:
            raise ValueError(fault)

    def fault(self) -> str | None:
        """The reason this snapshot is malformed, or None. Short, ASCII, no payload text.

        The constructor refuses a malformed snapshot with this text; ``LocalOrderBook`` asks again
        when it receives one, so an object built around the constructor (``object.__setattr__``)
        is refused as well (hand-off H2-F2: the "second line of defence").
        """
        if not _is_plain_int(self.last_update_id, 0, MAX_UPDATE_ID):
            return f"last_update_id must be an int from 0 to {MAX_UPDATE_ID}"
        for name, value in (("event_ms", self.event_ms), ("tx_ms", self.tx_ms)):
            if not _is_plain_int(value, 0, MAX_UPDATE_ID):
                return f"{name} must be a non-negative int"
        limit: object = self.requested_limit
        if limit is not None and not _is_plain_int(limit, 1, MAX_LEVELS_PER_SIDE):
            return "requested_limit must be None or an int from 1 to the level bound"
        fault = _snapshot_levels_fault(self.bids, "bids", BookSide.BID) or (
            _snapshot_levels_fault(self.asks, "asks", BookSide.ASK)
        )
        if fault is not None:
            return fault
        if self.requested_limit is not None and (
            len(self.bids) > self.requested_limit or len(self.asks) > self.requested_limit
        ):
            return "a side holds more levels than the requested limit"
        return None
''',
)

# _delta_fault: ask the event itself
rep(
    '''        if not isinstance(delta, DepthDelta):
            return "not a DepthDelta"
        if delta.symbol != self._symbol:
            return "event for another symbol"
        if not (_levels_usable(delta.bids) and _levels_usable(delta.asks)):
            return "event holds an unusable level"
        return None
''',
    '''        if not isinstance(delta, DepthDelta):
            return "not a DepthDelta"
        if delta.symbol != self._symbol:
            return "event for another symbol"
        # An event built around its constructor (``object.__setattr__``) can hold ids that no
        # exchange sends (``U > u``, ``pu >= U``): ask the event itself (hand-off H2-F2).
        malformed = delta.fault()
        if malformed is not None:
            return malformed
        if not (_levels_usable(delta.bids) and _levels_usable(delta.asks)):
            return "event holds an unusable level"
        return None
''',
)

rep(
    '''    if not isinstance(snapshot, DepthSnapshot):
        return "not a DepthSnapshot"
    if not (_levels_usable(snapshot.bids) and _levels_usable(snapshot.asks)):
        return "snapshot holds an unusable level"
    return None
''',
    '''    if not isinstance(snapshot, DepthSnapshot):
        return "not a DepthSnapshot"
    malformed = snapshot.fault()
    if malformed is not None:
        return malformed
    if not (_levels_usable(snapshot.bids) and _levels_usable(snapshot.asks)):
        return "snapshot holds an unusable level"
    return None
''',
)
p.write_text(s, encoding="utf-8", newline="\n")
