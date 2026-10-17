"""Loopback-only check of websockets 17.2 behaviours that the T2 suite relies on."""
import asyncio

from websockets.asyncio.client import connect
from websockets.asyncio.server import serve
from websockets.exceptions import ConnectionClosed


async def main() -> None:
    async def handler(ws):  # type: ignore[no-untyped-def]
        await ws.send("one")
        await ws.send("two")
        await ws.close(1008)

    async with serve(handler, "127.0.0.1", 0, ping_interval=None) as server:
        port = server.sockets[0].getsockname()[1]
        async with asyncio.timeout(10):
            ws = await connect(f"ws://127.0.0.1:{port}/", ping_interval=None, proxy=None)
            await asyncio.sleep(0.3)  # everything has arrived, the close frame too
            print("state after close:", ws.state.name, "close_code", ws.close_code)
            got = []
            try:
                while True:
                    got.append(await ws.recv())
            except ConnectionClosed as exc:
                print("queued before fault:", got, "| exc", type(exc).__name__, "rcvd", exc.rcvd.code if exc.rcvd else None)
            try:
                await ws.recv()
            except ConnectionClosed as exc:
                print("second recv raises again:", type(exc).__name__)
            try:
                await ws.send("x")
            except ConnectionClosed as exc:
                print("send after close:", type(exc).__name__)
            await ws.close()

    # cancel safety: cancel a recv racing a delivery, nothing lost
    async def handler2(ws):  # type: ignore[no-untyped-def]
        for n in range(12):
            await ws.send(f"m{n}")
        await ws.wait_closed()

    async with serve(handler2, "127.0.0.1", 0, ping_interval=None) as server:
        port = server.sockets[0].getsockname()[1]
        async with asyncio.timeout(10):
            ws = await connect(f"ws://127.0.0.1:{port}/", ping_interval=None, proxy=None)
            got = []
            rounds = 0
            while len(got) < 12:
                task = asyncio.create_task(ws.recv())
                for _ in range(rounds % 3):
                    await asyncio.sleep(0)
                task.cancel()
                try:
                    got.append(await task)
                except asyncio.CancelledError:
                    pass
                rounds += 1
            print("cancel-safe:", got == [f"m{n}" for n in range(12)], "rounds", rounds)
            await ws.close()

    # close codes a server may send
    for code in (1000, 1001, 1008, 1011, 4001):
        async def handler3(ws, code=code):  # type: ignore[no-untyped-def]
            await ws.close(code)

        async with serve(handler3, "127.0.0.1", 0, ping_interval=None) as server:
            port = server.sockets[0].getsockname()[1]
            async with asyncio.timeout(10):
                ws = await connect(f"ws://127.0.0.1:{port}/", ping_interval=None, proxy=None)
                try:
                    await ws.recv()
                except ConnectionClosed as exc:
                    print("code", code, "->", exc.rcvd.code if exc.rcvd else None, type(exc).__name__)
                await ws.close()


asyncio.run(main())
