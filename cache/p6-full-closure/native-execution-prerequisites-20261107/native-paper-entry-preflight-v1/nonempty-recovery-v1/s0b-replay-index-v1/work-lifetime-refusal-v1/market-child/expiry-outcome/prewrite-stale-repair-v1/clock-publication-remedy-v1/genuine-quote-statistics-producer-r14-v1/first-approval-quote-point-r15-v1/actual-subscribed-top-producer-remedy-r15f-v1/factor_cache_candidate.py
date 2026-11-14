
from pathlib import Path
import ast
R=Path(r'C:/Users/NSDAA/CRYPTO');C=R/'.cache/p6-full-closure/native-execution-prerequisites-20261107/native-paper-entry-preflight-v1/nonempty-recovery-v1/s0b-replay-index-v1/work-lifetime-refusal-v1/market-child/expiry-outcome/prewrite-stale-repair-v1/clock-publication-remedy-v1'
D=Path('\\\\?\\'+str(C/'genuine-quote-statistics-producer-r14-v1/first-approval-quote-point-r15-v1/actual-subscribed-top-producer-remedy-r15f-v1').replace('/','\\'));rel='tests/unit/service/test_native_paper_order_records.py';p=D/'candidate'/rel
s=p.read_text(encoding='utf-8');(D/'STATIC1_RED_CANDIDATE.py').write_text(s,encoding='utf-8',newline='\n')
a=s.index('@contextmanager\ndef _declared_native_streams(')
b=s.index('\n\n',s.index('        assert controlled_peer.synthetic_frames is original_frames',a))
body=s[a:b]
start=body.index('    wire_counter = [0]\n')
finish=body.index('    bulk_routes = {',start)
body=body[:start]+body[finish:]
start=body.index('    captured_tops = ')
finish=body.index('\n    def depth(',start)
body=body[:start]+'''    book = _declared_native_book(captured)
    peer = _DeclaredNativePeer(active, book, universe, original_frames)
'''+body[finish:]
body=body.replace('baseline + depth_counter[0]','book.baseline + book.revision')
body=body.replace('baseline + previous_depth[0]','book.baseline + book.previous_depth')
body=body.replace('            data = top_payload(now_ms)','            data = book.top(now_ms)')
body=body.replace('        if active.case.peer_quiet[0] or not active.case.emitting[0]:','        if _declared_peer_quiet(active):')
start=body.index('    def aggregate_tops(')
finish=body.index('    # Schema/data preflight only:',start)
body=body[:start]+body[finish:]
body=body.replace('                    bulk_top\n                    if (label, kind) == ("fapi", "top")\n                    else _declared_universe_bulk_route(\n                        initial, label, tag, kind, universe, wire_counter\n                    ),',
'''                    _declared_native_bulk_route(
                        initial, label, tag, kind, peer
                    ),''')
