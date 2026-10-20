from pathlib import Path
import ast

BASE = Path('src/trader/marketdata')

def change(name, old, new, count=1):
    p = BASE / (name + '.py')
    s = p.read_text(encoding='utf-8')
    assert s.count(old) == count, (name, old[:100], s.count(old))
    p.write_text(s.replace(old, new), encoding='utf-8', newline='\n')

# Only a new actual host request closes the host proof scope. Queries do not.
p = BASE / 'reconcile.py'
s = p.read_text(encoding='utf-8')
old = ast.get_source_segment(s, next(n for n in ast.walk(ast.parse(s)) if isinstance(n, ast.FunctionDef) and n.name == 'ask_proof'))
original = Path('.cache/p4-impl/R11/resume-20261019/market-source-root-baseline/src/trader/marketdata/reconcile.py').read_text(encoding='utf-8')
node = next(n for n in ast.walk(ast.parse(original)) if isinstance(n, ast.FunctionDef) and n.name == 'ask_proof')
body = ast.get_source_segment(original, node)
start = body.index('        self._asked_at[venue] = now_mono_ns')
tail = body[start:]
wrapped = '''        source_operation = self._source_operations._begin(
            _SourceFamily.PROOF, (venue.value, "*"), "Reconciler.ask_proof",
            control=MarketControlKind.PROOF_UNAVAILABLE,
        )
        try:
''' + ''.join('    ' + line if line.strip() else line for line in tail.splitlines(True)) + '''
        except BaseException:
            self._source_operations._abort(source_operation)
            raise
        finally:
            self._source_operations._end(source_operation)'''
s = s.replace(old, body[:start] + wrapped)
s = s.replace('_SourceFamily.PROOF, (top.symbol,), "Reconciler._take_row",', '_SourceFamily.PROOF, (top.venue.value, top.symbol), "Reconciler._take_row",')
# BookTop does not carry venue: retain the actual host call coordinate instead.
# _take_row is called only by the already-host-scoped read path; resolve its native record.
s = s.replace('(top.venue.value, top.symbol)', '(self._store.record(top.symbol).venue.value, top.symbol)')
# Avoid unchecked nullable access and do not invent an unknown host.
s = s.replace('        source_operation = self._source_operations._begin(\n            _SourceFamily.PROOF, (self._store.record(top.symbol).venue.value, top.symbol),', '        source_record = self._store.record(top.symbol)\n        if source_record is None:\n            return\n        source_operation = self._source_operations._begin(\n            _SourceFamily.PROOF, (source_record.venue.value, top.symbol),')
p.write_text(s, encoding='utf-8', newline='\n')

# Governing schedule membership is independent of a new host fetch timestamp.
change('refresh', 'control=MarketControlKind.SESSION_CHANGED if self._source_schedule != schedule else None,', 'control=MarketControlKind.SESSION_CHANGED\n            if self._source_schedule is None or self._source_schedule.sessions != schedule.sessions\n            else None,')

# Own actual active entry/transition times, never relabel verification as a receipt.
change('book_sync', '        "verified_ns",', '        "verified_ns",\n        "source_receipt_ns",\n        "source_facts_ns",')
change('book_sync', '        self.verified_ns: int | None = None', '        self.verified_ns: int | None = None\n        self.source_receipt_ns: int | None = None\n        self.source_facts_ns: int | None = None')
change('book_sync', '        self._source_operations = _SourceOperations(self)', '        self._source_operations = _SourceOperations(self)\n        self._source_entry: _Entry | None = None')
change('book_sync', '\n            self._source_operations._complete(source_operation)', '\n            self._complete_source_entry(source_operation, entry, now)', count=1)
change('book_sync', '                self._source_operations._complete(source_operation)', '                self._complete_source_entry(source_operation, entry, now)', count=1)
change('book_sync', '        entry.verified_ns = now_mono_ns\n        return True', '        entry.verified_ns = now_mono_ns\n        entry.source_facts_ns = now_mono_ns\n        return True')
change('book_sync', '    def _finish_build(self, entry: _Entry, now: int) -> None:', '''    def _complete_source_entry(
        self, invocation: _ProducerInvocation, entry: _Entry, now: int
    ) -> None:
        entry.source_receipt_ns = now
        entry.source_facts_ns = now
        if self._active_entry(entry.target.symbol) is not entry:
            return
        previous = self._source_entry
        self._source_entry = entry
        try:
            self._source_operations._complete(invocation)
        finally:
            self._source_entry = previous

    def _finish_build(self, entry: _Entry, now: int) -> None:''')
