#!/usr/bin/env python3
"""Offline, read-only model of websockets 17.2 incoming callback batches.

Run from repository root on Linux; --layout router supports reviewed SSH stdin.
No transport, TLS, JSON/feed/Sink processing, live locks, or output files are used.
Chunk sizes are models, not observations of the router's received socket chunks.
"""
from __future__ import annotations

import argparse
import ast
import asyncio
import hashlib
import json
import logging
import math
import os
from pathlib import Path
import platform
import statistics
import sys
import time

sys.dont_write_bytecode = True
SOURCE_SHA = "11fcb86edca074988715b1220c178aac3abe9f1ad88d878cbeb4aa7d50a5001a"
FRAME_SHA = "00b256ff8626431c1b7fac00c90cef3513b10e6d16d3e31bac5cb7a3ce1e8c7f"
PACKAGE_PINS = {'__init__.py': {'local_observed': 'bd01cfe46e2bb4a0d712948564b3e7cbf89d8dba085afe6bffd6c05617625661', 'native_observed': 'ce6042263ec421ae99244403a787487739dfcc025403c756e35fa3ec49be4034'}, '__main__.py': {'local_observed': '87542982f474f2d3ba4df407bb248a2a04224155d522841128b131e6c561b7f3', 'native_observed': 'c2ee4ddb093c9af060cafaf68219907f8a6b7b301ed3f8bea75db7555adec987'}, 'asyncio/__init__.py': {'local_observed': 'e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855', 'native_observed': 'e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855'}, 'asyncio/client.py': {'local_observed': '4d84c21188ac74f46e1e5173114604922f315b794d813e90fe23ac897e430ade', 'native_observed': '581192ec6ae3781ac4968b6ec38e64502ff1acfe38f72ba2a7d4c2066d7216b1'}, 'asyncio/connection.py': {'local_observed': 'c3aca0018eefa58877776e71653ba904dd3a1d156b2f6d36c1feec63c8a7b58c', 'native_observed': 'f2eb6ad56371fab33839a7ad2694e4b5610bea839bf92ae1f76e6d0a63f1e346'}, 'asyncio/messages.py': {'local_observed': '9d44c84b9aa3ea4d38dc0fedebd8ffe37424952c145ee8436c180c0122505178', 'native_observed': 'bc13ddf7722e2f72c4d0e4b179a202223cefca886de7792687efd9868f9b1b35'}, 'asyncio/router.py': {'local_observed': '2dc9666b20c5f277a9d9207d1d48cef433483fb7b85ea76dba462f3d2928fcb4', 'native_observed': '2453543482e4001e4ff5fb7a3cba2035a66aea9f765b3d7dbc89717f1d434e58'}, 'asyncio/server.py': {'local_observed': '466aca91cc347eae902817bce0e0ebdfe644f8974ed319154173760182014fab', 'native_observed': 'f5aab916ff9bf604c77c8635879e80e223489ba05eaf921002471d5421316373'}, 'auth.py': {'local_observed': '359eb4ce8135d309256e8047ce3e16a1ff69895074f633b56c39ff28737c65c1', 'native_observed': '53f2709a7e7d65143a11e7293af322cd0086fd96c0be051fd6293b85a6510b77'}, 'cli.py': {'local_observed': '7913589bc536fc92cafd9da71b0988d8171752b3f459a25abeb216e06d2867d4', 'native_observed': '7d87f462aad6231fe224303e45675cce1e6f8cef69e99c59be613beb56d4420d'}, 'client.py': {'local_observed': 'b5581a1479ec870ea6189a6bc98dc10e0c6dbe1d376b9803026051113339d417', 'native_observed': 'eaf4e66220a92297bc794adc98494e63ea0aae21fa394c72a7e846a535af3cc7'}, 'connection.py': {'local_observed': 'b88462e63792df35485aaf037040c93e8bacad835322d3ded22a0ac41af684eb', 'native_observed': '38b88c56435ddb9ffceac07c43b0ab0b00685f2f6703438281d80b440f16511f'}, 'datastructures.py': {'local_observed': '19f695b1e051970619d9f095264b806efde69b4f88b6d204c4f046a5d325b213', 'native_observed': '5c64efbe015d6527af355fd3ebe2e8f83c66d951f125c80a9789750cd43a7d4f'}, 'exceptions.py': {'local_observed': 'ec45a158ca464bb8f23942d32f8f8a77bdb60b253ce433f2db09d327e68e1c17', 'native_observed': 'b69d3f132a907ddec260d3879b102278e1fc11df4f49016dd7c7be0ae45e4ce6'}, 'extensions/__init__.py': {'local_observed': '1dd41a4213959024794495512971b95e66fa70ca4084b68a8118a4611cceeb81', 'native_observed': '42466cc5a255965552a75ba1743e6e3c689b75bc7fd3dd46ad555f4b92d7729c'}, 'extensions/base.py': {'local_observed': '25ed553011eaeff82aab989db02a8c3c3f3b088ea6ef3a434918ff9422f7ed17', 'native_observed': '24d7f2939e370bb56e3c7d103a86e2a8aa06af38c920b8deeaccf920bbce3e5e'}, 'extensions/permessage_deflate.py': {'local_observed': '1e813c772759dc683312ff5668e78b57047c10636e476adedaad807f2115b37c', 'native_observed': 'd97d5fdd3e47b8e4176d89e61d7f8c937ab5b76d67f94fc585f8d2ea81c189bc'}, 'frames.py': {'local_observed': '72455441a27556d7e8f9d64ec4e06e8d2ee3691723cef8cc333240ef8fe6259d', 'native_observed': '62cb106e8c23dbadf19bb5e74006a18dc4650381ddcb5592058b61b1fc7c10fb'}, 'headers.py': {'local_observed': 'd9715b504d01cc421fb41476292db281e491218ccf07e6beab7e637dd719d4c0', 'native_observed': 'c909cf963559c15d7f57ea4e49128d2c6feef36ef0142d61ef671c8a88dc43c3'}, 'http11.py': {'local_observed': '681ade14a00a4028d759065da882f024732bd40e2300ab95c17d460cae06b095', 'native_observed': 'b4b56e36f3400f0b7c775ba2e4a305299099313b49e82a9766f7a880b68f6dfd'}, 'imports.py': {'local_observed': 'a05756931ca98ff762baa9de46e0393961172cc43aa40b63fab2aa154e8f99d8', 'native_observed': '4ff07d4d4987a1c78a310f8f36985d410007d97771031c1240d790120a882e41'}, 'legacy/__init__.py': {'local_observed': '552e6644fee84b791709c5d7ec5def3d42e65cf162e1573229b9eff0b935f0c6', 'native_observed': 'c10e7344810d1944bfe5e28d017f42444ef1d53c0a6a92a29ab40515637d4b1b'}, 'legacy/auth.py': {'local_observed': 'c082c8244dbc62c40a99071674f33399d33fd12c3aef876a528d971aac94bc7e', 'native_observed': '0dc41c09279578ff7725c1fcbc5584d072092fe5fe7f6dcb6740ec2696afd52a'}, 'legacy/client.py': {'local_observed': '3bb5ca404fc2d27ad35bb489c6ccbcae2290eb4997cebac8c182ee97b3412490', 'native_observed': 'e6826ead47333dd7578bc45d7b97c0da10f7578a67bfffd9eb8a514573fa1c1b'}, 'legacy/exceptions.py': {'local_observed': '2abbd4108df50d466cde097a33e43e760b129ec317cd4fdb0d1b8753a01c29b7', 'native_observed': '562123a684f4f5fcf1fd9a9fd1a3460d5b510cd8d768ec3481d0ad6b72e48c57'}, 'legacy/framing.py': {'local_observed': '851d410734f850c97fd733a6966d6d3e376d7e71d30213debd1158104fbd8ad7', 'native_observed': '6f4c0cc7cdd74c85d56683bad299770226ca1db4250dbeeb040ca114491a3029'}, 'legacy/handshake.py': {'local_observed': '091471909f7a4c8816ba83082f48a89788e9e17ee594c03c6ee5f881fa344b01', 'native_observed': 'd8dcebe40376c6f0c2e4474d3fe901de539cac069436562e8fffa1aff8efee93'}, 'legacy/http.py': {'local_observed': '8b7788f06c6384c2bfc9ddc450d5cd9461f3573180abfb36471ac1bad7ad7f6d', 'native_observed': 'e51bb9a87d5dc09f440c0879f82089688eca021ae4e63edf554ffadf2e4a7de2'}, 'legacy/protocol.py': {'local_observed': 'a7620b86be67227ad19ca3c312d6ad8156166a6138fc8b4dfe43f4e3f6861f85', 'native_observed': 'dcc4e1d7ed24b564ad4425f4d252d5ebd80bcc5ffd8009fc60b144fdb664cd8c'}, 'legacy/server.py': {'local_observed': 'e347e0b21935493c18ed9e062d598191112ccd05739ce0af9da17f889e8f515c', 'native_observed': '8529389c54ec23778c45bbb925c2388177a2f546f0d3b452ad28ed2f878cda07'}, 'protocol.py': {'local_observed': '3ad66833a0e1f291778a3b3d0046ca95449ce00fac6c99ef4d3011924d8269f7', 'native_observed': 'dc7b8204c2d324cc69f491dde49301aad4c5f384ac636f62b871f4cb39ee0ff4'}, 'proxy.py': {'local_observed': '6aea9e19de47d4b994d5fa68b9aec494a308b5ce7ae5ec1477b76496478acb88', 'native_observed': '83276f75aa0972dc7219166e91dd6f2a29aec65e046214f579ef5a3c7aa39193'}, 'server.py': {'local_observed': '675d2d99eb2ac4d8fd2e12a5edc648bf54000899db533057a23adb4e73a759d0', 'native_observed': 'ee41092f540414ef294c1f74c0fe1f51b9336060dc6e44daee34ef762499b509'}, 'streams.py': {'local_observed': 'a4fe79fffc569fac6e402b9dd2e0a39c117f6caba5b7fe00948b418ed9c4ecde', 'native_observed': 'ac9ac33522fd872dc42587353c51e3631e2b75dd6f10b0ae6b40b074588737ff'}, 'sync/__init__.py': {'local_observed': 'e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855', 'native_observed': 'e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855'}, 'sync/client.py': {'local_observed': '6e68a27ad7d3f1a07aae61cb859ebf51a6e188b7a4ea34f71600d3e9b74b7cb0', 'native_observed': '0265d98a4c558359b7f727e5d4ebe6f4a637c5a4dfcd7797350dfacaf60c1ea4'}, 'sync/connection.py': {'local_observed': '0602f777ee69b9f2e33a95d492600a474ca9afeec8f080b3153e8dcd1ba5d4ac', 'native_observed': 'dd9c4c859f4fcc8ccaccd168f02efc24b2567e39e1d10ccf78c93a87f94fe044'}, 'sync/messages.py': {'local_observed': '48a0f570c02b63f0a4876c05c7427ccb2107362328f52a1f25e197d39a9ec05c', 'native_observed': 'abc2b5bf176ba959356ef9f7cd6d49c74f5395a908592c9870e1c2eee7854269'}, 'sync/router.py': {'local_observed': '09160d33f01c0409331e993099dc170212dae46b172f9139bd34818ba62574db', 'native_observed': 'c0e180bc66cac17caa98d1050425993f77da1efcbfd8c28deced977842fc9c62'}, 'sync/server.py': {'local_observed': '58f00b6f23f03a8a276db678b79cda1dfafe716dd9e894f005b0a7d7b66fe2d4', 'native_observed': 'a316c9f5bb35f1264e636b9256b4e176d2cef06386c88279838c8541cabe5858'}, 'sync/utils.py': {'local_observed': '260415c4efcd7105d977c9ba843797a5243fb8de86605f2ef572c767b9acbf79', 'native_observed': '4ed5be9dc605bc99a2496da03bcea7804d8156c9e705d2fee07f3c91634361b8'}, 'trio/__init__.py': {'local_observed': 'e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855', 'native_observed': 'e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855'}, 'trio/client.py': {'local_observed': 'a74957f02542a14dc4a0f300c86d8c1ddd5c4bb1ef53554773639ac0fe26bb74', 'native_observed': '951e2e225679024d6027c09b720f371b7a773db90ed3400c2500ae9f9d8505b6'}, 'trio/connection.py': {'local_observed': '3baf491157818d17cf2464f7c84b00e7df7ecc1dc56f4ca625f322bb3f14f601', 'native_observed': 'd571c39156caddefccf75a4e186798793d286b350ce4d8ea1cea30d0590dae06'}, 'trio/messages.py': {'local_observed': '26f8a48ccffec97fdc88956c9768d956c02902ed2712f9575121200ab402e09e', 'native_observed': '4a66c0d64fe58c41ae10764d2741cf0def3ea231ed313897191db41eb3c9b8a9'}, 'trio/router.py': {'local_observed': '5eb52cc4788dfbaa98fb400716890aaf3b41a7d15c49158604dde8167ffc7612', 'native_observed': 'a992fdfb8e268bd48e393194dc22c13ee68237369f406a99f9f265f61569bfeb'}, 'trio/server.py': {'local_observed': '32ac1b3aaaa0e1474988ef2d55ebf5ad758dfad014be014b87d8e81f574353a2', 'native_observed': '0275d2a1425c780c854caa937060db6a3ac406ddaf9033289305af5925d4bb7f'}, 'trio/utils.py': {'local_observed': '38260cefa3642aadf684a9aed42f4b89b36b510eaca40045c331d5402d9015c1', 'native_observed': '035d8d6143ce8d06a21aeb1a938de85b33c8702c618a429390024b5ed649bdc6'}, 'typing.py': {'local_observed': 'bda5ea8befde85f958205bc44da4e3a7fed041a59054b50d4909eefc9f44e420', 'native_observed': '72ef3d9ff5d05e7a3f83da8fa459a12db6f39c4f8c2956b3500a30b36bb926a5'}, 'uri.py': {'local_observed': 'a61c063be6a02441ae4c538af17cc2be33f5d77d8d887d7229d6b15e239e5415', 'native_observed': '4cd1600ef343a207c44b0fbbf17f140e487da49174dda7be76e8eda7113c04eb'}, 'utils.py': {'local_observed': '0ec2ec5234f58544965e366be5ad60331cbe89c53275c5d02fc78e9f4470a22e', 'native_observed': '59db6c876a908872eb5d40449e9dcb6ad30b253663076084adb78e16fadd5ef1'}, 'version.py': {'local_observed': 'c2b049a0901c0cbe27e6a1588ff3c9332c724c3f14f734ebef2d366c9262f4e5', 'native_observed': '15757e2221681ad967e40fe2e5a612a46bdb4c11a25948114aca2ba4dbfcde1a'}}
CHUNK_SIZES = (4096, 16384, 65536, 262144)
MAX_INPUT_BYTES = 25 * 1024 * 1024


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def deny_mutation(event: str, args: tuple) -> None:
    if event in {"socket.connect", "socket.connect_ex", "socket.bind", "socket.getaddrinfo",
                 "socket.sendto", "subprocess.Popen", "os.system", "os.remove", "os.rename",
                 "os.rmdir", "os.mkdir", "os.link", "os.symlink", "os.truncate"}:
        raise RuntimeError(f"offline/read-only guard refused {event}")
    if event == "open":
        mode, flags = args[1], args[2]
        if (isinstance(mode, str) and any(c in mode for c in "wax+")) or (
            isinstance(flags, int) and flags & (os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC | os.O_APPEND)
        ):
            raise RuntimeError("offline/read-only guard refused writable open")


