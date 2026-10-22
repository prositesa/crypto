import ast, difflib, hashlib, json
from pathlib import Path
BASE=Path(r'C:/Users/NSDAA/CRYPTO/.cache/p4-impl/R11/resume-20261019/native-quality-producer-v1/funding-native-provenance-cutset-v1/native-quality-selective-forget-v1')
def load(rel):return (BASE/'preimages'/rel).read_text(encoding='utf-8')
def replace_once(text,old,new):
 assert text.count(old)==1, (old[:80],text.count(old))
 return text.replace(old,new)
def save(rel,text):
 p=BASE/'source'/rel;p.parent.mkdir(parents=True,exist_ok=True);p.write_text(text,encoding='utf-8',newline='\n');ast.parse(text)
 return hashlib.sha256(p.read_bytes()).hexdigest()
riskrel='src/trader/risk/market_source.py';risk=load(riskrel)
risk=replace_once(risk,'    continuation: _NativeQualityHistory | None\n','    continuation: _NativeQualityHistory | None\n    pending_forget: tuple[_ProducerInvocation, _NativeQualityHistory] | None = None\n')
risk=replace_once(risk,'        native_history_block: bool = False,\n','        native_history_block: bool = False,\n        native_forget: _ProducerInvocation | None = None,\n')
risk=replace_once(risk,'            if native_history_block and native is not None:\n                native = _NativeQualityState(native.last_winner, None)\n','''            if native_history_block and native is not None:
                pending = None
                if native_forget is not None and native.continuation is not None:
                    pending = (native_forget, native.continuation)
                native = _NativeQualityState(native.last_winner, None, pending)
''')
insert='''    def _publish_native_forget(
        self,
        owner: object,
        expected_root: object,
        completed: _ProducerCompletion,
        gone: tuple[str, ...],
        present: tuple[str, ...],
    ) -> MarketSourcePublishStatus:
        """Consume original successful forget; retain the historical winner unchanged."""
        from trader.risk.memory_store import _Root  # noqa: PLC0415 - same-root type cycle

        if owner is not self._owner or self._owner is None or type(expected_root) is not _Root:
            return MarketSourcePublishStatus.STALE
        if type(completed) is not _ProducerCompletion:
            return MarketSourcePublishStatus.STALE
        invocation = completed.invocation
        metadata = _READ_NATIVE_QUALITY_OPERATIONS()
        lease = _native_completion_lease(owner, invocation, completed, completed.updates, metadata)
        if lease is None or not lease[1]() or invocation.expected_root is not expected_root:
            return MarketSourcePublishStatus.STALE
        market = expected_root.market
        native = None if market is None else market.native_quality
        pending = None if native is None else native.pending_forget
        if (
            market is None or native is None or native.continuation is not None
            or type(pending) is not tuple or len(pending) != 2
            or pending[0] is not invocation
            or type(gone) is not tuple or type(present) is not tuple
            or any(type(value) is not str for value in (*gone, *present))
            or _market_blocked(market, _SourceFamily.QUALITY, ("*",))
        ):
            return MarketSourcePublishStatus.STALE
        before = pending[1]
        # Unknown/no-op requests preserve the original continuation identity.
        removed = frozenset(symbol for symbol in gone if symbol in before.symbols)
        if removed.intersection(present):
            return MarketSourcePublishStatus.STALE
        history = before
        if removed:
            copied = _copy_native_history(before)
            history = _NativeQualityHistory(
                tuple(row for row in copied.tracks if row[0] not in removed),
                tuple(row for row in copied.seen if row[0] not in removed),
                copied.backward_steps, copied.resume_epoch, copied.resume_since_ns,
                tuple(symbol for symbol in copied.symbols if symbol not in removed),
            )
        candidate = _Root(
            expected_root.head, expected_root.books, expected_root.receipts,
            expected_root.contexts, expected_root.records, expected_root.clock,
            _OwnedMarket(object(), market.observations, market.fences,
                         _NativeQualityState(native.last_winner, history)),
        )
        # The same original lease rechecks candidate/slot/header under the Root CAS.
        result = _store_native_candidate(lease, expected_root, candidate, (True, lease[1]))
        _discard_native_attempt(lease)
        return result


'''
risk=replace_once(risk,'    def _publish_native(\n',insert+'    def _publish_native(\n')

