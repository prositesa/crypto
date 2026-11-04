from pathlib import Path
out=Path('C:/Users/NSDAA/CRYPTO/.cache/p6-full-closure/p5-bybit-position-margin-20261104')
p=out/'files/src/trader/adapters/bybit/key_reads.py';t=p.read_text(encoding='utf-8');start=t.index('    async def margin_facts(');end=t.index('    async def account_modes(',start)
t=t[:start]+'''    async def margin_facts(
        self, *, deadline_ns: int
    ) -> tuple[ClassifiedOutcome, BybitAccountFacts | None]:
        return await read_margin_facts(self._reads, deadline_ns=deadline_ns)

'''+t[end:]
start=t.index('    indices: list[int] | None = None if positions is None else []');end=t.index('    return BybitAccountFacts(',start)
t=t[:start]+'''    indices: tuple[int, ...] | None = None
    if positions is not None:
        observed: list[int] = []
        for row in rows(mapping(positions.get("result")).get("list")):
            index = _optional_int(row, "positionIdx")
            if index is None:
                raise ReadShapeError("positionIdx")
            observed.append(index)
        indices = tuple(observed)
'''+t[end:]
t=t.replace('        position_indices=None if indices is None else tuple(indices),','        position_indices=indices,')
t+='''

async def read_margin_facts(
    reads: SignedReads, *, deadline_ns: int
) -> tuple[ClassifiedOutcome, BybitAccountFacts | None]:
    """Fresh account/info through the caller's same signed reader; no position facts invented."""
    info = await reads.get(ACCOUNT_INFO, {}, deadline_ns=deadline_ns)
    if info.payload is None:
        return info.outcome, None
    try:
        facts = account_facts(info.payload, None)
    except (ReadShapeError, ValueError):
        return _shape(), None
    return info.outcome, facts
''';p.write_bytes(t.encode('utf-8'))
p=out/'files/src/trader/adapters/bybit/recon_reads.py';t=p.read_text(encoding='utf-8')
t=t.replace('''        from trader.adapters.bybit.key_reads import BybitKeyReads  # noqa: PLC0415 - key_reads reuses read maps

        self._accounts = BybitKeyReads(reader)
''','')
anchor='''        account_outcome, account = await self._accounts.margin_facts(deadline_ns=deadline_ns)
''';assert t.count(anchor)==1;t=t.replace(anchor,'''        from trader.adapters.bybit.key_reads import read_margin_facts  # noqa: PLC0415 - key_reads reuses read maps

        account_outcome, account = await read_margin_facts(self._reads, deadline_ns=deadline_ns)
''')
t=t.replace('        margin = margins.get(account.margin_mode or "")','        margin = None if account.margin_mode is None else margins.get(account.margin_mode)')
p.write_bytes(t.encode('utf-8'))
print('Same actual SignedReads producer used; no extra reader state/cached account defaults')