def read_pinned(path: Path, expected: str) -> bytes:
    size = path.stat().st_size
    if not 0 < size <= MAX_INPUT_BYTES:
        raise ValueError(f"input size outside bound: {path}")
    raw = path.read_bytes()
    if sha(raw) != expected:
        raise ValueError(f"pinned bytes differ: {path}")
    return raw


def source_options(source: bytes) -> dict:
    tree = ast.parse(source)
    matches = [n.value for n in tree.body if isinstance(n, ast.Assign)
               and any(isinstance(t, ast.Name) and t.id == "WS_OPTIONS" for t in n.targets)]
    if len(matches) != 1:
        raise ValueError("WS_OPTIONS assignment ambiguous")
    options = eval(compile(ast.Expression(matches[0]), "<pinned WS_OPTIONS>", "eval"), {"__builtins__": {}})
    expected = {"open_timeout": 20, "close_timeout": 5, "max_size": 2**22,
                "ping_interval": 20, "ping_timeout": 20, "compression": None}
    if options != expected:
        raise ValueError("reviewed connection configuration changed")
    return options


def source_variant(rel: str, raw: bytes) -> dict:
    digest = sha(raw)
    matched = [label for label, expected in PACKAGE_PINS[rel].items() if digest == expected]
    if not matched:
        raise ValueError(f"websockets Python source differs: {rel}; actual_sha256={digest}")
    return {"sha256": digest, "observed_variants": matched, "bytes": len(raw),
            "CRLF": raw.count(b"\r\n"), "LF": raw.count(b"\n")}


