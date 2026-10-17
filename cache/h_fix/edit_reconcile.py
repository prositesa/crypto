import pathlib


def sub(path: str, old: str, new: str, count: int = 1) -> None:
    p = pathlib.Path(path)
    s = p.read_text(encoding="utf-8")
    assert s.count(old) == count, (path, old[:70], s.count(old))
    s = s.replace(old, new)
    p.write_bytes(s.encode("utf-8"))


P = "src/trader/marketdata/reconcile.py"
sub(
    P,
    """A REST failure is not a proof and is not hidden: the proofs simply age out after""",
    """Early proofs (decision D10: "silence beyond an adaptive timeout triggers a REST proof instead of a
verdict"; hardening finding H4-F1). Real-time book tops arrive in bursts, so a silence longer than
the limit of rule MD-11 is common on a healthy symbol, and a proof every 60 s left busy watched
symbols STALE most of the time. When the verdict publisher finds a REAL-TIME top silent beyond its
limit with no proof to cover it, it asks for an early read of the symbol's host (``ask_proof``);
the read comes at once or, at the latest, ``EARLY_PROOF_SPACING_NS`` after the previous read of
that host, never inside the wait a failure or a 429/418 imposed, and the top stays FRESH while it is
on its way (bounded by ``EARLY_PROOF_WAIT_NS``). One all-symbol read proves every symbol of the
host, so the cost is at most six extra reads a minute per host (weight 30 a minute each, 2.5
percent of the 1200 the pool allows this process). Throttled tops never ask: the regular proof
covers them (their limit is a minute or more).

A REST failure is not a proof and is not hidden: the proofs simply age out after""",
)
sub(
    P,
    """ROWS_PER_SYMBOL: Final = 2
\"\"\"Engineering bound, no document id: REST rows kept per symbol (the model uses the newest one that
is past its grace and no older than ``data.verify_max_age_s``).\"\"\"""",
    """ROWS_PER_SYMBOL: Final = 2
\"\"\"Engineering bound, no document id: the least number of REST rows kept per symbol (the model uses
the newest one that is past its grace and no older than ``data.verify_max_age_s``). The reconciler
keeps more when early proofs can come faster than the longer grace (``rows_for``).\"\"\"

EARLY_PROOF_SPACING_NS: Final = 10 * NS_PER_S
\"\"\"Engineering bound, no document id: an early read of a host comes at least this long after the
previous read of that host (at most six a minute, weight 5 each; hardening finding H4-F1).\"\"\"

EARLY_PROOF_WAIT_NS: Final = 2 * EARLY_PROOF_SPACING_NS
\"\"\"Engineering bound, no document id: how long an early proof may be on its way (the spacing, then
the read itself) before the silence it was asked for is STALE after all.\"\"\"""",
)
sub(
    P,
    """    passes: int = 0
    passes_failed: int = 0
    rows: int = 0""",
    """    passes: int = 0
    passes_failed: int = 0
    early_proofs_asked: int = 0
    early_proofs_refused: int = 0
    rows: int = 0""",
)
sub(
    P,
    """        self._resubscribe: Callable[[str], bool] | None = None
        self._ledger = ProofLedger()
        self._pending: list[tuple[int, int, _Followup]] = []
        self._sequence = 0
        self._next_at: dict[ContractVenue, int] = {}
        self._last_success: dict[ContractVenue, int] = {}""",
    """        self._resubscribe: Callable[[str], bool] | None = None
        self._ledger = ProofLedger(rows_for(settings))
        self._pending: list[tuple[int, int, _Followup]] = []
        self._sequence = 0
        self._next_at: dict[ContractVenue, int] = {}
        self._blocked_until: dict[ContractVenue, int] = {}
        self._last_attempt: dict[ContractVenue, int] = {}
        self._asked_at: dict[ContractVenue, int] = {}
        self._last_success: dict[ContractVenue, int] = {}""",
)
sub(
    P,
    """    def reset(self) -> None:
        \"\"\"Distrust every row (a resume, a clock step, an invalidation): read again at once.\"\"\"
        self._ledger.clear()
        self._pending.clear()
        self._last_success.clear()
        self._next_at.clear()""",
    """    def reset(self) -> None:
        \"\"\"Distrust every row (a resume, a clock step, an invalidation): read again at once.\"\"\"
        self._ledger.clear()
        self._pending.clear()
        self._last_success.clear()
        self._next_at.clear()
        self._asked_at.clear()

    def ask_proof(self, venue: ContractVenue, now_mono_ns: int) -> bool:
        \"\"\"An early proof of ``venue`` is wanted (a real-time top is silent with no proof).

        True while one is on its way: asked now (the read is due at once, or
        ``EARLY_PROOF_SPACING_NS`` after the previous read of the host), or asked earlier and not
        yet answered, for at most ``EARLY_PROOF_WAIT_NS``. False when none can come in time: the
        host has no listing yet, a failure or a 429/418 holds its reads back longer than the
        spacing, or the one asked for is overdue. The verdict publisher keeps the top FRESH only
        while this says True (hardening finding H4-F1).
        \"\"\"
        asked = self._asked_at.get(venue)
        if asked is not None:
            return now_mono_ns - asked <= EARLY_PROOF_WAIT_NS
        if not self._listings.listing(venue):
            return False
        last = self._last_attempt.get(venue)
        due = max(
            now_mono_ns,
            self._blocked_until.get(venue, 0),
            now_mono_ns if last is None else last + EARLY_PROOF_SPACING_NS,
        )
        if due - now_mono_ns > EARLY_PROOF_SPACING_NS:
            self._counters.early_proofs_refused += 1
            return False
        self._asked_at[venue] = now_mono_ns
        self._next_at[venue] = min(self._next_at.get(venue, due), due)
        self._counters.early_proofs_asked += 1
        return True""",
)
sub(
    P,
    """        epoch = self._store.epoch
        try:
            batch = await self._rest.fetch_book_tickers(venue)
        except MarketRestError as error:
            self._note_failure(venue, error)
            return False
        if self._store.epoch != epoch:
            self._counters.stale_epoch_batches += 1
            return False""",
    """        epoch = self._store.epoch
        started = self._clock.monotonic_ns()
        self._last_attempt[venue] = started
        try:
            batch = await self._rest.fetch_book_tickers(venue)
        except MarketRestError as error:
            self._answered(venue, started)
            self._note_failure(venue, error)
            return False
        self._answered(venue, started)
        if self._store.epoch != epoch:
            self._counters.stale_epoch_batches += 1
            return False""",
)
sub(
    P,
    """    def _note_failure(self, venue: ContractVenue, error: MarketRestError) -> None:""",
    """    def _answered(self, venue: ContractVenue, started: int) -> None:
        \"\"\"A read that began at ``started`` ended: it answers an early proof asked before it.\"\"\"
        asked = self._asked_at.get(venue)
        if asked is not None and asked <= started:
            del self._asked_at[venue]

    def _note_failure(self, venue: ContractVenue, error: MarketRestError) -> None:""",
)
sub(
    P,
    """            counters.throttled += 1
            for each in VENUES:  # one pool pays for both hosts
                self._next_at[each] = max(self._next_at.get(each, 0), now + wait)
        elif fault is MarketRestFault.REJECTED:
            self._next_at[venue] = now + self._settings.interval_ns
        else:
            self._next_at[venue] = now + FAILURE_RETRY_NS""",
    """            counters.throttled += 1
            for each in VENUES:  # one pool pays for both hosts
                self._next_at[each] = max(self._next_at.get(each, 0), now + wait)
                self._blocked_until[each] = self._next_at[each]  # an early proof waits too
        elif fault is MarketRestFault.REJECTED:
            self._next_at[venue] = now + self._settings.interval_ns
            self._blocked_until[venue] = self._next_at[venue]
        else:
            self._next_at[venue] = now + FAILURE_RETRY_NS
            self._blocked_until[venue] = self._next_at[venue]""",
)
# follow up: judge the scheduled row while it is still kept, not only when it is the newest
sub(
    P,
    """        looked = 0
        while self._pending and self._pending[0][0] <= now_mono_ns:
            _, _, item = heapq.heappop(self._pending)
            row = self._ledger.latest(item.symbol)
            snapshot = self._store.snapshot(item.symbol)
            if (
                row is None
                or snapshot is None
                or row.verified_at_mono_ns != item.verified_at_mono_ns
            ):
                continue  # replaced by a newer row (that one is judged), expired, or gone""",
    """        looked = 0
        while self._pending and self._pending[0][0] <= now_mono_ns:
            _, _, item = heapq.heappop(self._pending)
            row = next(
                (
                    kept
                    for kept in self._ledger.rows(item.symbol)
                    if kept.verified_at_mono_ns == item.verified_at_mono_ns
                ),
                None,
            )
            snapshot = self._store.snapshot(item.symbol)
            if row is None or snapshot is None:
                continue  # expired or gone
            # A newer row does not replace this one: with early proofs every 10 s and a throttled
            # grace of 30 s the newest row is never past its grace, and a stream that is really
            # behind would never be repaired (the local state now is judged against THIS row).""",
)
sub(
    P,
    """# ---------------------------------------------------------------------------------------------
# The reconciler
# ---------------------------------------------------------------------------------------------
""",
    """def rows_for(settings: ReconcileSettings) -> int:
    \"\"\"Rows kept per symbol: enough that one is past the longer grace while early proofs come
    every ``EARLY_PROOF_SPACING_NS`` (5 at the defaults: 30 s of grace, a read every 10 s).\"\"\"
    grace = max(settings.grace_ns, settings.grace_throttled_ns)
    return max(ROWS_PER_SYMBOL, -(-grace // EARLY_PROOF_SPACING_NS) + 2)


# ---------------------------------------------------------------------------------------------
# The reconciler
# ---------------------------------------------------------------------------------------------
""",
)
print("ok")
