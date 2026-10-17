import asyncio, gc, socket
from websockets.asyncio.server import serve
from websockets.asyncio.client import connect

async def _leaky():
    async def handler(ws):
        await asyncio.sleep(0.2)
    async with serve(handler, "127.0.0.1", 0) as server:
        port = server.sockets[0].getsockname()[1]
        ws = await connect(f"ws://127.0.0.1:{port}")
        return ws  # leaked on purpose: never closed

def test_a_leaks_a_connection():
    ws = asyncio.run(_leaky())
    del ws

def test_b_innocent_test_after_a_leak():
    gc.collect()
    assert True

def test_c_leaks_a_raw_socket():
    s = socket.socket()
    del s
    gc.collect()

def test_d_pending_task_destroyed():
    async def main():
        async def forever():
            await asyncio.sleep(100)
        asyncio.get_running_loop().create_task(forever())   # never awaited, never cancelled
    asyncio.run(main())
    gc.collect()

def test_e_coroutine_never_awaited():
    async def f():
        return 1
    f()
    gc.collect()

def test_f_clean():
    async def main():
        async def handler(ws):
            await ws.send("hi")
        async with serve(handler, "127.0.0.1", 0) as server:
            port = server.sockets[0].getsockname()[1]
            async with connect(f"ws://127.0.0.1:{port}") as ws:
                assert await ws.recv() == "hi"
    asyncio.run(main())
    gc.collect()