def load_package() -> dict:
    # Docker mounts the real installed Python sources at /vendor. On Windows,
    # the existing project environment supplies them; native uses its install.
    candidates = [Path("/vendor"), Path.cwd() / ".venv/Lib/site-packages"]
    for root in candidates:
        if (root / "websockets/version.py").is_file():
            sys.path.insert(0, str(root))
            break
    import websockets
    if websockets.__version__ != "17.2":
        raise ValueError("requires installed websockets 17.2")
    root = Path(websockets.__file__).resolve().parent
    # Validate every pinned Python module, including modules imported later.
    validated = {rel: source_variant(rel, (root / rel).read_bytes()) for rel in PACKAGE_PINS}
    from websockets.asyncio.client import ClientConnection
    from websockets.client import ClientProtocol
    from websockets.datastructures import Headers
    from websockets.frames import Frame, TEXT
    from websockets.http11 import Response
    from websockets.protocol import OPEN
    from websockets.uri import parse_uri
    return dict(ClientConnection=ClientConnection, ClientProtocol=ClientProtocol,
                Headers=Headers, Frame=Frame, TEXT=TEXT, Response=Response, OPEN=OPEN,
                parse_uri=parse_uri, package_root=root, validated_sources=validated)


def loaded_modules() -> dict:
    result = {}
    for name, mod in sorted(sys.modules.items()):
        if name == "websockets" or name.startswith("websockets."):
            path = getattr(mod, "__file__", None)
            if path:
                p = Path(path)
                result[name] = {"file": str(p), "bytes": p.stat().st_size, "sha256": sha(p.read_bytes())}
    return result


