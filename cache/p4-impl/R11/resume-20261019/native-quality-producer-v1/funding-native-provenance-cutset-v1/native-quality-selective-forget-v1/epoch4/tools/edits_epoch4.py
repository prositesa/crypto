"""Declared epoch-4 edits: (hunk, path, old, new), applied in order to the exact HEAD preimages.

Every byte that differs from a preimage is inside one of these hunks. The inverse proof applies
them backwards (new -> old, last first) and must reproduce the preimage bytes exactly.
"""

PUB = "src/trader/marketdata/publisher.py"
ADM = "src/trader/admin/ctl/market_source.py"
RSK = "src/trader/risk/market_source.py"
NEW_TEST = "tests/unit/ctl/test_native_quality_selective_forget.py"

EDITS: list[tuple[str, str, str, str]] = []


def edit(hunk: str, path: str, old: str, new: str) -> None:
    EDITS.append((hunk, path, old, new))


# --------------------------------------------------------------------------- publisher.py
edit(
    "PUB-1 import of the existing metadata type alias",
    PUB,
    "    MarketControlKind,\n    _NativeQualityUpdate,\n",
    "    MarketControlKind,\n    _NativeQualityOperations,\n    _NativeQualityUpdate,\n",
)
edit(
    "PUB-2 VerdictPublisher.__init__: private candidate slot",
    PUB,
    "        self._passes = 0\n        self._native_quality_candidate:",
    "        self._passes = 0\n"
    "        self._native_forget_candidate: tuple[object, ...] | None = None\n"
    "        self._native_quality_candidate:",
)
edit(
    "PUB-3 VerdictPublisher.forget: reader held before any callback",
    PUB,
    '        """Drop what is remembered about symbols that left the universe."""\n',
    '        """Drop what is remembered about symbols that left the universe."""\n'
    "        # Held before any Iterable callback: the same premise as _produce_native_quality.\n"
    "        native_reader = _READ_NATIVE_QUALITY_OPERATIONS\n",
)
edit(
    "PUB-4 VerdictPublisher.forget: offer after all original local work",
    PUB,
    "            self._seen = {key for key in self._seen if key[0] not in gone}\n",
    "            self._seen = {key for key in self._seen if key[0] not in gone}\n"
    "            # Only after all original local work succeeded; a refusal keeps history closed.\n"
    "            _offer_native_forget(self, source_operation, tuple(gone), native_reader)\n",
)
edit(
    "PUB-5 new module tail: offer helper and held C descriptors",
    PUB,
    "    return NativeQualityPassPublication(time, rows, global_verdict), "
    "_copy_native_history(after)\n",
    "    return NativeQualityPassPublication(time, rows, global_verdict), "
    "_copy_native_history(after)\n"
    '''

def _offer_native_forget(
    publisher: VerdictPublisher,
    invocation: _ProducerInvocation,
    gone: tuple[str, ...],
    reader: Callable[[], _NativeQualityOperations],
) -> None:
    """Offer one original forget to the bound native completion, never to a current alias.

    The bound original lease validates the retained completion pointer before that same local
    pointer is called; nothing is looked up again after the validation. Any refusal leaves the
    native continuation closed exactly as the original forget did.
    """
    try:
        kind, _run, _validate, lease_of = reader()
    except NativeQualityUnavailableError:
        return
    if not _forget_descriptors_held():
        return
    operations = _FORGET_INV_OPERATIONS.__get__(invocation, _ProducerInvocation)
    if type(operations) is not _SourceOperations:
        return
    raw = _FORGET_OPERATION_DICT.__get__(operations, _SourceOperations)
    own = _FORGET_PUBLISHER_DICT.__get__(publisher, VerdictPublisher)
    if any(type(key) is not str for key in (*raw, *own)) or type(raw.get("_sink")) is not kind:
        return
    sink = raw["_sink"]
    handler = vars(kind).get("_complete_native_forget")
    candidate = (invocation, gone, handler)
    own["_native_forget_candidate"] = candidate
    try:
        lease = lease_of(sink, invocation, None, candidate)
        if lease is not None and lease[0]():
            handler(sink, invocation, gone)
    finally:
        if (
            all(type(key) is str for key in own)
            and own.get("_native_forget_candidate") is candidate
        ):
            own["_native_forget_candidate"] = None


def _forget_descriptors_held() -> bool:
    """The held C descriptors are still the defining classes' own; no donated getter runs."""
    return bool(
        vars(_ProducerInvocation).get("operations") is _FORGET_INV_OPERATIONS
        and vars(_SourceOperations).get("__dict__") is _FORGET_OPERATION_DICT
        and vars(VerdictPublisher).get("__dict__") is _FORGET_PUBLISHER_DICT
    )


# Native C descriptors held after the defining classes, before any owner or callback exists.
_FORGET_INV_OPERATIONS = vars(_ProducerInvocation)["operations"]
_FORGET_OPERATION_DICT = vars(_SourceOperations)["__dict__"]
_FORGET_PUBLISHER_DICT = vars(VerdictPublisher)["__dict__"]
''',
)