body=body.replace('patch.object(controlled_peer, "synthetic_frames", frames)','patch.object(controlled_peer, "synthetic_frames", peer.frames)')
new=r'''@dataclass(slots=True)
class _DeclaredNativeBook:
    """One stable synthetic exchange book; IDs are not reception/permission stamps."""

    baseline: int
    bid: tuple[str, str]
    ask: tuple[str, str]
    revision: int = 0
    previous_depth: int = 0

    def top(self, now_ms: int) -> dict[str, object]:
        return {
            "e": "bookTicker", "u": self.baseline + self.revision,
            "s": "BTCUSDT", "ps": "BTCUSDT",
            "b": self.bid[0], "B": self.bid[1],
            "a": self.ask[0], "A": self.ask[1],
            "T": now_ms, "E": now_ms, "st": 1,
        }


def _declared_native_book(captured: dict[str, object]) -> _DeclaredNativeBook:
    tops = json.loads(raw_body("book_tickers_fapi.json"))
    btc = next(row for row in tops if row["symbol"] == "BTCUSDT")
    baseline = max(int(cast("int", captured["lastUpdateId"])), int(btc["lastUpdateId"])) + 1
    bids = cast("list[list[str]]", captured["bids"])
    asks = cast("list[list[str]]", captured["asks"])
    return _DeclaredNativeBook(baseline, (bids[0][0], bids[0][1]), (asks[0][0], asks[0][1]))


def _declared_peer_quiet(active: read_cases._Active) -> bool:
    return active.case.peer_quiet[0] or not active.case.emitting[0]


@dataclass(slots=True)
class _DeclaredNativePeer:
    """Peer DATA sequencing/cadence only; all delivery still uses the original sockets."""

    active: read_cases._Active
    book: _DeclaredNativeBook
    universe: dict[tuple[str, int], tuple[dict[str, object], dict[str, object]]]
    original_frames: Callable[[list[str], int, dict[str, int]], list[str]]
    wire_counter: int = 0
    clock: SystemClock = field(default_factory=SystemClock)
    sockets: dict[int, tuple[dict[str, int], dict[str, int]]] = field(default_factory=dict)

    def aggregate_tops(
        self, wire: str, now_ms: int, now_mono_ns: int, due: dict[str, int]
    ) -> list[str]:
        # One event per symbol per five seconds, staggered on this actual socket.
        # Aggregate canary continuity is a declared fixture model, not a promise
        # about exchange arrivals. A paused socket does not replay old payloads.
        top = cast("dict[str, object]", json.loads(wire)["data"])
        epoch = due.setdefault("top_epoch", now_mono_ns)
        resumed = due.pop("top_resumed", None)
        rows = (top, *(row for row, _mark in self.universe.values()))
        output: list[str] = []
        for index, row in enumerate(rows):
            key = f"top:{index}"
            phase = index * 5 * NS_PER_S // len(rows)
            if resumed is not None:
                due[key] = max(due.get(key, 0), resumed + phase)
            deadline = due.setdefault(key, epoch + phase)
            if now_mono_ns < deadline:
                continue
            due[key] = now_mono_ns + 5 * NS_PER_S
            update_id = (
                self.book.baseline + self.book.revision
                if index == 0
                else cast("int", row["u"]) + self.wire_counter
            )
            output.append(json.dumps({
                "stream": "!bookTicker",
                "data": {**row, "u": update_id, "E": now_ms, "T": now_ms},
            }))
        return output

    def expand_frames(
        self, wires: list[str], now_ms: int, now_mono_ns: int, due: dict[str, int]
    ) -> list[str]:
        output: list[str] = []
        for wire in wires:
            if json.loads(wire)["stream"] == "!bookTicker":
                output.extend(self.aggregate_tops(wire, now_ms, now_mono_ns, due))
            else:
                output.extend(_expanded_universe_frames(
                    [wire], now_ms, self.wire_counter, self.universe,
                    now_mono_ns=now_mono_ns, due=due,
                ))
        return output

    def frames(self, names: list[str], now_ms: int, counters: dict[str, int]) -> list[str]:
        _identity, due = self.sockets.setdefault(id(counters), (counters, {}))
        quiet = _declared_peer_quiet(self.active)
        self.book.previous_depth = due.get("depth_last", 0)
        if not quiet and any(
            name in names
            for name in ("!bookTicker", "btcusdt@bookTicker", "btcusdt@depth@100ms")
        ):
            self.book.revision += 1
        before = counters.get("!bookTicker", 0)
        wires = self.original_frames(names, now_ms, counters)
        self.wire_counter += counters.get("!bookTicker", 0) - before
        if not quiet and "btcusdt@depth@100ms" in names:
            due["depth_last"] = self.book.revision
        now_mono_ns = self.clock.monotonic_ns()
        if quiet:
            due["top_quiet"] = 1
        elif due.pop("top_quiet", 0):
            due["top_resumed"] = now_mono_ns
        return self.expand_frames(wires, now_ms, now_mono_ns, due)


def _declared_native_bulk_route(
    initial: InitialInputs, label: str, tag: int, kind: str, peer: _DeclaredNativePeer
) -> Callable[[Recorded], Reply]:
    rig = initial[0]
    name = "book_tickers" if kind == "top" else "premium_index"
    originals = cast("list[dict[str, object]]", json.loads(raw_body(f"{name}_{label}.json")))

    def reply(message: Recorded) -> Reply:
        assert message.method == "GET"
        now_ms = rig.futures.server_time_ms()
        rows = _declared_universe_rest_rows(
            originals, peer.universe, tag, kind, peer.wire_counter, now_ms
        )
        if (label, kind) == ("fapi", "top"):
            top = peer.book.top(now_ms)
            rows = [
                {
                    **row, "bidPrice": top["b"], "bidQty": top["B"],
                    "askPrice": top["a"], "askQty": top["A"],
                    "time": now_ms, "lastUpdateId": top["u"],
                }
                if row["symbol"] == "BTCUSDT" else row
                for row in rows
            ]
        return json_reply(rows)

    return reply


'''
s=s[:a]+new+body+s[b:]
ast.parse(s);compile(s,rel,'exec');p.write_text(s,encoding='utf-8',newline='\n')
print('factored')
