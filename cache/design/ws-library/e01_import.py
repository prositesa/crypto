import sys, time, json
base = set(sys.modules)
t0 = time.perf_counter()
import asyncio
t1 = time.perf_counter()
after_asyncio = set(sys.modules)
import ssl, zlib, urllib.request  # shared
t2 = time.perf_counter()
after_pre = set(sys.modules)
import websockets.asyncio.client as c
t3 = time.perf_counter()
after_client = set(sys.modules)
import websockets.asyncio.server as s
t4 = time.perf_counter()
after_server = set(sys.modules)
print(json.dumps({
 "asyncio_import_ms": round((t1-t0)*1e3,1),
 "ssl_zlib_urllib_ms": round((t2-t1)*1e3,1),
 "websockets.asyncio.client_ms": round((t3-t2)*1e3,1),
 "websockets.asyncio.server_ms_additional": round((t4-t3)*1e3,1),
}))
new_client = sorted(after_client - after_pre)
print("modules newly loaded by websockets.asyncio.client (beyond asyncio/ssl/zlib/urllib.request):", len(new_client))
print([m for m in new_client if not m.startswith("websockets")])
print("websockets modules:", len([m for m in new_client if m.startswith("websockets")]))
print(sorted(m for m in new_client if m.startswith("websockets")))
new_server = sorted(after_server - after_client)
print("additional for server:", new_server)
# third-party top-level packages loaded
tp = sorted({m.split(".")[0] for m in after_server if m.split(".")[0] not in sys.stdlib_module_names and not m.startswith("_")})
print("non-stdlib top-level modules after both:", tp)
print("python_socks importable:", __import__("importlib").util.find_spec("python_socks") is not None)
import websockets
print("speedups:", getattr(websockets, 'speedups', None))
from websockets import speedups
print("speedups module", speedups.__file__)
import websockets.frames as f
print("frames.apply_mask:", f.apply_mask.__module__ if hasattr(f,'apply_mask') else None)
