
from pathlib import Path
import ast,hashlib,json,difflib
R=Path(r'C:/Users/NSDAA/CRYPTO')
W=R/'.claude/worktrees/wf_716d3a0b-6d1-1'
rel='tests/unit/service/test_native_paper_order_records.py'
C=R/'.cache/p6-full-closure/native-execution-prerequisites-20261107/native-paper-entry-preflight-v1/nonempty-recovery-v1/s0b-replay-index-v1/work-lifetime-refusal-v1/market-child/expiry-outcome/prewrite-stale-repair-v1/clock-publication-remedy-v1'
D=Path('\\\\?\\'+str(C/'genuine-quote-statistics-producer-r14-v1/first-approval-quote-point-r15-v1/actual-subscribed-top-producer-remedy-r15f-v1').replace('/','\\'))
D.mkdir(parents=True,exist_ok=True)
old=(W/rel).read_bytes()
assert hashlib.sha256(old).hexdigest()=='73dff9faa282d018fdf5c7672ac0400ba687ee6b78a6fd2aef4ca9397c5d0925'
(D/'ORIGINAL.py').write_bytes(old)
s=old.decode('utf-8')
start=s.index('@contextmanager\ndef _declared_native_streams(')
end=s.index('\n\n',s.index('        assert controlled_peer.synthetic_frames is original_frames',start))
body=s[start:end]
body=body.replace('    baseline = int(captured["lastUpdateId"])\n    depth_counter = [0]\n',
'''    captured_tops = json.loads(raw_body("book_tickers_fapi.json"))
    captured_btc = next(row for row in captured_tops if row["symbol"] == "BTCUSDT")
    baseline = max(int(captured["lastUpdateId"]), int(captured_btc["lastUpdateId"])) + 1
    depth_counter, previous_depth = [0], [0]

    def top_payload(now_ms: int) -> dict[str, object]:
        return {
            "e": "bookTicker",
            "u": baseline + depth_counter[0],
            "s": "BTCUSDT",
            "ps": "BTCUSDT",
            "b": captured["bids"][0][0],
            "B": captured["bids"][0][1],
            "a": captured["asks"][0][0],
            "A": captured["asks"][0][1],
            "T": now_ms,
            "E": now_ms,
            "st": 1,
        }

    def bulk_top(message: Recorded) -> Reply:
        assert message.method == "GET"
        now_ms = rig.futures.server_time_ms()
        rows = _declared_universe_rest_rows(
            captured_tops, universe, 1, "top", wire_counter[0], now_ms
        )
        top = top_payload(now_ms)
        return json_reply(
            [
                {
                    **row,
                    "bidPrice": top["b"],
                    "bidQty": top["B"],
                    "askPrice": top["a"],
                    "askQty": top["A"],
                    "time": now_ms,
                    "lastUpdateId": top["u"],
                }
                if row["symbol"] == "BTCUSDT"
                else row
                for row in rows
            ]
        )
''')
body=body.replace('        if name not in ("!bookTicker", "btcusdt@depth@100ms", "btcusdt@kline_1m"):\n',
'''        if name not in (
            "!bookTicker", "btcusdt@bookTicker", "btcusdt@depth@100ms", "btcusdt@kline_1m"
        ):
''')
body=body.replace('        if active.case.peer_quiet[0]:\n','        if active.case.peer_quiet[0] or not active.case.emitting[0]:\n',1)
a=body.index('        if name == "!bookTicker":\n')
b=body.index('        elif name == "btcusdt@depth@100ms":\n',a)
body=body[:a]+'''        if name in ("!bookTicker", "btcusdt@bookTicker"):
            data = top_payload(now_ms)
'''+body[b:]
body=body.replace('            depth_counter[0] = max(depth_counter[0], counter)\n','')
body=body.replace('                "U": baseline + counter,\n                "u": baseline + counter,\n                "pu": baseline + counter - 1,\n',
'''                "U": baseline + previous_depth[0] + 1,
                "u": baseline + depth_counter[0],
                "pu": baseline + previous_depth[0],
''')
a=body.index('    def frames(names: list[str]')
b=body.index('\n    # Schema/data preflight only:',a)
body=body[:a]+'''    def aggregate_tops(
        wire: str, now_ms: int, now_mono_ns: int, due: dict[str, int]
    ) -> list[str]:
        # An aggregate topic carries individual symbol events, not a synchronized
        # five-second batch. This declared peer staggers one event per symbol
        # across that interval; the original public canary sees those actual bytes.
        top = cast("dict[str, object]", json.loads(wire)["data"])
        epoch = due.setdefault("top_epoch", now_mono_ns)
        resumed = due.pop("top_resumed", None)
        rows = (top, *(row for row, _mark in universe.values()))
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
                baseline + depth_counter[0]
                if index == 0
                else cast("int", row["u"]) + wire_counter[0]
            )
            output.append(
                json.dumps(
                    {
                        "stream": "!bookTicker",
                        "data": {**row, "u": update_id, "E": now_ms, "T": now_ms},
                    }
                )
            )
        return output

    def expand_frames(
        wires: list[str], now_ms: int, now_mono_ns: int, due: dict[str, int]
    ) -> list[str]:
        output: list[str] = []
        for wire in wires:
            if json.loads(wire)["stream"] == "!bookTicker":
                output.extend(aggregate_tops(wire, now_ms, now_mono_ns, due))
            else:
                output.extend(
                    _expanded_universe_frames(
                        [wire], now_ms, wire_counter[0], universe,
                        now_mono_ns=now_mono_ns, due=due,
                    )
                )
        return output

    def frames(names: list[str], now_ms: int, counters: dict[str, int]) -> list[str]:
        # The connection keeps its own delivery cursor. All actual sockets read
        # one declared stable exchange book, including its REST snapshot and TOP.
        _identity, due = peer_state[1].setdefault(id(counters), (counters, {}))
        quiet = active.case.peer_quiet[0] or not active.case.emitting[0]
        previous_depth[0] = due.get("depth_last", 0)
        if not quiet and any(
            name in names
            for name in ("!bookTicker", "btcusdt@bookTicker", "btcusdt@depth@100ms")
        ):
            depth_counter[0] += 1
        before = counters.get("!bookTicker", 0)
        wires = original_frames(names, now_ms, counters)
        wire_counter[0] += counters.get("!bookTicker", 0) - before
        if not quiet and "btcusdt@depth@100ms" in names:
            due["depth_last"] = depth_counter[0]
        now_mono_ns = peer_state[0].monotonic_ns()
        if quiet:
            due["top_quiet"] = 1
        elif due.pop("top_quiet", 0):
            due["top_resumed"] = now_mono_ns
        return expand_frames(wires, now_ms, now_mono_ns, due)
'''+body[b:]
oldcall='''                    _declared_universe_bulk_route(
                        initial, label, tag, kind, universe, wire_counter
                    ),
'''
newcall='''                    bulk_top
                    if (label, kind) == ("fapi", "top")
                    else _declared_universe_bulk_route(
                        initial, label, tag, kind, universe, wire_counter
                    ),
'''
assert body.count(oldcall)==1
body=body.replace(oldcall,newcall)
s=s[:start]+body+s[end:]
ast.parse(s);compile(s,rel,'exec')
candidate=D/'candidate'/rel
candidate.parent.mkdir(parents=True,exist_ok=True);candidate.write_bytes(s.encode('utf-8'))
(D/'CANDIDATE.patch').write_text(''.join(difflib.unified_diff(old.decode().splitlines(keepends=True),s.splitlines(keepends=True),fromfile='a/'+rel,tofile='b/'+rel)),encoding='utf-8',newline='\n')
print(json.dumps({'directory':str(D),'candidate':str(candidate),'sha256':hashlib.sha256(s.encode()).hexdigest(),'bytes':len(s.encode()),'status':'CACHE_WIP_AST_COMPILE_ONLY'},indent=2))
