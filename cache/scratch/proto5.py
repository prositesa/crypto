import asyncio
import gc
import json
import sys
import time

sys.path.insert(0, ".")

from tests.contract.stream.scripted_server import ScriptedPeer, ScriptedWsServer
from tests.unit.binance_read.rig import loopback_rig
from tests.unit.ctl.test_market_real_wiring import loopback_wiring, serve_the_captured_bodies
from tests.unit.binance_market.rest_support import raw_body
from tests.unit.binance_read.fake_exchange import Reply
from trader.admin.ctl.market_real_wiring import BinanceMarketWiring, production_market_config, production_read_settings
from trader.admin.ctl.market_render import check_report_lines
from trader.sys.marketcheck import CheckPlan, collect_market_facts, evaluate_market_check
from trader_domain.clock import SystemClock
from trader_domain.market_models import StreamHost


def frame(name: str, now: int, counter: list[int]) -> str | None:
    counter[0] += 1
    n = counter[0]
    if name == "!bookTicker":
        data = {"e": "bookTicker", "u": 10_000 + n, "s": "BTCUSDT", "ps": "BTCUSDT", "b": "82784.30", "B": "6.401", "a": "82784.40", "A": "5.654", "T": now, "E": now, "st": 1}
        return json.dumps({"stream": name, "data": data})
    if name == "!markPrice@arr@1s":
        row = {"e": "markPriceUpdate", "E": now, "s": "BTCUSDT", "p": "82786.24", "ap": "82786.24", "P": "82779.56", "i": "82830.84", "r": "-0.00000500", "T": now + 3_600_000, "st": 1}
        return json.dumps({"stream": name, "data": [row]})
    if name == "tradingSession":
        data = {"e": "EquityUpdate", "E": now, "t": now - 3_600_000, "T": now + 3_600_000, "S": "NO_TRADING"}
        return json.dumps({"stream": name, "data": data})
    if name == "btcusd_perp@depth@100ms":
        data = {"e": "depthUpdate", "E": now, "T": now, "s": "BTCUSD_PERP", "ps": "BTCUSD", "U": 500 + n, "u": 500 + n, "pu": 499 + n, "b": [], "a": [], "st": 2}
        return json.dumps({"stream": name, "data": data})
    if name == "btcusd_perp@markPrice@1s":
        data = {"e": "markPriceUpdate", "E": now, "s": "BTCUSD_PERP", "p": "82786.2", "ap": "82786.2", "P": "82779.5", "i": "82830.8", "r": "0.00010000", "T": now + 3_600_000, "st": 2}
        return json.dumps({"stream": name, "data": data})
    return None


async def serve_peer(peer: ScriptedPeer) -> None:
    seen = 0
    names: list[str] = []
    counter = [0]
    while not peer.finished.is_set():
        while seen < len(peer.received):
            message = peer.received[seen]
            seen += 1
            data = json.loads(message)
            if data["method"] == "SUBSCRIBE":
                names += data["params"]
                await peer.send_text(json.dumps({"result": None, "id": data["id"]}))
            else:
                await peer.send_text(json.dumps({"result": names, "id": data["id"]}))
        now = int(time.time() * 1000)
        for name in list(names):
            text = frame(name, now, counter)
            if text is not None:
                await peer.send_text(text)
        await asyncio.sleep(0.2)


async def feeder(server: ScriptedWsServer, tasks: list[asyncio.Task[None]]) -> None:
    started = 0
    while True:
        while started < len(server.peers):
            tasks.append(asyncio.ensure_future(serve_peer(server.peers[started])))
            started += 1
        await asyncio.sleep(0.05)


async def main() -> None:
    fstream = ScriptedWsServer()
    dstream = ScriptedWsServer()
    await fstream.start()
    await dstream.start()
    tasks: list[asyncio.Task[None]] = []
    feeders = [asyncio.ensure_future(feeder(fstream, tasks)), asyncio.ensure_future(feeder(dstream, tasks))]
    try:
        with loopback_rig() as rig:
            for fake, routes in (
                (rig.futures, {
                    "/fapi/v1/time": "server_time.json",
                    "/fapi/v1/exchangeInfo": "exchange_info_fapi.json",
                    "/fapi/v1/depth": "depth_btcusdt_l100.json",
                    "/fapi/v1/klines": "klines_btcusdt_1m_last40.json",
                    "/fapi/v1/ticker/bookTicker": "book_tickers_fapi.json",
                    "/fapi/v1/premiumIndex": "premium_index_fapi.json",
                    "/fapi/v1/tradingSchedule": "trading_schedule.json",
                }),
                (rig.coin_m, {
                    "/dapi/v1/exchangeInfo": "exchange_info_dapi.json",
                    "/dapi/v1/depth": "depth_btcusd_perp_l5.json",
                    "/dapi/v1/klines": "klines_btcusd_perp_1m_l3.json",
                    "/dapi/v1/ticker/bookTicker": "book_tickers_dapi.json",
                    "/dapi/v1/premiumIndex": "premium_index_dapi.json",
                }),
            ):
                for path, name in routes.items():
                    body = raw_body(name)
                    fake.route(path, lambda _r, body=body: Reply(body=body))
            read = production_read_settings().model_copy(update={"futures_origin": rig.futures.origin, "coin_m_origin": rig.coin_m.origin})
            wiring = BinanceMarketWiring(
                production_market_config(), read,
                stream_origins={StreamHost.FSTREAM: fstream.origin, StreamHost.DSTREAM: dstream.origin},
                allow_plaintext_loopback=True,
            )
            t0 = time.time()
            async with wiring.runtime(SystemClock()) as runtime:
                facts = await collect_market_facts(runtime, CheckPlan(symbols=("BTCUSDT", "BTCUSD_PERP")), 4)
            print("elapsed", round(time.time() - t0, 1))
            report = evaluate_market_check(facts)
            print("\n".join(check_report_lines(facts, report, show_all=False)[:60]))
            print("fstream requests", [r.path for r in fstream.requests])
            print("dstream requests", [r.path for r in dstream.requests])
            for server in (fstream, dstream):
                for peer in server.peers:
                    print(peer.request.path, [m for m in peer.received if isinstance(m, str)][:6])
    finally:
        for task in feeders + tasks:
            task.cancel()
        await asyncio.gather(*feeders, *tasks, return_exceptions=True)
        await fstream.stop()
        await dstream.stop()


asyncio.run(main())
gc.collect()
