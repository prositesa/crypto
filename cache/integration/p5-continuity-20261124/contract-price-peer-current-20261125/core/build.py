"""One Root-approved external peer DATA repair; CACHE only, no product execution."""
from pathlib import Path
import ast
import hashlib
import json
import subprocess

ROOT=Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO')
OUT=Path(__file__).resolve().parent
BASE='b5ca93a31c0249d96d196c17d74c89c1da0955a8'
REL='tests/unit/service/test_native_paper_contract_prices.py'
before=subprocess.check_output(['git','show',f'{BASE}:{REL}'],cwd=ROOT)
assert (ROOT/REL).read_bytes()==before
text=before.decode('utf-8')

def replace_once(old,new):
    global text
    assert text.count(old)==1,old[:100]
    text=text.replace(old,new)

replace_once('from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS\n',
             'from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS\nfrom tests.unit.binance_market.rest_support import raw_body\n')
replace_once('KLINE = "btcusdt@kline_1m"\n','KLINE = "btcusdt@kline_1m"\nBBO = "btcusdt@bookTicker"\n')
marker='''def _depth_frame(now_ms: int, counter: int) -> str:
'''
helper='''def _book_ticker_snapshot(now_ms: int) -> list[dict[str, object]]:
    """Use the same external synthetic BTC market as depth and stream fixtures.

    The captured BTC update id belongs to another historical sequence. Leaving
    it here lets a real REST reseed outrun every small-id scripted stream row.
    The real transport/Store still assign every receipt from their own Clock.
    """
    rows: list[dict[str, object]] = json.loads(raw_body("book_tickers_fapi.json"))
    for row in rows:
        if row["symbol"] == BTC.symbol:
            row.update(
                lastUpdateId=BOOK_BASE,
                bidPrice="82784.30",
                bidQty="6.401",
                askPrice="82784.40",
                askQty="5.654",
                time=now_ms,
            )
    return rows


'''
replace_once(marker,helper+marker)
replace_once('''        if document["stream"] == "!bookTicker":
''','''        if document["stream"] in ("!bookTicker", BBO):
''')
replace_once('''                if name == DEPTH:
                    return _depth_frame(now_ms, counter)
                return original_peer(name, now_ms, counter)
''','''                if name == DEPTH:
                    return _depth_frame(now_ms, counter)
                if name == BBO:
                    # The watched symbol uses the original peer's current DATA;
                    # only its declared stream name differs from the universe row.
                    raw = original_peer("!bookTicker", now_ms, counter)
                    if raw is None:
                        return None
                    document = json.loads(raw)
                    document["stream"] = name
                    return json.dumps(document)
                return original_peer(name, now_ms, counter)
''')
replace_once('''                initial_inputs[0].futures.respond(
                    "/fapi/v1/depth",
                    _depth_snapshot(initial_inputs[0].clock.now_utc_ns() // NS_PER_MS),
                )
''','''                initial_inputs[0].futures.respond(
                    "/fapi/v1/depth",
                    _depth_snapshot(initial_inputs[0].clock.now_utc_ns() // NS_PER_MS),
                )
                initial_inputs[0].futures.respond(
                    "/fapi/v1/ticker/bookTicker",
                    _book_ticker_snapshot(initial_inputs[0].clock.now_utc_ns() // NS_PER_MS),
                )
''')
old='''                        # The previous control intentionally aged its retained price.
                        # Wait for genuine public mark/top receipts before asking the
                        # later future-event guard to decide this separate control.
                        public_deadline = clock.monotonic_ns() + FUNCTIONAL_NS
                        while True:
                            public_snapshot = runtime.hub.view.symbol(BTC.symbol)
                            public_clock = market_reader.capture_clock()
                            public_stamps = (
                                ()
                                if public_snapshot is None
                                or public_snapshot.mark is None
                                or public_snapshot.top is None
                                else (
                                    public_snapshot.mark_received_mono_ns,
                                    public_snapshot.top_received_mono_ns,
                                )
                            )
                            if public_stamps and all(
                                stamp is not None
                                and 0 <= public_clock.monotonic_ns() - stamp <= maximum_age
                                for stamp in public_stamps
                            ):
                                break
                            assert clock.monotonic_ns() < public_deadline, (
                                "original public receipts did not recover before future control"
                            )
                            await asyncio.sleep(0.02)
'''
replace_once(old,'')
ast.parse(text,filename=REL)
for prefix,data in (('before',before),('candidate',text.encode('utf-8'))):
    target=OUT/prefix/REL
    target.parent.mkdir(parents=True,exist_ok=True)
    target.write_bytes(data)
(OUT/'AUTHORING.json').write_text(json.dumps({'base':BASE,'paths':[REL],'before_sha256':hashlib.sha256(before).hexdigest(),'candidate_before_format_sha256':hashlib.sha256(text.encode()).hexdigest(),'scopes':['imports','BBO','_book_ticker_snapshot','_align_peer_book_tops','test_actual_raw_price_reuses_maximum_closed_history_and_keeps_native_lineage'],'scope':'CACHE external peer DATA only; no product freshness/restamp/runtime'},indent=2)+'\n',encoding='utf-8')
print(json.dumps({'path':REL,'base':BASE,'output':str(OUT)}))