pubrel='src/trader/marketdata/publisher.py';pub=load(pubrel)
pub=replace_once(pub,'    MarketControlKind,\n','    MarketControlKind,\n    MarketSourcePublishStatus,\n')
pub=replace_once(pub,'        self._passes = 0\n','        self._passes = 0\n        self._native_forget_candidate: tuple[object, ...] | None = None\n')
pub=replace_once(pub,'            self._seen = {key for key in self._seen if key[0] not in gone}\n','''            self._seen = {key for key in self._seen if key[0] not in gone}
            # Only after all original local work succeeded. The bound lease is
            # the witness for the retained dispatch pointer, never current aliases.
            try:
                native = _READ_NATIVE_QUALITY_OPERATIONS()
            except NativeQualityUnavailableError:
                native = None
            if (
                native is not None
                and vars(_ProducerInvocation).get("operations") is _FORGET_INV_OPERATIONS
                and vars(_SourceOperations).get("__dict__") is _FORGET_OPERATION_DICT
                and vars(VerdictPublisher).get("__dict__") is _FORGET_PUBLISHER_DICT
            ):
                operations = _FORGET_INV_OPERATIONS.__get__(source_operation, _ProducerInvocation)
                if type(operations) is _SourceOperations:
                    raw = _FORGET_OPERATION_DICT.__get__(operations, _SourceOperations)
                    if type(raw) is dict and all(type(key) is str for key in raw):
                        sink = raw.get("_sink")
                        if type(sink) is native[0]:
                            handler = vars(native[0]).get("_complete_native_forget")
                            own = _FORGET_PUBLISHER_DICT.__get__(self, VerdictPublisher)
                            candidate = (source_operation, tuple(gone), handler)
                            own["_native_forget_candidate"] = candidate
                            try:
                                lease = native[3](sink, source_operation, None, candidate)
                                if lease is not None and lease[0]():
                                    dispatch = cast(
                                        "Callable[[object, _ProducerInvocation, tuple[str, ...]], MarketSourcePublishStatus]",
                                        handler,
                                    )
                                    dispatch(sink, source_operation, candidate[1])
                            finally:
                                if own.get("_native_forget_candidate") is candidate:
                                    own["_native_forget_candidate"] = None
''')
# Native C descriptors are retained after the defining class, before any owner exists.
pub+='''\n\n_FORGET_INV_OPERATIONS = vars(_ProducerInvocation)["operations"]
_FORGET_OPERATION_DICT = vars(_SourceOperations)["__dict__"]
_FORGET_PUBLISHER_DICT = vars(VerdictPublisher)["__dict__"]
'''