def captured_texts(bundle: bytes, limit: int | None = None) -> list[str]:
    rows = json.loads(bundle)["venues"]["binance"]["frames"]
    if len(rows) != 13781:
        raise ValueError("unexpected genuine Binance capture count")
    for i, row in enumerate(rows):
        if row["source_index"] != i or sha(row["raw"].encode()) != row["sha256"]:
            raise ValueError("capture order/payload checksum differs")
    return [r["raw"] for r in rows[:limit]]


class FakeTransport:
    """Only flow control and empty protocol writes; never a socket."""
    def __init__(self):
        self.paused = False
        self.pauses = self.resumes = 0
        self.writes = []
        self.limits = None

    def pause_reading(self):
        if self.paused:
            raise AssertionError("duplicate pause")
        self.paused = True
        self.pauses += 1

    def resume_reading(self):
        if not self.paused:
            raise AssertionError("resume without pause")
        self.paused = False
        self.resumes += 1

    def set_write_buffer_limits(self, high, low):
        self.limits = (high, low)

    def write(self, data):
        self.writes.append(bytes(data))

    def is_closing(self):
        return False


def connection(api: dict, options: dict):
    # The HTTP upgrade is intentionally bypassed with initial OPEN state and a
    # response marker. The real post-handshake parser/callback/queue/recv remain.
    protocol = api["ClientProtocol"](
        api["parse_uri"]("wss://fstream.binance.com/public/stream?streams=model"),
        state=api["OPEN"], max_size=options["max_size"], extensions=None,
        logger=logging.getLogger("callback-model"))
    conn = api["ClientConnection"](protocol, ping_interval=options["ping_interval"],
                                   ping_timeout=options["ping_timeout"], close_timeout=options["close_timeout"])
    conn.response = api["Response"](101, "Switching Protocols", api["Headers"]())
    transport = FakeTransport()
    conn.connection_made(transport)
    if (conn.recv_messages.high, conn.recv_messages.low) != (16, 4):
        raise AssertionError("default production queue watermarks changed")
    if protocol.extensions:
        raise AssertionError("compression unexpectedly enabled")
    return conn, transport


