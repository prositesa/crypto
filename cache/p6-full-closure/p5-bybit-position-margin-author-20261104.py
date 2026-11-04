from pathlib import Path
import hashlib,json
root=Path('C:/Users/NSDAA/CRYPTO');out=root/'.cache/p6-full-closure/p5-bybit-position-margin-20261104';assert not out.exists();out.mkdir()
names=['src/trader/adapters/bybit/recon_reads.py','src/trader/adapters/bybit/user_stream.py','src/trader/adapters/bybit/key_reads.py','src/trader/adapters/base/gate_read.py','src/trader_domain/venue_keys.py','src/trader_domain/user_events.py','tests/unit/adapters/bybit/test_signed_reads.py','tests/unit/adapters/bybit/test_user_stream.py','.cache/p5-design/PLAN.md','.cache/mv-design/PLAN.md','.cache/fv-design/PLAN.md','docs/spec/RULES-PRECEDENCE.md','pyproject.toml']
pins={}
for name in names:
    raw=(root/name).read_bytes();p=out/'originals'/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(raw);pins[name]=hashlib.sha256(raw).hexdigest()
assert pins['.cache/p5-design/PLAN.md'].startswith('a370');assert pins['.cache/mv-design/PLAN.md']=='c3cc2d539ea348e4609eec26bca2d2456b88f57e715566206673696d74024619';assert pins['.cache/fv-design/PLAN.md'].startswith('62407849')
pre={'claim':'ROOT maina52e27547 B2 + exact key_reads.py extension authorized before edits; native_ej_existing/win-naji; no outcomes/Claude tests/fakes lease','effective_scope':'Existing P5a370/MVc3cc/FV6240 amendments. Bounded first goal actual REST account margin + WS fail-closed deprecated-field refusal. Full B2 and WS actual current producer/freshness composition remain REQUIRED follow-up, never declared complete.','official_primary_sources':{'account':'https://bybit-exchange.github.io/docs/v5/account/account-info','positions':'https://bybit-exchange.github.io/docs/v5/position','stream':'https://bybit-exchange.github.io/docs/v5/websocket/private/position','account_modes':'https://bybit-exchange.github.io/docs/v5/acct-mode'},'verified_semantics':'Current official REST/WS position docs deprecate tradeMode (always0) and positionBalance; account/info supplies marginMode. Status1 is classic,3/4 UTA1,5/6 UTA2; classic is now unavailable. Do not infer margin from deprecated per-position tradeMode. positionIM/ByMp described as initial margin, not a proven complete isolated wallet; absent genuine wallet remains None.','producer':'Reuse genuine existing BybitKeyReads/SignedReads account/info and original account_facts parser with honest absent position_indices. Local construction import avoids existing key_reads→recon_reads cycle. No fake account defaults.','known_affected_old_oracles':'Old signed-read position and WS position test assume deprecated tradeMode/positionBalance with no account producer. Those bytes/assertions retained, expected qualification/adaptation remains ROOT/Claude ownership; no native pass assumed.','pins':pins}
(out/'PREFLIGHT.json').write_bytes((json.dumps(pre,indent=2)+'\n').encode('utf-8'))
def write(name,t):
    p=out/'files'/name;p.parent.mkdir(parents=True,exist_ok=True);assert not p.exists();p.write_bytes(t.encode('utf-8'))