# ------------------------------------------------------------------- admin market_source.py
edit(
    "ADM-1 BinanceMarketSource._source_begin: name the closing original forget",
    ADM,
    "                native_history_block=invocation.callsite\n"
    '                in {"VerdictPublisher.reset", "VerdictPublisher.forget"},\n'
    "            )\n",
    "                native_history_block=invocation.callsite\n"
    '                in {"VerdictPublisher.reset", "VerdictPublisher.forget"},\n'
    "                native_forget=invocation\n"
    '                if invocation.callsite == "VerdictPublisher.forget"\n'
    "                else None,\n"
    "            )\n",
)
edit(
    "ADM-2 BinanceMarketSource._source_abort: only the same forget clears its pending record",
    ADM,
    "        kind = self._controls.get(id(invocation)) or MarketControlKind.SOURCE_REPLACED\n"
    "        self._controller._close(self, invocation.family, invocation.key, kind)  "
    "# noqa: SLF001 - fixed native producer/controller private protocol\n",
    "        kind = self._controls.get(id(invocation)) or MarketControlKind.SOURCE_REPLACED\n"
    "        # Only the same original forget may clear its own pending predecessor record.\n"
    '        forget = invocation if invocation.callsite == "VerdictPublisher.forget" else None\n'
    "        self._controller._close(  "
    "# noqa: SLF001 - fixed native producer/controller private protocol\n"
    "            self,\n"
    "            invocation.family,\n"
    "            invocation.key,\n"
    "            kind,\n"
    "            native_history_block=forget is not None,\n"
    "            native_forget_abort=forget,\n"
    "        )\n",
)
edit(
    "ADM-3 new BinanceMarketSource._complete_native_forget",
    ADM,
    "    def _complete_native_quality(\n",
    '''    def _complete_native_forget(
        self, invocation: _ProducerInvocation, gone: tuple[str, ...]
    ) -> MarketSourcePublishStatus:
        """Consume one original forget once; an unavailable native capture only stales it."""
        try:
            # Never another scope's lease: its abort would close a foreign invocation.
            lease = _NQ_LEASE(self, invocation) if _nq_forget_scope(invocation) else None
        except NativeQualityUnavailableError:
            lease = None
        if lease is None or not lease[_NQ_L_CURRENT]():
            return MarketSourcePublishStatus.STALE
        try:
            result, final = _nq_forget_attempt(self, invocation, gone, lease)
        except NativeQualityUnavailableError:
            result, final = MarketSourcePublishStatus.STALE, None
        except BaseException:
            lease[_NQ_L_ABORT]()
            raise
        if result is MarketSourcePublishStatus.PUBLISHED and final is not None:
            # Root/history already won: later slot cleanup cannot undo that fact.
            final[_NQ_L_SUCCESS]()
        else:
            lease[_NQ_L_ABORT]()
        return result

    def _complete_native_quality(
''',
)
edit(
    "ADM-4 new held forget metadata after _NQ_ENTRY",
    ADM,
    "_NQ_ENTRY = VerdictPublisher._produce_native_quality  "
    "# noqa: SLF001 - fixed native capture or detached mathematical scratch\n",
    "_NQ_ENTRY = VerdictPublisher._produce_native_quality  "
    "# noqa: SLF001 - fixed native capture or detached mathematical scratch\n"
    '''_NQ_FORGET = vars(BinanceMarketSource)["_complete_native_forget"]
_NQ_FORGET_PUBLISH: Callable[..., MarketSourcePublishStatus] = vars(OwnedMarketController)[
    "_publish_native_forget"
]
_NQ_PUBLISHER_DICT = vars(VerdictPublisher)["__dict__"]
_NQ_FORGET_CANDIDATE: Final = 3  # publisher candidate: invocation, symbols, completion
_NQ_FORGET_EXPANDED: Final = 4  # the same candidate plus the genuine present snapshot symbols
''',
)
edit(
    "ADM-5 _NQ_METHODS: the new original completion",
    ADM,
    '                "_complete_native_quality",\n'
    '                "_validate_native_quality_update",\n',
    '                "_complete_native_quality",\n'
    '                "_complete_native_forget",\n'
    '                "_validate_native_quality_update",\n',
)
edit(
    "ADM-6 _NQ_METHODS: the original publisher forget",
    ADM,
    '                "_produce_native_quality",\n                "_show",\n',
    '                "_produce_native_quality",\n                "forget",\n                "_show",\n',
)
edit(
    "ADM-7 new forget lease functions and the bound lease rebinding",
    ADM,
    "\n\n_NQ_LEASE = _nq_checked_lease\n",
    '''

def _nq_symbol_tuple(value: object) -> bool:
    return type(value) is tuple and all(type(item) is str for item in value)


def _nq_forget_scope(invocation: object) -> bool:
    """Route only the fixed original forget callsite to its own lease, never by a live method."""
    if type(invocation) is not _ProducerInvocation:
        return False
    callsite = _nq_values(invocation, _ProducerInvocation)["callsite"]
    return type(callsite) is str and callsite == "VerdictPublisher.forget"


def _nq_forget_owned(
    source: "BinanceMarketSource",
    publisher: object,
    own: dict[str, Any],
    fields: dict[str, Any],
    raw: dict[str, Any],
) -> bool:
    return bool(
        raw["_sink"] is source
        and raw["_owner"] is publisher
        and fields["owner"] is publisher
        and fields["operations"] is own.get("_source_operations")
    )


def _nq_forget_header(fields: dict[str, Any]) -> bool:
    key, callsite = fields["key"], fields["callsite"]
    return bool(
        fields["family"] is _SourceFamily.QUALITY
        and type(key) is tuple
        and all(type(part) is str for part in key)
        and key == ("PASS",)
        and type(callsite) is str
        and callsite == "VerdictPublisher.forget"
        and type(fields["revision"]) is int
    )


def _nq_forget_candidate(
    candidate: object,
    invocation: _ProducerInvocation,
    original: object,
    completed: _ProducerCompletion | None,
    updates: object,
) -> bool:
    """The exact publisher candidate; a completion also binds its genuine present symbols."""
    if type(candidate) is not tuple:
        return False
    if (
        len(candidate) not in {_NQ_FORGET_CANDIDATE, _NQ_FORGET_EXPANDED}
        or candidate[0] is not invocation
        or candidate[2] is not original
        or not _nq_symbol_tuple(candidate[1])
    ):
        return False
    if completed is None:
        return updates is None or updates is candidate
    return bool(
        len(candidate) == _NQ_FORGET_EXPANDED
        and _nq_symbol_tuple(candidate[3])
        and type(updates) is tuple
        and len(updates) == _NATIVE_PAIR
        and updates[0] is candidate[1]
        and updates[1] is candidate[3]
        and type(completed) is _ProducerCompletion
    )


def _nq_forget_abort_action(
    source: "BinanceMarketSource",
    raw: dict[str, Any],
    slots: dict[Any, Any],
    invocation: _ProducerInvocation,
    slot: _ProducerSlot,
    root_current: Callable[[], bool],
) -> Callable[[], None]:
    inv, put_inv = _nq_readers(_ProducerInvocation), _nq_writers(_ProducerInvocation)
    cell, put_cell = _nq_readers(_ProducerSlot), _nq_writers(_ProducerSlot)
    complete = _nq_readers(_ProducerCompletion)
    controller = _nq_values(source, BinanceMarketSource)["_controller"]

    def abort() -> None:
        if (
            inv["ended"](invocation, _ProducerInvocation) is True
            or inv["aborted"](invocation, _ProducerInvocation) is True
        ):
            return
        put_inv["aborted"](invocation, True)  # noqa: FBT003 - fixed held C descriptor __set__ signature
        if _nq_cleanup_fields(raw, slots):
            put_cell["closed"](slot, True)  # noqa: FBT003 - fixed held C descriptor __set__ signature
            pending = cell["pending"](slot, _ProducerSlot)
            if (
                type(pending) is _ProducerCompletion
                and complete["invocation"](pending, _ProducerCompletion) is invocation
            ):
                put_cell["pending"](slot, None)
        if not root_current():
            return
        # Only a still-matching pending record is cleared; a newer history is never erased.
        _NQ_CONTROLLER_CLOSE(
            controller,
            source,
            _SourceFamily.QUALITY,
            ("PASS",),
            MarketControlKind.QUALITY_CLOSED,
            native_history_block=True,
            native_forget_abort=invocation,
        )

    return abort


def _nq_forget_lease(
    source: "BinanceMarketSource",
    invocation: _ProducerInvocation,
    completed: _ProducerCompletion | None,
    updates: object,
    forget_original: object,
) -> _NativeOperationLease | None:
    """The original forget lease: exact candidate, slot header and one empty claimed completion."""
    if any(vars(kind).get(name) is not method for kind, name, method in _NQ_METHODS):
        return None
    source_values = _nq_values(source, BinanceMarketSource)
    publisher = _nq_values(source_values["_hub"], MarketHub)["_publisher"]
    own = _nq_values(publisher, VerdictPublisher)
    fields = _nq_values(invocation, _ProducerInvocation)
    operations = fields["operations"]
    raw = _nq_operation_data(operations)
    candidate = own.get("_native_forget_candidate")
    if (
        raw is None
        or not _nq_forget_owned(source, publisher, own, fields, raw)
        or not _nq_forget_header(fields)
        or not _nq_forget_candidate(candidate, invocation, forget_original, completed, updates)
    ):
        return None
    completion_updates = (
        None if completed is None else _nq_values(completed, _ProducerCompletion)["updates"]
    )
    if completed is not None and (type(completion_updates) is not tuple or completion_updates):
        return None
    context = _nq_root_context(source, operations)
    slots = _nq_scope_slots(raw["_slots"])
    slot = None if slots is None else slots.get((_SourceFamily.QUALITY, ("PASS",)))
    if context is None or slots is None or type(slot) is not _ProducerSlot:
        return None
    _nq_values(slot, _ProducerSlot)
    current_header = _nq_current_predicate(
        operations, raw, slots, invocation, slot, fields["revision"], context[2]
    )
    storage = _NQ_PUBLISHER_DICT.__get__(publisher, VerdictPublisher)
    publisher_shape = _nq_descriptors(VerdictPublisher)
    cell, complete = _nq_readers(_ProducerSlot), _nq_readers(_ProducerCompletion)
    complete_shape = _nq_descriptors(_ProducerCompletion)

    def current() -> bool:
        return bool(
            current_header()
            and _nq_descriptors_current(publisher_shape)
            and all(vars(kind).get(name) is method for kind, name, method in _NQ_METHODS)
            and _NQ_PUBLISHER_DICT.__get__(publisher, VerdictPublisher) is storage
            and all(type(key) is str for key in storage)
            and storage.get("_native_forget_candidate") is candidate
        )

    def claimed() -> bool:
        return bool(
            completed is not None
            and current()
            and _nq_descriptors_current(complete_shape)
            and cell["pending"](slot, _ProducerSlot) is completed
            and complete["invocation"](completed, _ProducerCompletion) is invocation
            and complete["updates"](completed, _ProducerCompletion) is completion_updates
            and complete["claimed"](completed, _ProducerCompletion) is True
        )

    return (
        current,
        claimed,
        _nq_forget_abort_action(source, raw, slots, invocation, slot, context[2]),
        _nq_end_action(raw, slots, invocation, slot),
        _nq_discard_action(slot, completed),
        _nq_success_action(slot),
        context[0],
        context[1],
    )


def _nq_forget_attempt(
    source: "BinanceMarketSource",
    invocation: _ProducerInvocation,
    gone: tuple[str, ...],
    lease: _NativeOperationLease,
) -> tuple[MarketSourcePublishStatus, _NativeOperationLease | None]:
    """Capture genuine raw snapshots, then publish under the expanded original candidate only."""
    own = _nq_values(source, BinanceMarketSource)
    raw = _NQ_CAPTURE(source)
    if not lease[_NQ_L_CURRENT]():
        return MarketSourcePublishStatus.STALE, None
    present = tuple(row.snapshot.record.symbol for row in raw.symbols)
    publisher = _nq_values(own["_hub"], MarketHub)["_publisher"]
    storage = _NQ_PUBLISHER_DICT.__get__(publisher, VerdictPublisher)
    candidate = storage.get("_native_forget_candidate")
    if (
        type(candidate) is not tuple
        or len(candidate) != _NQ_FORGET_CANDIDATE
        or candidate[1] is not gone
    ):
        return MarketSourcePublishStatus.STALE, None
    # Captured by this original completion, never supplied by a caller or a DTO.
    expanded = (*candidate, present)
    storage["_native_forget_candidate"] = expanded
    try:
        return _nq_forget_publish(source, own, invocation, gone, present)
    finally:
        if (
            all(type(key) is str for key in storage)
            and storage.get("_native_forget_candidate") is expanded
        ):
            storage["_native_forget_candidate"] = candidate


def _nq_forget_publish(
    source: "BinanceMarketSource",
    own: dict[str, Any],
    invocation: _ProducerInvocation,
    gone: tuple[str, ...],
    present: tuple[str, ...],
) -> tuple[MarketSourcePublishStatus, _NativeOperationLease | None]:
    """Stage and claim one empty completion; the controller owns the Root CAS."""
    fields = _nq_values(invocation, _ProducerInvocation)
    operations = fields["operations"]
    if _NQ_STAGE(operations, invocation, ()) is None:
        return MarketSourcePublishStatus.STALE, None
    # No callback occurs between the original stage and claim.
    completed = _NQ_CLAIM(operations, _SourceFamily.QUALITY, ("PASS",))
    if completed is None:
        return MarketSourcePublishStatus.STALE, None
    final = _NQ_LEASE(source, invocation, completed, (gone, present))
    if final is None or not final[_NQ_L_CLAIMED]():
        return MarketSourcePublishStatus.STALE, None
    result = _NQ_FORGET_PUBLISH(
        own["_controller"], source, fields["expected_root"], completed, gone, present
    )
    return result, final


def _make_forget_checked_lease(
    original_forget: object,
) -> Callable[..., _NativeOperationLease | None]:
    """Retain the defining forget completion in the bound lease cell, never in an argument.

    Every other invocation reaches the unchanged original checked lease.
    """

    def checked(
        source: "BinanceMarketSource",
        invocation: _ProducerInvocation,
        completed: _ProducerCompletion | None = None,
        updates: object = None,
    ) -> _NativeOperationLease | None:
        try:
            forget = _nq_forget_scope(invocation)
        except NativeQualityUnavailableError:
            return None
        if not forget:
            return _nq_checked_lease(source, invocation, completed, updates)
        try:
            return _nq_forget_lease(source, invocation, completed, updates, original_forget)
        except NativeQualityUnavailableError:
            return None

    return checked


_NQ_LEASE = _make_forget_checked_lease(_NQ_FORGET)
''',
)