adminrel='src/trader/admin/ctl/market_source.py';admin=load(adminrel)
admin=replace_once(admin,'                in {"VerdictPublisher.reset", "VerdictPublisher.forget"},\n','''                in {"VerdictPublisher.reset", "VerdictPublisher.forget"},
                native_forget=invocation if invocation.callsite == "VerdictPublisher.forget" else None,
''')
admin=replace_once(admin,'        self._controller._close(self, invocation.family, invocation.key, kind)  # noqa: SLF001 - fixed native producer/controller private protocol\n','''        self._controller._close(  # noqa: SLF001 - fixed native producer/controller private protocol
            self, invocation.family, invocation.key, kind,
            native_history_block=invocation.callsite == "VerdictPublisher.forget",
        )
''')
method='''    def _complete_native_forget(
        self, invocation: _ProducerInvocation, gone: tuple[str, ...]
    ) -> MarketSourcePublishStatus:
        lease = _NQ_LEASE(self, invocation)
        if lease is None or not lease[_NQ_L_CURRENT]():
            return MarketSourcePublishStatus.STALE
        own = _nq_values(self, BinanceMarketSource)
        raw = _NQ_CAPTURE(self)
        present = tuple(row.snapshot.record.symbol for row in raw.symbols)
        publisher = _nq_values(own["_hub"], MarketHub)["_publisher"]
        candidate = _nq_values(publisher, VerdictPublisher).get("_native_forget_candidate")
        if type(candidate) is not tuple or candidate[1] is not gone:
            return MarketSourcePublishStatus.STALE
        # Captured by this original function, not supplied by caller/DTO.
        expanded = (*candidate, present)
        storage = _NQ_PUBLISHER_DICT.__get__(publisher, VerdictPublisher)
        storage["_native_forget_candidate"] = expanded
        operations = _nq_values(invocation, _ProducerInvocation)["operations"]
        try:
            if _NQ_STAGE(operations, invocation, ()) is None:
                return MarketSourcePublishStatus.STALE
            completed = _NQ_CLAIM(operations, _SourceFamily.QUALITY, ("PASS",))
            if completed is None:
                return MarketSourcePublishStatus.STALE
            final = _NQ_LEASE(self, invocation, completed, ())
            if final is None or not final[_NQ_L_CLAIMED]():
                return MarketSourcePublishStatus.STALE
            result = _NQ_FORGET_PUBLISH(
                own["_controller"], self,
                _nq_values(invocation, _ProducerInvocation)["expected_root"],
                completed, gone, present,
            )
            if result is MarketSourcePublishStatus.PUBLISHED:
                final[_NQ_L_SUCCESS]()
            else:
                final[_NQ_L_ABORT]()
            return result
        except BaseException:
            lease[_NQ_L_ABORT]()
            raise
        finally:
            if storage.get("_native_forget_candidate") is expanded:
                storage["_native_forget_candidate"] = candidate

'''
admin=replace_once(admin,'    def _complete_native_quality(\n',method+'    def _complete_native_quality(\n')
admin=replace_once(admin,'                "_complete_native_quality",\n','                "_complete_native_quality",\n                "_complete_native_forget",\n')
admin=replace_once(admin,'                "_produce_native_quality",\n','                "_produce_native_quality",\n                "forget",\n')
admin=replace_once(admin,'_NQ_RUN = BinanceMarketSource._run_native_quality','_NQ_FORGET = vars(BinanceMarketSource)["_complete_native_forget"]\n_NQ_FORGET_PUBLISH = vars(OwnedMarketController)["_publish_native_forget"]\n_NQ_PUBLISHER_DICT = vars(VerdictPublisher)["__dict__"]\n_NQ_RUN = BinanceMarketSource._run_native_quality')
admin=replace_once(admin,'    key, revision = fields["key"], fields["revision"]\n','''    key, revision = fields["key"], fields["revision"]
    if fields["callsite"] == "VerdictPublisher.forget":
        return _nq_forget_lease(source, invocation, completed, updates)
''')
helper='''def _nq_forget_lease(
    source: "BinanceMarketSource", invocation: _ProducerInvocation,
    completed: _ProducerCompletion | None, updates: object,
) -> _NativeOperationLease | None:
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
        raw is None or raw["_sink"] is not source or raw["_owner"] is not publisher
        or fields["owner"] is not publisher or operations is not own["_source_operations"]
        or fields["family"] is not _SourceFamily.QUALITY
        or fields["key"] != ("PASS",) or fields["callsite"] != "VerdictPublisher.forget"
        or type(candidate) is not tuple or len(candidate) not in (3, 4)
        or candidate[0] is not invocation or candidate[2] is not _NQ_FORGET
        or type(candidate[1]) is not tuple or any(type(symbol) is not str for symbol in candidate[1])
        or (completed is None and updates is not None and updates is not candidate)
    ):
        return None
    context = _nq_root_context(source, operations)
    slots = _nq_scope_slots(raw["_slots"])
    slot = None if slots is None else slots.get((_SourceFamily.QUALITY, ("PASS",)))
    if context is None or slots is None or type(slot) is not _ProducerSlot:
        return None
    current_header = _nq_current_predicate(
        operations, raw, slots, invocation, slot, fields["revision"], context[2]
    )
    storage = _NQ_PUBLISHER_DICT.__get__(publisher, VerdictPublisher)
    publisher_shape = _nq_descriptors(VerdictPublisher)
    inv, put_inv = _nq_readers(_ProducerInvocation), _nq_writers(_ProducerInvocation)
    cell, put_cell = _nq_readers(_ProducerSlot), _nq_writers(_ProducerSlot)
    complete = _nq_readers(_ProducerCompletion)
    complete_shape = _nq_descriptors(_ProducerCompletion)

    def current() -> bool:
        return bool(
            current_header() and _nq_descriptors_current(publisher_shape)
            and all(vars(kind).get(name) is method for kind, name, method in _NQ_METHODS)
            and _NQ_PUBLISHER_DICT.__get__(publisher, VerdictPublisher) is storage
            and all(type(key) is str for key in storage)
            and storage.get("_native_forget_candidate") is candidate
        )

    def claimed() -> bool:
        return bool(
            current() and completed is not None and type(completed) is _ProducerCompletion
            and _nq_descriptors_current(complete_shape)
            and cell["pending"](slot, _ProducerSlot) is completed
            and complete["invocation"](completed, _ProducerCompletion) is invocation
            and complete["updates"](completed, _ProducerCompletion) is updates
            and updates == () and complete["claimed"](completed, _ProducerCompletion) is True
        )

    def abort() -> None:
        if _nq_cleanup_fields(raw, slots):
            put_inv["aborted"](invocation, True)
            put_cell["closed"](slot, True)
            put_cell["pending"](slot, None)
        if context[2]():
            _NQ_CONTROLLER_CLOSE(
                source_values["_controller"], source, _SourceFamily.QUALITY, ("PASS",),
                MarketControlKind.QUALITY_CLOSED, native_history_block=True,
            )

    return (
        current, claimed, abort, _nq_end_action(raw, slots, invocation, slot),
        _nq_discard_action(slot, completed), _nq_success_action(slot), context[0], context[1],
    )


'''
admin=replace_once(admin,'def _nq_current(source:',helper+'def _nq_current(source:')
sha={r:save(r,t) for r,t in ((riskrel,risk),(pubrel,pub),(adminrel,admin))}
for r in sha:
 old=load(r).splitlines(keepends=True);new=(BASE/'source'/r).read_text().splitlines(keepends=True)
 (BASE/(Path(r).name+'.draft.diff')).write_text(''.join(difflib.unified_diff(old,new,fromfile='preimage/'+r,tofile='source/'+r)),encoding='utf-8')
state=json.loads((BASE/'preparation-state.json').read_text());state['source3_draft_sha256']=sha;state['status']='DRAFT_SOURCE3_AST_PARSE_ONLY_TESTS_AND_CUSTODY_AUDIT_PENDING';state['exact_next_step']='Review and fix finite native candidate/claimed lease custody and exception cleanup, write NEW real-owner tests; this draft has not been imported, type checked, collected, or run and is not review/adoption-ready.';(BASE/'preparation-state.json').write_text(json.dumps(state,indent=2)+'\n')
print(json.dumps(sha))