change('book_sync', 'import MarketControlKind, _SourceFamily', 'import MarketControlKind, _ProducerInvocation, _SourceFamily')

# Only the actual current runner connection can complete native link publication.
change('supervisor', '    source_operations: _SourceOperations\n', '    source_operations: _SourceOperations\n')
# Current references are retained briefly on the supervisor-owned mutable operations holder.
change('supervisor', '        self._source_operations = _SourceOperations(self)', '        self._source_operations = _SourceOperations(self)\n        self._source_connection: tuple[_LinkRunner, _Connection] | None = None')
# _Shared is frozen, so add a fixed supervisor reference (not a callback).
change('supervisor', '    source_operations: _SourceOperations\n', '    source_operations: _SourceOperations\n    supervisor: "ConnectionSupervisor"\n')
change('supervisor', '            source_operations=self._source_operations,', '            source_operations=self._source_operations,\n            supervisor=self,')
change('supervisor', '                self._s.source_operations._complete(source_operation)', '                self._complete_source_connection(source_operation, conn)', count=1)
change('supervisor', '            self._s.source_operations._complete(source_operation)', '            self._complete_source_connection(source_operation, conn)', count=1)
change('supervisor', '    def _on_listed(self, conn: _Connection, now_mono_ns: int) -> None:', '''    def _complete_source_connection(
        self, invocation: _ProducerInvocation, connection: _Connection
    ) -> None:
        if self._current is not connection:
            return
        owner = self._s.supervisor
        previous = owner._source_connection
        owner._source_connection = (self, connection)
        try:
            self._s.source_operations._complete(invocation)
        finally:
            owner._source_connection = previous

    def _on_listed(self, conn: _Connection, now_mono_ns: int) -> None:''')
change('supervisor', 'import MarketControlKind, _SourceFamily', 'import MarketControlKind, _ProducerInvocation, _SourceFamily')

# Track ONLY coarse frames actually changed by the existing aggregate call.
change('candle_store', '        self._source_operations = _SourceOperations(self)', '        self._source_operations = _SourceOperations(self)\n        self._source_aggregate_changes: list[set[Timeframe]] = []\n        self._source_series_terminal: tuple[_ProducerInvocation, tuple[Timeframe, ...]] | None = None')
change('candle_store', 'import MarketControlKind, _SourceFamily', 'import MarketControlKind, _ProducerInvocation, _SourceFamily')
change('candle_store', '                if self._put(sym, frame, candle) is PutKind.ADDED:', '''                aggregate_outcome = self._put(sym, frame, candle)
                if aggregate_outcome in (PutKind.ADDED, PutKind.REPLACED):
                    for source_changes in self._source_aggregate_changes:
                        source_changes.add(timeframe)
                if aggregate_outcome is PutKind.ADDED:''')
# Wrap only the three real source terminal paths; no history cloning for comparisons.
p = BASE / 'candle_store.py'; s = p.read_text(encoding='utf-8')
for name in ('_take_closed', 'complete', 'add_history'):
    node = next(n for n in ast.walk(ast.parse(s)) if isinstance(n, ast.FunctionDef) and n.name == name)
    part = ast.get_source_segment(s, node)
    changed = part.replace('        try:\n', '        source_changes: set[Timeframe] = set()\n        self._source_aggregate_changes.append(source_changes)\n        try:\n', 1)
    changed = changed.replace('self._source_operations._complete(source_operation)', 'self._complete_source_series(source_operation, source_changes)')
    changed = changed.replace('        finally:\n            self._source_operations._end(source_operation)', '        finally:\n            self._source_aggregate_changes.pop()\n            self._source_operations._end(source_operation)')
    s = s.replace(part, changed)
where = s.index('    def _take_closed(')
s = s[:where] + '''    def _complete_source_series(
        self, invocation: _ProducerInvocation, changed: set[Timeframe]
    ) -> None:
        frames = changed | {Timeframe(invocation.key[1])}
        previous = self._source_series_terminal
        self._source_series_terminal = (invocation, tuple(tf for tf in TIMEFRAMES if tf in frames))
        try:
            self._source_operations._complete(invocation)
        finally:
            self._source_series_terminal = previous

''' + s[where:]
p.write_text(s, encoding='utf-8', newline='\n')

for p in BASE.glob('*.py'):
    ast.parse(p.read_text(encoding='utf-8'))