# --------------------------------------------------------------------- risk market_source.py
edit(
    "RSK-1 private pending record and the optional state field",
    RSK,
    "@dataclass(frozen=True, slots=True)\n"
    "class _NativeQualityState:\n"
    "    last_winner: _AcceptedNativeQuality | None\n"
    "    continuation: _NativeQualityHistory | None\n",
    '''@dataclass(frozen=True, slots=True)
class _PendingNativeForget:
    """One original forget invocation and the continuation it closed; never public state."""

    invocation: _ProducerInvocation
    predecessor: _NativeQualityHistory


@dataclass(frozen=True, slots=True)
class _NativeQualityState:
    last_winner: _AcceptedNativeQuality | None
    continuation: _NativeQualityHistory | None
    pending_forget: _PendingNativeForget | None = None
''',
)
edit(
    "RSK-2 new module helpers before OwnedMarketController",
    RSK,
    "\n\nclass OwnedMarketController:\n",
    '''

def _closed_native(
    native: _NativeQualityState,
    forget: _ProducerInvocation | None,
    abort: _ProducerInvocation | None,
) -> _NativeQualityState:
    """Close the continuation; only the same original forget may later restore its predecessor."""
    if abort is not None:
        pending = native.pending_forget
        # An obsolete control can neither erase a newer accepted history nor revive an old one.
        if type(pending) is _PendingNativeForget and pending.invocation is abort:
            return _NativeQualityState(native.last_winner, None)
        return native
    if forget is not None and native.continuation is not None:
        return _NativeQualityState(
            native.last_winner, None, _PendingNativeForget(forget, native.continuation)
        )
    return _NativeQualityState(native.last_winner, None)


def _forgotten_history(
    before: _NativeQualityHistory, gone: tuple[str, ...], present: tuple[str, ...]
) -> _NativeQualityHistory | None:
    """Only requested predecessor symbols absent from genuine raw snapshots leave the history.

    Global, link, resume and backward-step history is preserved. A requested predecessor symbol
    that is still present refuses the whole request instead of promoting any history.
    """
    if (
        type(gone) is not tuple
        or type(present) is not tuple
        or any(type(value) is not str for value in (*gone, *present))
    ):
        return None
    removed = frozenset(symbol for symbol in gone if symbol in before.symbols)
    if removed.intersection(present):
        return None
    if not removed:
        # Unknown or no-op requests restore the exact predecessor identity.
        return before
    copied = _copy_native_history(before)
    return _NativeQualityHistory(
        tuple(row for row in copied.tracks if row[0] not in removed),
        tuple(row for row in copied.seen if row[0] not in removed),
        copied.backward_steps,
        copied.resume_epoch,
        copied.resume_since_ns,
        tuple(symbol for symbol in copied.symbols if symbol not in removed),
    )


class OwnedMarketController:
''',
)
edit(
    "RSK-3 OwnedMarketController._close: two keyword-only native controls",
    RSK,
    '        native_history_block: bool = False,\n    ) -> "_Root":\n',
    "        native_history_block: bool = False,\n"
    "        native_forget: _ProducerInvocation | None = None,\n"
    "        native_forget_abort: _ProducerInvocation | None = None,\n"
    '    ) -> "_Root":\n',
)
edit(
    "RSK-4 OwnedMarketController._close: delegated native closure",
    RSK,
    "                native = _NativeQualityState(native.last_winner, None)\n",
    "                native = _closed_native(native, native_forget, native_forget_abort)\n",
)
edit(
    "RSK-5 new OwnedMarketController._publish_native_forget",
    RSK,
    "    def _publish_native(\n",
    '''    def _publish_native_forget(
        self,
        owner: object,
        expected_root: object,
        completed: _ProducerCompletion,
        gone: tuple[str, ...],
        present: tuple[str, ...],
    ) -> MarketSourcePublishStatus:
        """Consume one original successful forget; the historical winner is never changed."""
        from trader.risk.memory_store import _Root  # noqa: PLC0415 - same-root type cycle

        if (
            owner is not self._owner
            or self._owner is None
            or type(expected_root) is not _Root
            or type(completed) is not _ProducerCompletion
        ):
            return MarketSourcePublishStatus.STALE
        invocation = completed.invocation
        native_metadata = _READ_NATIVE_QUALITY_OPERATIONS()
        lease = _native_completion_lease(
            owner, invocation, completed, (gone, present), native_metadata
        )
        if lease is None or not lease[1]() or invocation.expected_root is not expected_root:
            return MarketSourcePublishStatus.STALE
        market = expected_root.market
        native = None if market is None else market.native_quality
        pending = None if native is None else native.pending_forget
        if (
            market is None
            or native is None
            or native.continuation is not None
            or type(pending) is not _PendingNativeForget
            or pending.invocation is not invocation
            or _market_blocked(market, _SourceFamily.QUALITY, ("*",))
        ):
            return MarketSourcePublishStatus.STALE
        history = _forgotten_history(pending.predecessor, gone, present)
        if history is None:
            return MarketSourcePublishStatus.STALE
        candidate = _Root(
            expected_root.head,
            expected_root.books,
            expected_root.receipts,
            expected_root.contexts,
            expected_root.records,
            expected_root.clock,
            _OwnedMarket(
                object(),
                market.observations,
                market.fences,
                _NativeQualityState(native.last_winner, history),
            ),
        )
        # The same original lease rechecks candidate, slot and header under the Root CAS.
        result = _store_native_candidate(lease, expected_root, candidate, (True, lease[1]))
        _discard_native_attempt(lease)
        return result

    def _publish_native(
''',
)