t=(out/'originals/src/trader/adapters/bybit/key_reads.py').read_text(encoding='utf-8');anchor='    async def account_modes(\n';assert t.count(anchor)==1
method='''    async def margin_facts(
        self, *, deadline_ns: int
    ) -> tuple[ClassifiedOutcome, BybitAccountFacts | None]:
        """Actual account/info facts; no position read or inferred account/margin mode."""
        info = await self._reads.get(ACCOUNT_INFO, {}, deadline_ns=deadline_ns)
        if info.payload is None:
            return info.outcome, None
        try:
            facts = account_facts(info.payload, None)
        except (ReadShapeError, ValueError):
            return _shape(), None
        return info.outcome, facts

'''
t=t.replace(anchor,method+anchor)
t=t.replace('def account_facts(info: Mapping[str, object], positions: Mapping[str, object]) -> BybitAccountFacts:', 'def account_facts(\n    info: Mapping[str, object], positions: Mapping[str, object] | None\n) -> BybitAccountFacts:')
t=t.replace('    indices: list[int] = []\n    for row in rows(mapping(positions.get("result")).get("list")):\n','    indices: list[int] | None = None if positions is None else []\n    for row in () if positions is None else rows(mapping(positions.get("result")).get("list")):\n')
t=t.replace('        indices.append(index)\n','        assert indices is not None  # A real position payload was supplied above.\n        indices.append(index)\n').replace('        position_indices=tuple(indices),\n','        position_indices=None if indices is None else tuple(indices),\n')
write('src/trader/adapters/bybit/key_reads.py',t)
t=(out/'originals/src/trader/adapters/bybit/recon_reads.py').read_text(encoding='utf-8');t=t.replace('_TRADE_MODE: Final = {0: MarginType.CROSSED, 1: MarginType.ISOLATED}\n','')
anchor='        self._scope = scope\n';assert t.count(anchor)==1;t=t.replace(anchor,'''        from trader.adapters.bybit.key_reads import BybitKeyReads  # noqa: PLC0415 - key_reads reuses read maps

        self._accounts = BybitKeyReads(reader)
'''+anchor)
t=t.replace('    def _position(self, row: Mapping[str, object]) -> VenuePosition:', '    def _position(\n        self, row: Mapping[str, object], margin: MarginType = MarginType.UNKNOWN\n    ) -> VenuePosition:')
t=t.replace('        mode = row.get("tradeMode")\n','')
t=t.replace('''            margin_type=_TRADE_MODE.get(mode, MarginType.UNKNOWN)
            if type(mode) is int
            else MarginType.UNKNOWN,
''','''            margin_type=margin,
''')
anchor='''        outcome, found = await self._list(POSITIONS, base, deadline_ns)
        if found is None:
            return VenueResult(outcome, None)
        try:
            for row in found:
                self._checked(row, key)
            return VenueResult(outcome, tuple(self._position(row) for row in found))
'''
assert t.count(anchor)==1
replace='''        account_outcome, account = await self._accounts.margin_facts(deadline_ns=deadline_ns)
        if account is None:
            return VenueResult(account_outcome, None)
        margins = {"ISOLATED_MARGIN": MarginType.ISOLATED, "REGULAR_MARGIN": MarginType.CROSSED}
        margin = margins.get(account.margin_mode or "")
        if account.unified_margin_status not in {3, 4, 5, 6} or margin is None:
            return VenueResult(_shape(), None)  # Unknown/classic/portfolio is never guessed cross.
        outcome, found = await self._list(POSITIONS, base, deadline_ns)
        if found is None:
            return VenueResult(outcome, None)
        try:
            for row in found:
                self._checked(row, key)
            return VenueResult(outcome, tuple(self._position(row, margin) for row in found))
'''
t=t.replace(anchor,replace);write('src/trader/adapters/bybit/recon_reads.py',t)
t=(out/'originals/src/trader/adapters/bybit/user_stream.py').read_text(encoding='utf-8').replace('    _TRADE_MODE,\n','')
t=t.replace('''    mode = row.get("tradeMode")
    margin = _TRADE_MODE.get(mode, MarginType.UNKNOWN) if type(mode) is int else MarginType.UNKNOWN
''','')
t=t.replace('        margin_type=margin,\n        isolated_wallet=decimal(row, "positionBalance") if margin is MarginType.ISOLATED else None,\n','''        # Frames carry no current account margin mode; initial margin is not a wallet fact.
        margin_type=MarginType.UNKNOWN,
        isolated_wallet=None,
''')
write('src/trader/adapters/bybit/user_stream.py',t)
print('Bounded first-goal source written cache-only; WS positive producer/freshness follow-up remains required')
