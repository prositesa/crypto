from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
p = ROOT / "src/trader/adapters/binance/trade_face.py"
s = p.read_text(encoding="utf-8")
rep = [
    (
        '''class RateSource(Protocol):
    async def acquire(self, row: WriteRow, *, deadline_ns: int) -> bool:
        """The shared Core rate governor, not a second pool or a trade-authority flag."""
        ...
''',
        '''class RateSource(Protocol):
    """The shared Core rate governor, not a second pool or a trade-authority flag.

    P5 AMENDMENT 5 E11: the governor reads the rate headers the gate returns. The face hands
    every admission back exactly once: ``release`` when no byte left core, ``settle`` with the
    gate's answer (or None when it is unknown) after the RPC. The permit is opaque here.
    """

    async def acquire(
        self, row: WriteRow, *, effect: GateEffect | None, deadline_ns: int
    ) -> object | None:
        """One admission, or None when the local budget refuses (zero bytes leave)."""
        ...

    def release(self, permit: object) -> None:
        """Return an admission whose request never reached the gate."""
        ...

    def settle(self, permit: object, reply: GateOutcome | None) -> None:
        """Account the gate's answer: its rate headers, 429/418 and Retry-After."""
        ...
''',
    ),
    (
        '''        wire = _wire(operation, request, row, context, key, self._scope)
        if await self._rates.acquire(row, deadline_ns=deadline_ns) is not True:
            raise TradeFaceRefusedError("TRADE_RATE_UNAVAILABLE")
        self._remaining(deadline_ns)
        return wire
''',
        '''        wire = _wire(operation, request, row, context, key, self._scope)
        effect = None if wire.envelope is None else wire.envelope.effect
        permit = await self._rates.acquire(row, effect=effect, deadline_ns=deadline_ns)
        if permit is None:
            raise TradeFaceRefusedError("TRADE_RATE_UNAVAILABLE")
        try:
            self._remaining(deadline_ns)
        except Exception:
            self._release(permit)
            raise
        return wire, permit

    def _release(self, permit: object) -> None:
        try:
            if self._rates is not None:
                self._rates.release(permit)
        except Exception:  # noqa: BLE001, S110 - accounting never changes a zero-byte refusal
            pass

    def _settle(self, permit: object, reply: GateOutcome | None) -> None:
        try:
            if self._rates is not None:
                self._rates.settle(permit, reply)
        except Exception:  # noqa: BLE001, S110 - accounting never changes an after-RPC result
            pass
''',
    ),
    (
        '''        deadline_ns: int,
    ) -> WriteRequest:
        if (
            self._registry is None''',
        '''        deadline_ns: int,
    ) -> tuple[WriteRequest, object]:
        if (
            self._registry is None''',
    ),
    (
        '''        wire: WriteRequest | None = None
        try:
            async with asyncio.timeout(self._remaining(deadline_ns)):
                wire = await self._prepare(operation, token, request, deadline_ns)
        except Exception:  # noqa: BLE001 - before RPC only; private producer/model detail never escapes
            wire = None
        if wire is None or self._gate is None:
            return classify_write_outcome(segment=self._scope.segment, local_refused=True)
''',
        '''        wire: WriteRequest | None = None
        permit: object | None = None
        try:
            async with asyncio.timeout(self._remaining(deadline_ns)):
                wire, permit = await self._prepare(operation, token, request, deadline_ns)
        except Exception:  # noqa: BLE001 - before RPC only; private producer/model detail never escapes
            wire = None
        if wire is None or self._gate is None or permit is None:
            if permit is not None:
                self._release(permit)
            return classify_write_outcome(segment=self._scope.segment, local_refused=True)
''',
    ),
    (
        '''        if locally_refused:
            return classify_write_outcome(segment=self._scope.segment, local_refused=True)
        return classify_gate_reply(self._scope.segment, reply, request_id=wire.request_id)
''',
        '''        if locally_refused:
            self._release(permit)
            return classify_write_outcome(segment=self._scope.segment, local_refused=True)
        self._settle(permit, reply)
        return classify_gate_reply(self._scope.segment, reply, request_id=wire.request_id)
''',
    ),
]
for a, b in rep:
    assert s.count(a) == 1, a[:90]
    s = s.replace(a, b)
p.write_text(s, encoding="utf-8", newline="\n")
print("ok")