def describe(values: list[float]) -> dict:
    seq = sorted(values)
    return {"n": len(seq), "median": statistics.median(seq),
            "p99": seq[max(0, math.ceil(len(seq) * .99) - 1)], "max": seq[-1]}


async def timed_callback(conn, data: bytes) -> tuple[dict, int]:
    loop = asyncio.get_running_loop()
    done = loop.create_future()
    armed = time.perf_counter_ns()

    def due():
        done.set_result(time.perf_counter_ns())

    loop.call_at(loop.time(), due)
    cpu = time.process_time_ns()
    start = time.perf_counter_ns()
    conn.data_received(data)
    finish = time.perf_counter_ns()
    cpu_elapsed = time.process_time_ns() - cpu
    queued = len(conn.recv_messages.frames)
    dispatched = await done
    resumed = time.perf_counter_ns()
    return {"callback_wall_ms": (finish - start) / 1e6,
            "callback_cpu_ms": cpu_elapsed / 1e6,
            "due_timer_dispatch_ms": (dispatched - armed) / 1e6,
            "due_timer_task_wake_ms": (resumed - armed) / 1e6}, queued


async def case(api: dict, options: dict, texts: list[str], chunk_bytes: int, repeat: int) -> dict:
    if chunk_bytes not in CHUNK_SIZES or not 1 <= repeat <= 3:
        raise ValueError("unreviewed workload bound")
    stream = b"".join(api["Frame"](api["TEXT"], text.encode()).serialize(mask=False) for text in texts)
    metrics = {k: [] for k in ("callback_wall_ms", "callback_cpu_ms", "due_timer_dispatch_ms", "due_timer_task_wake_ms")}
    records = []
    for iteration in range(repeat):
        conn, transport = connection(api, options)
        got = []
        queue_max = 0
        callbacks = 0
        max_bytes = 0
        run_cpu = time.process_time_ns()
        run_start = time.perf_counter_ns()
        for offset in range(0, len(stream), chunk_bytes):
            if transport.paused:
                raise AssertionError("model fed data while paused")
            chunk = stream[offset:offset + chunk_bytes]
            stat, queued = await timed_callback(conn, chunk)
            queue_max = max(queue_max, queued)
            callbacks += 1
            max_bytes = max(max_bytes, len(chunk))
            for key, value in stat.items():
                metrics[key].append(value)
            # Drain only complete messages already queued by this callback.
            # Partial wire frames remain in the real protocol reader.
            for _ in range(queued):
                got.append(await conn.recv())
        elapsed = (time.perf_counter_ns() - run_start) / 1e9
        cpu_s = (time.process_time_ns() - run_cpu) / 1e9
        if got != texts or conn.protocol.parser_exc or conn.recv_exc or transport.writes:
            raise AssertionError("payload/order/count/parser/output audit failed")
        if conn.protocol.reader.buffer or len(conn.recv_messages.frames) or transport.paused:
            raise AssertionError("unconsumed input/frames or unbalanced flow control")
        if transport.pauses != transport.resumes:
            raise AssertionError("flow control counts differ")
        records.append({"iteration": iteration, "frames_expected": len(texts), "frames_received": len(got),
                        "payload_order_exact": True, "callbacks": callbacks, "largest_callback_bytes": max_bytes,
                        "max_queued_frames_after_callback": queue_max, "queue_high": 16, "queue_low": 4,
                        "pause_reading_calls": transport.pauses, "resume_reading_calls": transport.resumes,
                        "unexpected_writes": len(transport.writes), "elapsed_s": elapsed, "cpu_s": cpu_s})
    return {"model_chunk_bytes": chunk_bytes, "wire_bytes": len(stream), "wire_sha256": sha(stream),
            "payload_sequence_sha256": sha(b"\n".join(t.encode() for t in texts)),
            "trials": records, "statistics_ms": {k: describe(v) for k, v in metrics.items()}}


