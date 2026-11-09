from __future__ import annotations
import asyncio, contextlib, hashlib, io, json, platform, queue, socket, sys, threading, weakref
from asyncio import selector_events, transports
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from types import CodeType, FrameType, FunctionType
Q=Path(__file__).parent
exec(compile((Q/"HELPER.pyfrag").read_text(encoding="utf-8"),str(Q/"HELPER.pyfrag"),"exec"),globals())
before=tuple(sys.monitoring.get_tool(i) for i in range(6))
async def actual_loopback() -> None:
    accepted=[]
    ready=asyncio.Event()
    class Peer(asyncio.Protocol):
        def connection_made(self, transport):
            accepted.append(transport)
            ready.set()
    loop=asyncio.get_running_loop()
    server=await loop.create_server(Peer,"127.0.0.1",0)
    client=None
    try:
        port=server.sockets[0].getsockname()[1]
        client,_protocol=await loop.create_connection(asyncio.Protocol,"127.0.0.1",port)
        await asyncio.wait_for(ready.wait(),timeout=5)
        assert type(client) is selector_events._SelectorSocketTransport
        assert all(type(t) is selector_events._SelectorSocketTransport for t in accepted)
    finally:
        if client is not None:client.close()
        for transport in accepted:transport.close()
        server.close()
        await server.wait_closed()
        for _ in range(5):await asyncio.sleep(0)
        accepted.clear()
outputs=[]
for inject in [False,True]:
    failure=RuntimeError("HOST_ORIGINAL_FAILURE")
    buffer=io.StringIO()
    watch=_TransportWatch()
    try:
        with _transport_diagnostics(watch):
            asyncio.run(actual_loopback(),loop_factory=asyncio.SelectorEventLoop)
            if inject:raise failure
    except RuntimeError as caught:
        assert inject and caught is failure
    assert watch.report is not None and watch.retired
    assert watch.contexts==[] and watch.rows==[]
    raw="NATIVE_PRICE_TRANSPORT_DIAG "+json.dumps(watch.report,sort_keys=True)+"\n"
    (Q/("HOST_EXCEPTION.log" if inject else "HOST_HEALTHY.log")).write_text(raw,encoding="utf-8")
    records=[json.loads(line.split(" ",1)[1]) for line in raw.splitlines() if line.startswith("NATIVE_PRICE_TRANSPORT_DIAG ")]
    assert len(records)==1,raw
    report=records[0]
    assert report["contexts"]>=2,report
    assert report["grade"]=="METADATA_ONLY",report
    assert report["unclosed_rows"]==[],report
    assert report["deallocator_events"]>=2,report
    assert report["tools_restored"] and tuple(sys.monitoring.get_tool(i) for i in range(6))==before
    outputs.append({"actual_selector_loopback":True,"injected_original_exception_preserved":inject,"metadata":report})
# Actual two-loop ownership classification: keep owned resources open only during metadata sampling.
server_loop=asyncio.SelectorEventLoop()
client_loop=asyncio.SelectorEventLoop()
server_thread=threading.Thread(target=server_loop.run_forever)
client_thread=threading.Thread(target=client_loop.run_forever)
server_thread.start();client_thread.start()
accepted=[];ready=threading.Event();server=None;client=None
class LivePeer(asyncio.Protocol):
    def connection_made(self, transport):
        accepted.append(transport);ready.set()
async def make_server():return await server_loop.create_server(LivePeer,"127.0.0.1",0)
async def make_client(port):return (await client_loop.create_connection(asyncio.Protocol,"127.0.0.1",port))[0]
async def close_client():
    if client is not None:client.close()
    for _ in range(3):await asyncio.sleep(0)
async def close_server():
    for transport in accepted:transport.close()
    if server is not None:
        server.close();await server.wait_closed()
    for _ in range(3):await asyncio.sleep(0)
try:
    watch=_TransportWatch()
    with _transport_diagnostics(watch):
        server=asyncio.run_coroutine_threadsafe(make_server(),server_loop).result(5)
        port=server.sockets[0].getsockname()[1]
        client=asyncio.run_coroutine_threadsafe(make_client(port),client_loop).result(5)
        assert ready.wait(5)
    live=watch.report
    assert live["grade"]=="METADATA_ONLY",live
    assert live["alive_open_loop_excluded"]==1,live
    assert len(live["unclosed_rows"])==1,live
    row=live["unclosed_rows"][0]
    assert row["event"]=="postalive_open_nonpeer_loop" and row["allocation_linked"]
    assert row["state"]["loop_closed"] is False and row["state"]["server_accepted"] is False
    assert 1<=len(row["allocation_frames"])<=12
    assert watch.retired and watch.contexts==[] and watch.rows==[]
    assert tuple(sys.monitoring.get_tool(i) for i in range(6))==before
    outputs.append({"actual_foreign_accepted_server_excluded":True,"actual_foreign_client_not_excluded":True,"bounded_live_allocation_join":True})
finally:
    asyncio.run_coroutine_threadsafe(close_client(),client_loop).result(5)
    asyncio.run_coroutine_threadsafe(close_server(),server_loop).result(5)
    client_loop.call_soon_threadsafe(client_loop.stop);server_loop.call_soon_threadsafe(server_loop.stop)
    client_thread.join(5);server_thread.join(5)
    assert not client_thread.is_alive() and not server_thread.is_alive()
    client_loop.close();server_loop.close();accepted.clear()

result={"grade":"HOST_STDLIB_API_AND_HEALTHY_RESOURCE_PREFLIGHT_ONLY_NO_NATIVE_PERMISSION","python":platform.python_version(),"helper_sha256":hashlib.sha256((Q/"HELPER.pyfrag").read_bytes()).hexdigest(),"original_init_code":{ "filename":selector_events._SelectorSocketTransport.__init__.__code__.co_filename,"function":selector_events._SelectorSocketTransport.__init__.__code__.co_name,"line":selector_events._SelectorSocketTransport.__init__.__code__.co_firstlineno},"original_del_code":{"filename":selector_events._SelectorTransport.__del__.__code__.co_filename,"function":selector_events._SelectorTransport.__del__.__code__.co_name,"line":selector_events._SelectorTransport.__del__.__code__.co_firstlineno},"actual_cases":outputs,"no_project_or_test_imports_no_gc_call":True,"no_warnings_suppression_no_observed_transport_forced_close":True}
(Q/"HOST_API.json").write_text(json.dumps(result,indent=2)+"\n",encoding="utf-8")
print(json.dumps(result,indent=2))