async def run(api: dict, options: dict, texts: list[str], repeat: int) -> dict:
    conn, transport = connection(api, options)
    empty = {k: [] for k in ("callback_wall_ms", "callback_cpu_ms", "due_timer_dispatch_ms", "due_timer_task_wake_ms")}
    for _ in range(100):
        stat, queued = await timed_callback(conn, b"")
        assert queued == 0 and not transport.writes
        for key, value in stat.items():
            empty[key].append(value)
    cases = [await case(api, options, texts, size, repeat) for size in CHUNK_SIZES]
    return {"empty_callback_control_ms": {k: describe(v) for k, v in empty.items()}, "cases": cases}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--layout", choices=("local", "router"), default="local")
    parser.add_argument("--repeat", choices=(1, 3), type=int, default=3)
    parser.add_argument("--smoke", action="store_true", help="only first128 genuine frames")
    args = parser.parse_args()
    sys.addaudithook(deny_mutation)
    root = Path("/data/recorder") if args.layout == "router" else Path.cwd() / ".cache/recorder"
    source = read_pinned(root / "xv_tops.py", SOURCE_SHA)
    bundle = read_pinned(root / "xv_replay_frames.json", FRAME_SHA)
    options = source_options(source)
    texts = captured_texts(bundle, 128 if args.smoke else None)
    api = load_package()
    started = time.time_ns()
    cpu = time.process_time_ns()
    result = asyncio.run(run(api, options, texts, args.repeat))
    result.update({"schema": "websockets17-callback-model-v1", "started_rt_ns": started,
                   "finished_rt_ns": time.time_ns(), "probe_cpu_s": (time.process_time_ns() - cpu) / 1e9,
                   "python": sys.version, "platform": {"system": platform.system(), "release": platform.release()}, "machine": platform.machine(),
                   "source_sha256": SOURCE_SHA, "frame_bundle_sha256": FRAME_SHA,
                   "ws_version": "17.2", "ws_python_module_pins": PACKAGE_PINS,
                   "validated_ws_sources": api["validated_sources"],
                   "loaded_websockets_modules": loaded_modules(), "source_ws_options": options,
                   "model": {"data": "unchanged genuine captured Binance UTF-8 text messages",
                             "framing": "modelled one unmasked FIN TEXT frame per captured message; no compression",
                             "chunk_sizes_are_live_observations": False, "maximum_chunk_bytes": max(CHUNK_SIZES),
                             "timer": "already-due call_at timer armed immediately before each synchronous callback",
                             "consumer": "actual recv drains all completed messages between callbacks",
                             "http_upgrade": "bypassed by initial OPEN state and response marker",
                             "runtime_guards": "audit denies socket connection/bind/DNS, subprocesses and writable file opens"},
                   "limitations": ["No live socket/TLS chunk distribution, transport scheduling, TLS decryption or network measured.",
                                   "Modelled256KiB is not an actual callback upper bound; TLS may aggregate several reads into one callback.",
                                   "No production JSON parsing, feed logic, Sink/DayFile/fsync or application receive yield16 measured.",
                                   "No per-message wire fragmentation observed; reconstruction is an explicitly modelled framing.",
                                   "Timers are deliberately due before each callback; this models displacement, not live10ms sampler phase.",
                                   "Fake transport models only flowcontrol calls; all complete queued messages drained before next modelled callback.",
                                   "Local architecture and CPU differ from router unless this reviewed script is executed there.",
                                   "No live causality or acceptance result follows from these measurements; all retained live RED evidence remains."]})
    print(json.dumps(result, separators=(",", ":")))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
