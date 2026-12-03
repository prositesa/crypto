"""SCOPE rules flag Step 1b scope-law breaches in src and accept the code Step 1b may contain."""

import ast
from collections.abc import Callable, Iterator
from pathlib import Path
from types import FunctionType
from typing import TYPE_CHECKING, cast

import pytest

from tests.architecture.rules import scope as scope_rule
from tests.architecture.rules.scope import (
    _STREAM_IDENTIFIER,
    _STREAM_WRITE_VERBS,
    BULK_VERBS,
    BULK_WORDS,
    LINUX_PORT_GRANTS,
    NETWORK_CALL_NAMES,
    NETWORK_MODULES,
    NOUN_FIRST_VERBS,
    NOUN_FIRST_WINDOW,
    PHASE_2_GRANTS,
    PHASE_2_PACKAGES,
    PHASE_3_BARRED_MODULES,
    PHASE_3_GRANTS,
    PHASE_3_PACKAGES,
    PHASE_3_PATH_PREFIXES,
    RESTRICTED_GRANT_RULES,
    SETTING_PHRASES,
    SETTING_VERBS,
    TRADE_NOUN_WINDOW,
    TRADE_NOUNS,
    TRADE_VERBS,
    Grant,
    _docstring_ids,
    _folded,
    _http_call_findings,
    _identifiers,
    _joined,
    _stream_literal_hit,
    apply_grants,
    names_phase,
    names_phase_one,
    new_restricted_grants,
    package_content_findings,
    scan_scope_law,
    unused_grants,
)
from tests.architecture.rules.scope_mv import MV_GRANTS
from tests.architecture.rules.sources import Violation, rules_of, scan_text

if TYPE_CHECKING:
    import re

# SCOPE-STREAM (Phase 3): one case for every alternative of the string pattern, for every exact
# HTTP write verb and for every kind of identifier. Each case must be flagged by SCOPE-STREAM and
# by no other rule (test_a_stream_snippet_is_flagged_by_the_stream_rule_alone).
STREAM_VIOLATING: list[tuple[str, str]] = [
    # (a) string constants without whitespace
    ("listenKey path", "PATH = '/fapi/v1/listenKey'\n"),
    ("listenkey lower case", "PATH = 'listenkey'\n"),
    ("listen_key with underscore", "FIELD = 'listen_key'\n"),
    ("listenKeyExpired event", "EVENT = 'listenKeyExpired'\n"),
    ("listenKey in an f-string part", "url = f'{base}/fapi/v1/listenKey'\n"),
    ("userDataStream", "METHOD = 'userDataStream.start'\n"),
    ("userdatastream lower case", "METHOD = 'userdatastream'\n"),
    ("user_data_stream", "KIND = 'user_data_stream'\n"),
    ("private stream path", "ROUTE = '/private/stream'\n"),
    ("private route alone", "ROUTE = '/private'\n"),
    ("ws-fapi host", "HOST = 'ws-fapi.example.org'\n"),
    ("order.place", "METHOD = 'order.place'\n"),
    ("order.modify", "METHOD = 'order.modify'\n"),
    ("order.cancel", "METHOD = 'order.cancel'\n"),
    ("order.status", "METHOD = 'order.status'\n"),
    ("order.cancel in upper case", "METHOD = 'ORDER.CANCEL'\n"),
    ("algoOrder method", "METHOD = 'algoOrder.place'\n"),
    ("account.position", "METHOD = 'account.position'\n"),
    ("session.logon", "METHOD = 'session.logon'\n"),
    # (a) the exact HTTP write verbs
    ("verb POST", "VERB = 'POST'\n"),
    ("verb PUT", "VERB = 'PUT'\n"),
    ("verb DELETE", "VERB = 'DELETE'\n"),
    ("verb PATCH", "VERB = 'PATCH'\n"),
    ("verb as a call argument", "request('POST')\n"),
    # (a) bytes constants are scanned like text
    ("bytes verb", "VERB = b'POST'\n"),
    ("bytes private path", "ROUTE = b'/private/stream'\n"),
    ("bytes listenKey", "FIELD = b'listenKey'\n"),
    ("bytes write path", "PATH = b'/fapi/v1/order'\n"),
    # (a) a chain of constants is folded before it is read
    ("folded verb", "VERB = 'PO' + 'ST'\n"),
    ("folded verb of three parts", "VERB = 'P' + 'O' + 'ST'\n"),
    ("folded listenKey", "KEY = 'listen' + 'Key'\n"),
    ("folded private path", "ROUTE = '/priv' + 'ate'\n"),
    ("folded write path", "PATH = '/fapi/v1/' + 'order'\n"),
    ("folded bytes verb", "VERB = b'PO' + b'ST'\n"),
    ("folded verb used as a key", "method = HttpMethod['PO' + 'ST']\n"),
    # (a) the REST write paths of the exchange (a path form only; reads are in STREAM_CLEAN)
    ("write path order", "PATH = '/fapi/v1/order'\n"),
    ("write path order test", "PATH = '/fapi/v1/order/test'\n"),
    ("write path batchOrders", "PATH = '/fapi/v1/batchOrders'\n"),
    ("write path allOpenOrders", "PATH = '/fapi/v1/allOpenOrders'\n"),
    ("write path leverage", "PATH = '/fapi/v1/leverage'\n"),
    ("write path marginType", "PATH = '/fapi/v1/marginType'\n"),
    ("write path countdownCancelAll", "PATH = '/fapi/v1/countdownCancelAll'\n"),
    ("write path algoOrder", "PATH = '/fapi/v1/algoOrder'\n"),
    ("write path positionMargin", "PATH = '/fapi/v1/positionMargin'\n"),
    ("write path of the COIN-M host", "PATH = '/dapi/v1/order'\n"),
    ("write path of the spot host", "PATH = '/api/v3/order'\n"),
    ("write path of version 2", "PATH = '/fapi/v2/leverage'\n"),
    ("write path without its prefix", "PATH = 'v1/order'\n"),
    ("write path in upper case", "PATH = '/FAPI/V1/ORDER'\n"),
    ("write path in an f-string part", "url = f'{base}/fapi/v1/order'\n"),
    ("write path with a query", "PATH = '/fapi/v1/order?symbol=BTCUSDT'\n"),
    # (a) the names of the write calls
    ("write name newOrder", "METHOD = 'newOrder'\n"),
    ("write name cancelAllOpenOrders", "METHOD = 'cancelAllOpenOrders'\n"),
    ("write name countdownCancelAll", "METHOD = 'countdownCancelAll'\n"),
    ("write name batchOrders", "METHOD = 'batchOrders'\n"),
    ("write name allOpenOrders", "METHOD = 'allOpenOrders'\n"),
    # (c) the HTTP write verbs as calls, in any case, on a receiver that is an HTTP client
    ("client post", "async def f() -> None:\n    await client.post('x')\n"),
    ("client put", "client.put(url)\n"),
    ("client patch", "client.patch(url)\n"),
    ("client delete", "client.delete(url)\n"),
    ("session post", "session.post(url)\n"),
    ("http put", "http.put(url)\n"),
    ("conn delete", "conn.delete(url)\n"),
    ("connection patch", "connection.patch(url)\n"),
    ("transport post", "transport.post(url)\n"),
    ("rest delete", "rest.delete(url)\n"),
    ("api put", "api.put(url)\n"),
    ("receiver with a prefix", "self._http_client.post(url)\n"),
    ("receiver that is an attribute chain", "self.exchange.client.delete(url)\n"),
    ("receiver that is a call", "get_client().post(url)\n"),
    ("receiver that is awaited", "async def f() -> None:\n    (await open_client()).delete(url)\n"),
    ("upper case method name", "client.POST(url)\n"),
    ("mixed case method name", "client.Delete(url)\n"),
    # (c) a write verb in any case handed to a request call
    ("request with a lower case verb", "client.request('post', url)\n"),
    ("request with a mixed case verb", "conn.request('Delete', url)\n"),
    ("request by keyword", "request(url, method='put')\n"),
    ("request with a bytes verb", "conn.request(b'patch', url)\n"),
    ("send with a verb", "session.send('Post', url)\n"),
    ("fetch with a verb", "fetch(url, method='delete')\n"),
    # (a) the separators of the names (Phase 3 review, scope finding F8)
    ("listen-key with a hyphen", "FIELD = 'listen-key'\n"),
    ("listen.key with a dot", "FIELD = 'listen.key'\n"),
    ("user-data-stream with hyphens", "KIND = 'user-data-stream'\n"),
    ("user.data.stream with dots", "KIND = 'user.data.stream'\n"),
    # (a) an f-string is read with its replacement fields empty (scope finding F8)
    ("listenKey glued by an empty field", "name = f'listen{x}Key'\n"),
    ("private path glued by an empty field", "route = f'/{x}private/stream'\n"),
    ("write path glued by an empty field", "path = f'/fapi/v1/{x}order'\n"),
    ("verb glued by an empty field", "verb = f'PO{x}ST'\n"),
    ("order method glued by an empty field", "method = f'order.{x}cancel'\n"),
    # (b) identifiers
    ("verb as an attribute", "method = HttpMethod.POST\n"),
    ("verb as a name", "method = DELETE\n"),
    ("verb as an enum member", "class Method:\n    PATCH = 1\n"),
    ("verb as an imported name", "from methods import PUT\n"),
    ("variable listen_key", "listen_key = 1\n"),
    ("variable listenKey", "listenKey = 1\n"),
    ("constant LISTEN_KEY", "LISTEN_KEY = 1\n"),
    ("variable userDataStream", "userDataStream = 1\n"),
    ("variable user_data_stream", "user_data_stream = 1\n"),
    ("variable userdatastream", "userdatastream = 1\n"),
    ("function name", "def renew_listenkey(): ...\n"),
    ("async function name", "async def keep_alive_listen_key(): ...\n"),
    ("class name", "class UserDataStream: ...\n"),
    ("attribute", "x = connection.listen_key\n"),
    ("attribute as a call", "connection.userDataStream()\n"),
    ("argument", "def f(listen_key: str) -> None: ...\n"),
    ("keyword argument", "f(listenkey=1)\n"),
    ("keyword-only argument", "def f(*, user_data_stream: int = 1) -> None: ...\n"),
    ("imported name", "from trader import user_data_stream\n"),
    ("import alias", "import json as listen_key\n"),
    ("dotted import", "import trader.listenKey\n"),
    ("from-import module", "from trader.userDataStream import x\n"),
    ("except alias", "try:\n    pass\nexcept OSError as listen_key:\n    raise\n"),
    ("global name", "def f() -> None:\n    global listen_key\n"),
    ("match mapping rest", "match x:\n    case {**user_data_stream}:\n        pass\n"),
    ("match star capture", "match x:\n    case [*listen_key]:\n        pass\n"),
    ("match as capture", "match x:\n    case 1 as listen_key:\n        pass\n"),
    ("type parameter", "def f[listen_key]() -> None: ...\n"),
    ("parameter specification", "def f[**listen_key]() -> None: ...\n"),
    ("type variable tuple", "def f[*user_data_stream]() -> None: ...\n"),
    ("class pattern keyword", "match x:\n    case Event(listen_key=k):\n        pass\n"),
    (
        "class pattern keyword of a stream",
        "match x:\n    case E(user_data_stream=k):\n        pass\n",
    ),
]

# What SCOPE-STREAM must leave alone: prose, docstrings, look-alikes and ordinary words.
STREAM_CLEAN: list[tuple[str, str]] = [
    ("docstring of a module", '"""/fapi/v1/listenKey"""\n'),
    ("docstring of a function", 'def f() -> None:\n    """/private"""\n'),
    ("docstring of an async function", 'async def f() -> None:\n    """userDataStream"""\n'),
    ("docstring of a class", 'class A:\n    """POST"""\n'),
    ("long docstring", '"""The listenKey of the user-data stream is never used."""\n'),
    ("prose with a listenKey", "MSG = 'No listenKey or stream code exists in Phase 2.'\n"),
    ("prose with a private path", "MSG = 'the /private route is refused'\n"),
    ("prose with a verb", "MSG = 'POST /fapi/v1/order'\n"),
    ("verb with a trailing space", "VERB = 'POST '\n"),
    ("string with a tab", "MSG = 'listenKey\\tx'\n"),
    ("string with a line break", "MSG = 'order.cancel\\nx'\n"),
    ("verb inside a longer token", "A = 'POSTED'\nB = 'POST_FIX'\nC = 'DELETED'\nD = 'PUTS'\n"),
    ("read verbs", "A = 'GET'\nB = 'HEAD'\nC = 'OPTIONS'\n"),
    ("a lower case word", "A = 'post'\nB = 'delete'\n"),
    ("privateer is not /private", "A = '/privateer'\nB = '/private_data'\n"),
    ("order words that are not methods", "A = 'order.book'\nB = 'order.placement'\n"),
    ("order.status_code is a longer token", "A = 'order.status_code'\n"),
    (
        "a longer word that ends like a method",
        (
            "A = 'preorder.cancel'\nB = 'reorder.place'\n"
            "C = 'xalgoorder.place'\nD = 'subsession.logon'\n"
        ),
    ),
    ("algoOrder without the dot", "A = 'algoOrder'\nB = 'algoOrderType'\n"),
    ("public websocket methods", "A = 'ticker.price'\nB = 'account.balance'\nC = 'depth'\n"),
    ("the empty string", "A = ''\n"),
    ("a listen word and a key word apart", "listen = 1\nkey = 2\nlisten_to_key = 3\n"),
    ("listener key is not a listenKey", "def listener_key() -> None: ...\n"),
    ("user data and a stream apart", "user_data = 1\ndata_stream = 2\nuser_stream = 3\n"),
    # reads and field names that the Phase 2 code uses and that a write rule must leave alone
    (
        "read paths next to write paths",
        (
            "A = '/fapi/v1/leverageBracket'\nB = '/fapi/v1/openOrders'\n"
            "C = '/fapi/v1/orderAmendment'\nD = '/fapi/v1/positionMargin/history'\n"
            "E = '/fapi/v1/openAlgoOrders'\nF = '/fapi/v1/positionSide/dual'\n"
            "G = '/dapi/v1/openOrders'\nH = '/fapi/v1/depth'\nI = '/fapi/v1/klines'\n"
        ),
    ),
    (
        "field names of the read models",
        (
            "A = 'leverage'\nB = 'marginType'\nC = 'positionSide'\nD = 'orderId'\n"
            "E = 'newClientOrderId'\nF = 'clientOrderId'\nG = 'openOrderInitialMargin'\n"
        ),
    ),
    ("an order path without a version is not a REST write path", "A = '/order'\nB = 'order'\n"),
    ("bytes that name nothing", "A = b'GET'\nB = b'hello'\nC = b'POSTED'\nD = b'post'\n"),
    ("bytes that are not text", "A = b'\\xff\\xfe\\x00'\nB = b'\\xe5\\x8d' + b'\\xff'\nC = b''\n"),
    ("folded strings that name nothing", "A = 'a' + 'b'\nB = 'POS' + 'T '\nC = 'PO' + 'ST_X'\n"),
    ("upper case names that only contain a verb", "POSTED = 2\nDELETED = 3\nPUTS = 4\n"),
    ("lower case verbs as names", "post = 1\nput = 2\ndelete = 3\npatch = 4\n"),
    # a method named like a write verb, on a receiver that is not an HTTP client
    (
        "calls with a write verb on another receiver",
        (
            "queue.put(item)\nself._events.put(item)\nasyncio.Queue().put(item)\n"
            "self._vault.delete(name)\nctx.keys.delete(label)\nself._backend.delete(target)\n"
            "store.delete(key)\nself._sessions.put(item)\nrequests_total.put(1)\n"
        ),
    ),
    (
        "HTTP calls that read",
        (
            "client.get(url)\nsession.head(url)\nconn.request('GET', url)\n"
            "client.request('get', url)\nconn.send('options', url)\nsession.close()\n"
        ),
    ),
    ("a verb that is not an argument of a request call", "queue.put('post')\nnames = ['delete']\n"),
    ("a method named like a verb is only defined", "class A:\n    def delete(self, name): ...\n"),
    ("an f-string with white space", "msg = f'listenKey is {x} here'\n"),
    ("an f-string of fields only", "name = f'{a}{b}'\ntext = f'{a}/{b}'\n"),
    ("an f-string that names nothing", "name = f'order {x}'\nrow = f'{a}: {b}'\n"),
    (
        "hyphen words that are not names",
        "A = 'listen-to-keys'\nB = 'user-data'\nC = 'data-stream'\n",
    ),
    ("a class pattern on other attributes", "match x:\n    case E(kind=k, key=v):\n        pass\n"),
]

VIOLATING: list[tuple[str, str, str]] = [
    *[(name, source, "SCOPE-STREAM") for name, source in STREAM_VIOLATING],
    # network libraries and calls
    ("httpx2", "import httpx2\n", "SCOPE-NET"),
    ("requests", "import requests\n", "SCOPE-NET"),
    ("websockets from-import", "from websockets import connect\n", "SCOPE-NET"),
    ("socket", "import socket\n", "SCOPE-NET"),
    ("ssl", "import ssl\n", "SCOPE-NET"),
    ("urllib.request", "import urllib.request\n", "SCOPE-NET"),
    ("urllib request via from", "from urllib import request\n", "SCOPE-NET"),
    ("urlopen", "from urllib.request import urlopen\n", "SCOPE-NET"),
    ("http.client", "import http.client\n", "SCOPE-NET"),
    ("fastapi", "import fastapi\n", "SCOPE-NET"),
    ("mcp", "from mcp import server\n", "SCOPE-NET"),
    ("anthropic", "import anthropic\n", "SCOPE-NET"),
    ("PySide6", "import PySide6\n", "SCOPE-NET"),
    ("asyncio.open_connection", "import asyncio\nasyncio.open_connection('h', 1)\n", "SCOPE-NET"),
    ("literal dynamic import", "__import__('httpx2')\n", "SCOPE-NET"),
    ("selectors", "import selectors\n", "SCOPE-NET"),
    ("the C socket module", "import _socket\n", "SCOPE-NET"),
    ("the C ssl module", "import _ssl\n", "SCOPE-NET"),
    ("anyio", "import anyio\n", "SCOPE-NET"),
    ("sniffio", "import sniffio\n", "SCOPE-NET"),
    ("wsproto", "import wsproto\n", "SCOPE-NET"),
    ("trio", "import trio\n", "SCOPE-NET"),
    ("the ssl layer of asyncio", "import asyncio.sslproto\n", "SCOPE-NET"),
    ("the streams of asyncio", "from asyncio import streams\n", "SCOPE-NET"),
    ("loop sock_connect", "loop.sock_connect(sock, address)\n", "SCOPE-NET"),
    ("loop sock_sendall", "loop.sock_sendall(sock, data)\n", "SCOPE-NET"),
    ("loop sock_recv", "loop.sock_recv(sock, 10)\n", "SCOPE-NET"),
    ("unix connection", "import asyncio\nasyncio.open_unix_connection(path)\n", "SCOPE-NET"),
    ("unix server", "import asyncio\nasyncio.start_unix_server(cb, path)\n", "SCOPE-NET"),
    ("accepted socket", "loop.connect_accepted_socket(f, sock)\n", "SCOPE-NET"),
    # urls and provider hosts
    ("exchange url", "URL = 'https://fapi.binance.com/fapi/v1/order'\n", "SCOPE-URL"),
    ("provider host", "HOST = 'api.anthropic.com'\n", "SCOPE-URL"),
    ("websocket url", "STREAM = 'wss://stream.example.org/ws'\n", "SCOPE-URL"),
    ("plain http url", "DOC = 'http://example.org/x'\n", "SCOPE-URL"),
    ("url in an f-string", "url = f'wss://{host}/ws'\n", "SCOPE-URL"),
    ("http url in an f-string", "url = f'https://{host}:{port}/x'\n", "SCOPE-URL"),
    ("provider host in an f-string", "url = f'{scheme}://api.anthropic.com/{p}'\n", "SCOPE-URL"),
    # credentials
    ("win32cred", "import win32cred\n", "SCOPE-CRED"),
    ("keyring", "import keyring\n", "SCOPE-CRED"),
    ("cryptography", "from cryptography.hazmat.primitives import hashes\n", "SCOPE-CRED"),
    ("getpass", "import getpass\n", "SCOPE-CRED"),
    ("dotenv", "from dotenv import load_dotenv\n", "SCOPE-CRED"),
    ("environment subscript", "import os\nkey = os.environ['BINANCE_API_KEY']\n", "SCOPE-CRED"),
    ("getenv", "import os\nkey = os.getenv('API_SECRET')\n", "SCOPE-CRED"),
    ("environ.get", "import os\nkey = os.environ.get('GITHUB_TOKEN')\n", "SCOPE-CRED"),
    # other processes
    ("subprocess", "import subprocess\n", "SCOPE-PROC"),
    ("subprocess from-import", "from subprocess import run\n", "SCOPE-PROC"),
    ("multiprocessing", "import multiprocessing\n", "SCOPE-PROC"),
    ("os.system", "import os\nos.system('claude')\n", "SCOPE-PROC"),
    ("os.startfile", "import os\nos.startfile('x')\n", "SCOPE-PROC"),
    ("asyncio subprocess", "import asyncio\nasyncio.create_subprocess_exec('x')\n", "SCOPE-PROC"),
    ("webbrowser", "import webbrowser\n", "SCOPE-PROC"),
    # trading and money movement
    ("place_order", "def place_order(): ...\n", "SCOPE-TRADE"),
    ("camel case", "def submitOrder(): ...\n", "SCOPE-TRADE"),
    ("async cancel", "async def cancel_order(): ...\n", "SCOPE-TRADE"),
    ("close_position", "def close_position(): ...\n", "SCOPE-TRADE"),
    ("method call", "client.new_order()\n", "SCOPE-TRADE"),
    ("withdraw", "def withdraw_funds(): ...\n", "SCOPE-TRADE"),
    ("class with a verb", "class PlaceOrder: ...\n", "SCOPE-TRADE"),
    # a verb and a noun with other words between them (review of 2026-10-10)
    ("verb, adjective, noun", "def place_limit_order(): ...\n", "SCOPE-TRADE"),
    ("verb, adjective, noun in camel case", "def placeLimitOrder(): ...\n", "SCOPE-TRADE"),
    ("async verb, adjective, noun", "async def new_market_order(): ...\n", "SCOPE-TRADE"),
    ("new limit order", "def new_limit_order(): ...\n", "SCOPE-TRADE"),
    ("three words between", "def create_stop_limit_order(): ...\n", "SCOPE-TRADE"),
    ("four words between", "def send_reduce_only_market_order(): ...\n", "SCOPE-TRADE"),
    ("a position noun after words", "def close_the_whole_position(): ...\n", "SCOPE-TRADE"),
    ("a trade noun after words", "def execute_market_trade(): ...\n", "SCOPE-TRADE"),
    ("post an order", "def post_order(): ...\n", "SCOPE-TRADE"),
    ("put an order", "def put_order(): ...\n", "SCOPE-TRADE"),
    ("execute a trade", "def execute_trade(): ...\n", "SCOPE-TRADE"),
    ("method call with words between", "client.place_limit_order()\n", "SCOPE-TRADE"),
    # the noun first
    ("noun, then verb", "def order_place(): ...\n", "SCOPE-TRADE"),
    ("plural noun, then verb", "def orders_cancel(): ...\n", "SCOPE-TRADE"),
    ("noun, word, verb", "def order_limit_place(): ...\n", "SCOPE-TRADE"),
    ("noun first as a method call", "client.order_place()\n", "SCOPE-TRADE"),
    ("position, then modify", "def position_modify(): ...\n", "SCOPE-TRADE"),
    ("trade, then submit", "def tradeSubmit(): ...\n", "SCOPE-TRADE"),
    # a bulk write has no noun at all
    ("cancel all", "def cancel_all(): ...\n", "SCOPE-TRADE"),
    ("cancel all orders", "def cancel_all_orders(): ...\n", "SCOPE-TRADE"),
    ("cancel everything", "def cancel_everything(): ...\n", "SCOPE-TRADE"),
    ("close all positions", "def close_all_positions(): ...\n", "SCOPE-TRADE"),
    ("close all", "def close_all(): ...\n", "SCOPE-TRADE"),
    ("flatten all", "def flatten_all(): ...\n", "SCOPE-TRADE"),
    ("liquidate all", "def liquidate_all(): ...\n", "SCOPE-TRADE"),
    ("amend all", "def amend_all(): ...\n", "SCOPE-TRADE"),
    ("cancel all in camel case", "def cancelAll(): ...\n", "SCOPE-TRADE"),
    ("close all positions in camel case", "def closeAllPositions(): ...\n", "SCOPE-TRADE"),
    ("a class that cancels all", "class CancelAll: ...\n", "SCOPE-TRADE"),
    ("bulk write as a method call", "client.cancel_all()\n", "SCOPE-TRADE"),
    ("bulk write with an object as a method call", "client.cancel_all_orders()\n", "SCOPE-TRADE"),
    # a change of leverage, margin type or position mode
    ("set leverage", "def set_leverage(): ...\n", "SCOPE-TRADE"),
    ("change leverage", "def change_leverage(): ...\n", "SCOPE-TRADE"),
    ("change margin type", "def change_margin_type(): ...\n", "SCOPE-TRADE"),
    ("set margin mode", "def set_margin_mode(): ...\n", "SCOPE-TRADE"),
    ("switch position mode", "def switch_position_mode(): ...\n", "SCOPE-TRADE"),
    ("adjust leverage in camel case", "def adjustLeverage(): ...\n", "SCOPE-TRADE"),
    ("set the leverage", "def set_the_leverage(): ...\n", "SCOPE-TRADE"),
    ("setting as a method call", "client.set_leverage(5)\n", "SCOPE-TRADE"),
    ("setting a position side", "def enable_position_side(): ...\n", "SCOPE-TRADE"),
    # a name that is not defined here: a call by a plain name, an import, a name given as text
    ("call by a plain name", "submit_order()\n", "SCOPE-TRADE"),
    ("call of a bulk write by a plain name", "cancel_all()\n", "SCOPE-TRADE"),
    ("imported name", "from venue import cancel_order\n", "SCOPE-TRADE"),
    ("imported name of a bulk write", "from venue import cancel_all\n", "SCOPE-TRADE"),
    (
        "import that hides the name behind an alias",
        "from v import place_order as go\ngo()\n",
        "SCOPE-TRADE",
    ),
    ("module import of a trade name", "import venue.place_order\n", "SCOPE-TRADE"),
    ("getattr with a name", "getattr(client, 'cancel_order')()\n", "SCOPE-TRADE"),
    ("getattr with a default", "getattr(client, 'place_limit_order', None)\n", "SCOPE-TRADE"),
    ("hasattr with a name", "hasattr(client, 'cancel_all')\n", "SCOPE-TRADE"),
    ("getattr with a kebab case name", "getattr(client, 'cancel-all')\n", "SCOPE-TRADE"),
    ("setattr with a name", "setattr(client, 'set_leverage', f)\n", "SCOPE-TRADE"),
    ("delattr with a name", "delattr(client, 'order_place')\n", "SCOPE-TRADE"),
    (
        "methodcaller with a name",
        "from operator import methodcaller\nmethodcaller('cancel_all')\n",
        "SCOPE-TRADE",
    ),
    (
        "attrgetter with a name",
        "from operator import attrgetter\nattrgetter('close_all_positions')\n",
        "SCOPE-TRADE",
    ),
    # components of later phases
    ("BinanceAdapter", "class BinanceAdapter: ...\n", "SCOPE-LATER"),
    ("Vault", "class Vault: ...\n", "SCOPE-LATER"),
    ("OMS", "class OMS: ...\n", "SCOPE-LATER"),
    ("RiskEngine", "class RiskEngine:\n    pass\n", "SCOPE-LATER"),
    # imports that cannot be read
    ("dynamic import", "import importlib\nimportlib.import_module(name)\n", "SCOPE-DYNAMIC"),
    (
        "a project module by name",
        "import importlib\nimportlib.import_module('trader.adapters.binance')\n",
        "SCOPE-DYNAMIC",
    ),
    ("the configuration by dunder import", "__import__('trader.config')\n", "SCOPE-DYNAMIC"),
    (
        "the transport module by an alias",
        (
            "from importlib import import_module as load\n"
            "load('trader.adapters.base.transport.ws_transport')\n"
        ),
        "SCOPE-DYNAMIC",
    ),
    ("a domain module by name", "__import__('trader_domain.clock')\n", "SCOPE-DYNAMIC"),
]

CLEAN: list[tuple[str, str]] = [
    ("stdlib", "import json\nimport pathlib\nimport sqlite3\nimport decimal\nimport hashlib\n"),
    ("tomllib", "import tomllib\n"),
    ("url parsing", "import urllib.parse\nx = urllib.parse.urlsplit('a')\n"),
    ("loopback url", "URL = 'http://127.0.0.1:8080/x'\n"),
    ("localhost url", "URL = 'http://localhost/x'\n"),
    ("ipv6 loopback", "URL = 'http://[::1]:80/'\n"),
    ("docstring url", '"""See https://example.org/docs."""\n'),
    ("environment without a secret", "import os\nhome = os.environ.get('TRADER_HOME')\n"),
    ("store verbs", "def open_store(): ...\ndef create_table(): ...\ndef new_connection(): ...\n"),
    (
        "unrelated order words",
        "def order_by(): ...\ndef exit_code(): ...\ndef enter_context(): ...\n",
    ),
    ("step 1b classes", "class Store: ...\nclass Config: ...\nclass SystemClock: ...\n"),
    ("a position helper", "def position_of(): ...\n"),
    ("a plain close", "class A:\n    def close(self): ...\n"),
    ("a string with a verb", "name = 'place_order'\n"),
    ("literal import of the stdlib", "__import__('json')\n"),
    ("a loopback url in an f-string", "u = f'ws://127.0.0.1:{p}/x'\nv = f'http://localhost:{p}'\n"),
    ("an f-string with no scheme", "text = f'{a}://{b}'\nrow = f'{a}{b}'\n"),
    ("a third-party module by name", "import importlib\nimportlib.import_module('pydantic')\n"),
    ("the standard selectors name as text", "NAME = 'selectors'\n"),
    # cancelling is how the hub ends its tasks: a plain cancel_* or close_* is clean
    (
        "tasks and watchdogs are cancelled",
        "def cancel_tasks(): ...\ndef cancel_watchdog(): ...\ndef cancel_task(): ...\n",
    ),
    (
        "sessions and sockets are closed",
        "def close_session(): ...\ndef close_sessions(): ...\ndef close_connection(): ...\n",
    ),
    ("cancelled and closed are not verbs", "cancelled_tasks = 1\nclosed_sessions = 2\n"),
    ("the order book is not an order", "class LocalOrderBook: ...\nclass OrderBook: ...\n"),
    (
        "order book functions without a trade verb",
        (
            "def build_order_book(): ...\ndef load_order_book(): ...\n"
            "def apply_order_book_delta(): ...\n"
        ),
    ),
    (
        "reads of settings",
        (
            "def fetch_leverage(): ...\ndef read_margin_type(): ...\n"
            "def parse_position_mode(): ...\n"
            "def leverage_cap(): ...\ndef margin_type_of(): ...\n"
        ),
    ),
    (
        "a noun and a word that is not a write verb",
        (
            "def order_by(): ...\ndef order_type(): ...\ndef positions_from_json(): ...\n"
            "def trade_count(): ...\ndef position_open(): ...\ndef trade_closed_at(): ...\n"
            "def order_id_of(): ...\n"
        ),
    ),
    (
        "words that only contain a verb",
        "def compost_orders(): ...\ndef input_trades(): ...\ndef presend_check(): ...\n",
    ),
    ("a setting verb without a setting noun", "def set_timeout(): ...\ndef update_cache(): ...\n"),
    ("trade verbs far from any noun", "def create_one_two_three_four_five_order(): ...\n"),
    (
        "names given as text that are not trade names",
        "getattr(conn, 'set_authorizer', None)\nhasattr(conn, 'setconfig')\ngetattr(e, 'errno')\n",
    ),
    ("imports of constants that name a READ endpoint", "from venue import COIN_M_OPEN_ORDERS\n"),
    (
        "a trade name used as plain text",
        "name = 'place_order'\nnames = ('cancel_all', 'set_leverage')\n",
    ),
]


@pytest.mark.parametrize(
    ("source", "rule"), [case[1:] for case in VIOLATING], ids=[case[0] for case in VIOLATING]
)
def test_violating_snippet_is_flagged(source: str, rule: str) -> None:
    assert rule in rules_of(scan_text(scan_scope_law, source))


@pytest.mark.parametrize("source", [case[1] for case in CLEAN], ids=[case[0] for case in CLEAN])
def test_clean_snippet_is_not_flagged(source: str) -> None:
    assert scan_text(scan_scope_law, source) == []


def test_the_rules_named_in_the_module_are_all_exercised() -> None:
    exercised = {case[2] for case in VIOLATING}
    assert exercised == {
        "SCOPE-NET",
        "SCOPE-URL",
        "SCOPE-CRED",
        "SCOPE-PROC",
        "SCOPE-TRADE",
        "SCOPE-LATER",
        "SCOPE-STREAM",
        "SCOPE-DYNAMIC",
    }
    assert len(exercised) == 8


# --- SCOPE-TRADE (review of 2026-10-10): the tables, member by member ---------------------------
# Every verb, noun and phrase of the tables must be able to fail on its own: a member that is
# dropped from a table (or a rule that stops reading one) turns one of these cases red.


def _flagged_as_trade(source: str) -> bool:
    return "SCOPE-TRADE" in rules_of(scan_text(scan_scope_law, source))


def test_the_trade_tables_are_the_pinned_ones() -> None:
    assert sorted(TRADE_VERBS) == sorted(
        [
            "place", "submit", "send", "create", "new", "cancel", "replace", "amend", "modify",
            "close", "open", "flatten", "liquidate", "enter", "exit", "post", "put", "execute",
        ]
    )  # fmt: skip
    assert sorted(TRADE_NOUNS) == sorted(
        ["order", "orders", "position", "positions", "trade", "trades", "intent"]
    )
    assert sorted(NOUN_FIRST_VERBS) == sorted(
        [
            "place", "submit", "send", "create", "new", "cancel", "replace", "amend", "modify",
            "flatten", "liquidate",
        ]
    )  # fmt: skip
    assert sorted(BULK_VERBS) == ["amend", "cancel", "close", "flatten", "liquidate"]
    assert sorted(BULK_WORDS) == ["all", "everything"]
    assert sorted(SETTING_VERBS) == sorted(
        ["set", "change", "adjust", "modify", "update", "switch", "toggle", "enable", "disable"]
    )
    assert sorted(SETTING_PHRASES) == sorted(
        [
            ("leverage",), ("margin", "type"), ("margin", "mode"), ("position", "mode"),
            ("position", "side"), ("multi", "assets"),
        ]
    )  # fmt: skip
    assert (TRADE_NOUN_WINDOW, NOUN_FIRST_WINDOW) == (4, 2)


@pytest.mark.parametrize("noun", sorted(TRADE_NOUNS))
@pytest.mark.parametrize("verb", sorted(TRADE_VERBS))
def test_every_trade_verb_with_every_trade_noun_is_a_trade_name(verb: str, noun: str) -> None:
    assert _flagged_as_trade(f"def {verb}_{noun}(): ...\n")
    assert _flagged_as_trade(f"def {verb}_the_big_{noun}(): ...\n")


@pytest.mark.parametrize("noun", sorted(TRADE_NOUNS))
@pytest.mark.parametrize("verb", sorted(NOUN_FIRST_VERBS))
def test_every_trade_noun_followed_by_a_write_verb_is_a_trade_name(verb: str, noun: str) -> None:
    assert _flagged_as_trade(f"def {noun}_{verb}(): ...\n")
    assert _flagged_as_trade(f"def {noun}_limit_{verb}(): ...\n")


@pytest.mark.parametrize("word", sorted(BULK_WORDS))
@pytest.mark.parametrize("verb", sorted(BULK_VERBS))
def test_every_bulk_verb_with_every_bulk_word_is_a_trade_name(verb: str, word: str) -> None:
    assert _flagged_as_trade(f"def {verb}_{word}(): ...\n")
    assert _flagged_as_trade(f"client.{verb}_{word}()\n")


@pytest.mark.parametrize("phrase", SETTING_PHRASES, ids="_".join)
@pytest.mark.parametrize("verb", sorted(SETTING_VERBS))
def test_every_setting_verb_with_every_setting_phrase_is_a_trade_name(
    verb: str, phrase: tuple[str, ...]
) -> None:
    name = "_".join(phrase)
    assert _flagged_as_trade(f"def {verb}_{name}(): ...\n")
    assert _flagged_as_trade(f"def {verb}_the_{name}(): ...\n")  # one filler word is allowed


def test_the_windows_end_where_they_are_documented_to_end() -> None:
    """Four words after the verb still count; five do not (a verb is no verb far from its noun)."""
    near = "_".join(["send", *["x"] * (TRADE_NOUN_WINDOW - 1), "order"])
    far = "_".join(["send", *["x"] * TRADE_NOUN_WINDOW, "order"])
    assert _flagged_as_trade(f"def {near}(): ...\n")
    assert not _flagged_as_trade(f"def {far}(): ...\n")
    near_first = "_".join(["order", *["x"] * (NOUN_FIRST_WINDOW - 1), "place"])
    far_first = "_".join(["order", *["x"] * NOUN_FIRST_WINDOW, "place"])
    assert _flagged_as_trade(f"def {near_first}(): ...\n")
    assert not _flagged_as_trade(f"def {far_first}(): ...\n")


@pytest.mark.parametrize("verb", ["open", "close", "enter", "exit"])
def test_open_close_enter_and_exit_after_a_noun_describe_state_and_stay_clean(verb: str) -> None:
    """``position_open``, ``trade_closed_at``: a READ of state; ``close_position`` is found."""
    assert not _flagged_as_trade(f"def position_{verb}(): ...\ndef order_{verb}_time(): ...\n")
    assert _flagged_as_trade(f"def {verb}_position(): ...\n")


@pytest.mark.parametrize("verb", ["cancel", "close"])
def test_a_plain_cancel_or_close_is_not_a_bulk_write_until_it_names_everything(verb: str) -> None:
    assert not _flagged_as_trade(f"def {verb}_tasks(): ...\ndef {verb}_watchdog(): ...\n")
    assert not _flagged_as_trade(f"def {verb}(): ...\ndef {verb}_one(): ...\n")
    assert _flagged_as_trade(f"def {verb}_all_tasks(): ...\n") is (verb in BULK_VERBS)


# --- SCOPE-STREAM (Phase 3): the private side of the exchange cannot even be named -----------


@pytest.mark.parametrize(
    "source", [case[1] for case in STREAM_VIOLATING], ids=[case[0] for case in STREAM_VIOLATING]
)
def test_a_stream_snippet_is_flagged_by_the_stream_rule_alone(source: str) -> None:
    assert rules_of(scan_text(scan_scope_law, source)) == {"SCOPE-STREAM"}


@pytest.mark.parametrize(
    "source", [case[1] for case in STREAM_CLEAN], ids=[case[0] for case in STREAM_CLEAN]
)
def test_a_stream_look_alike_is_not_flagged(source: str) -> None:
    assert scan_text(scan_scope_law, source) == []


def test_a_stream_finding_names_the_token_and_the_line() -> None:
    found = scan_text(scan_scope_law, "x = 1\nURL = '/fapi/v1/listenKey'\nlisten_key = 2\n")
    assert [(f.line, f.rule, f.detail) for f in found] == [
        (2, "SCOPE-STREAM", "literal '/fapi/v1/listenKey'"),
        (3, "SCOPE-STREAM", "identifier listen_key"),
    ]


def test_a_stream_literal_is_shortened_in_the_finding() -> None:
    found = scan_text(scan_scope_law, f"x = '/private/{'a' * 200}'\n")
    assert [len(f.detail) for f in found] == [len("literal ''") + 60]


def test_a_nested_docstring_is_prose_but_the_same_token_in_code_is_not() -> None:
    source = 'def f() -> None:\n    """/private"""\n    return None\n\n\nROUTE = "/private"\n'
    found = scan_text(scan_scope_law, source)
    assert [(f.line, f.rule) for f in found] == [(6, "SCOPE-STREAM")]


def test_a_string_statement_that_is_not_a_docstring_is_scanned() -> None:
    found = scan_text(scan_scope_law, 'x = 1\n"/private"\n')
    assert [(f.line, f.rule) for f in found] == [(2, "SCOPE-STREAM")]


def test_the_stream_rule_leaves_the_network_url_and_trade_tables_alone() -> None:
    """Imports, URLs and order names are still found by their own rules (nothing was loosened)."""
    source = "import websockets\nSTREAM = 'wss://stream.example.org/ws'\ndef place_order(): ...\n"
    assert rules_of(scan_text(scan_scope_law, source)) == {"SCOPE-NET", "SCOPE-URL", "SCOPE-TRADE"}


@pytest.mark.parametrize(
    "source",
    [
        "URL = 'https://openapi.okx.com'\n",
        "URL = 'wss://ws.okx.com:443'\n",
        "URL = 'wss://ws.okx.com:8443'\n",
        "URL = 'wss://ws.okx.com:443/ws/v5/private'\n",
    ],
)
def test_mv8_origin_grants_cannot_hide_a_different_owner_or_private_route(source: str) -> None:
    """A URL grant is exact by path, rule and finding text, never a host wildcard."""
    foreign = scan_text(scan_scope_law, source, "src/trader/adapters/okx/not_settings.py")
    assert scope_rule.apply_grants(foreign, MV_GRANTS) == foreign
    if "8443" in source or "private" in source:
        owner = scan_text(scan_scope_law, source, "src/trader/adapters/okx/settings.py")
        assert scope_rule.apply_grants(owner, MV_GRANTS) == owner


def test_the_network_tables_hold_the_names_of_the_phase_3_review() -> None:
    """Scope finding F6: the lower doors to the network are named, member by member."""
    assert {
        "_socket", "_ssl", "anyio", "sniffio", "wsproto", "trio", "selectors", "asyncio.sslproto",
        "asyncio.streams",
    } <= NETWORK_MODULES  # fmt: skip
    assert {
        "sock_connect", "sock_sendall", "sock_recv", "sock_recv_into", "sock_accept",
        "create_unix_connection", "create_unix_server", "open_unix_connection",
        "start_unix_server", "connect_accepted_socket",
    } <= NETWORK_CALL_NAMES  # fmt: skip
    assert frozenset({"ctypes"}) == PHASE_3_BARRED_MODULES
    assert PHASE_3_PATH_PREFIXES == (
        "src/trader/marketdata/",
        "src/trader/sys/marketcheck/",
        "src/trader/admin/ctl/marketcheck/",
    )
    assert "ctypes" not in NETWORK_MODULES  # the Vault and the Store use it for good reasons


@pytest.mark.parametrize(
    "source", ["import ctypes\n", "from ctypes import wintypes\n", "import ctypes.util\n"]
)
@pytest.mark.parametrize("label", ["src/trader/marketdata/x.py", "src/trader/sys/marketcheck/x.py"])
def test_ctypes_is_barred_in_the_phase_3_packages(source: str, label: str) -> None:
    found = scan_text(scan_scope_law, source, label)
    assert rules_of(found) == {"SCOPE-NET"}
    assert any(finding.detail == "imports ctypes" for finding in found)


@pytest.mark.parametrize(
    "label",
    [
        "src/trader/admin/vault/console.py",
        "src/trader/store/volume.py",
        "src/trader/adapters/binance/x.py",
        "src/trader/marketdata_x/y.py",
        "snippet.py",
    ],
)
def test_ctypes_stays_allowed_outside_the_phase_3_packages(label: str) -> None:
    assert scan_text(scan_scope_law, "import ctypes\nfrom ctypes import wintypes\n", label) == []


def test_a_project_module_named_by_string_is_a_dynamic_import_finding() -> None:
    source = "import importlib\nimportlib.import_module('trader.config')\n"
    found = scan_text(scan_scope_law, source)
    assert [(f.line, f.rule, f.detail) for f in found] == [
        (2, "SCOPE-DYNAMIC", "imports 'trader.config' by name")
    ]


def test_an_f_string_url_is_a_finding_with_the_glued_text() -> None:
    found = scan_text(scan_scope_law, "x = 1\nurl = f'wss://{host}/ws'\n")
    assert [(f.line, f.rule) for f in found] == [(2, "SCOPE-URL")]
    assert found[0].detail.startswith("literal 'wss://")


# --- ownership phase read from the package docstring ----------------------------------------


def _docstring(filled_in: str) -> str:
    return (
        '"""Package.\n\n'
        "Owner document: DOC.md.\n"
        f"Filled in: {filled_in}\n"
        'Step 1b adds nothing here unless the phase above names Phase 1.\n"""\n'
    )


@pytest.mark.parametrize(
    ("filled_in", "named"),
    [
        ("Phase 1 (AR-P-01, Step 1b).", True),
        ("Phases 1 to 19 (AR-P-01..AR-P-19), per sub-package.", True),
        ("Phase 2 (AR-P-02).", False),
        ("Phase 19 (AR-P-19).", False),
        ("Phase 2 (AR-P-02, x) and Phase 19 (AR-P-19, y).", False),
        ("Phase 2 (AR-P-02),\n    and Phase 1 (AR-P-01) on a continuation line.", True),
        ("Phase 14 (AR-P-14), Phase 15 (AR-P-15), Phase 16 (AR-P-16).", False),
    ],
)
def test_names_phase_one_reads_only_the_filled_in_paragraph(filled_in: str, named: bool) -> None:
    assert names_phase_one(_docstring(filled_in)) is named


def test_the_closing_sentence_about_phase_one_does_not_count() -> None:
    """Every package docstring ends with 'unless the phase above names Phase 1'."""
    assert names_phase_one(_docstring("Phase 6 (AR-P-06).")) is False


def test_a_module_without_a_docstring_names_no_phase() -> None:
    assert names_phase_one("x = 1\n") is False


# --- empty packages -------------------------------------------------------------------------


def _package(root: Path, init_source: str, extra: dict[str, str] | None = None) -> Path:
    directory = root / "pkg"
    directory.mkdir()
    (directory / "__init__.py").write_text(init_source, encoding="utf-8")
    (directory / "py.typed").write_text("", encoding="utf-8")
    for name, text in (extra or {}).items():
        (directory / name).write_text(text, encoding="utf-8")
    return directory


def test_a_docstring_only_package_is_empty(tmp_path: Path) -> None:
    directory = _package(tmp_path, '"""Only a docstring."""\n')
    assert package_content_findings(directory, tmp_path) == []


def test_a_package_without_any_docstring_or_code_is_empty(tmp_path: Path) -> None:
    assert package_content_findings(_package(tmp_path, ""), tmp_path) == []


def test_a_statement_in_init_is_content(tmp_path: Path) -> None:
    directory = _package(tmp_path, '"""Doc."""\nVALUE = 1\n')
    findings = package_content_findings(directory, tmp_path)
    assert [(f.path, f.rule) for f in findings] == [("pkg/__init__.py", "SCOPE-EMPTY")]


def test_an_import_in_init_is_content(tmp_path: Path) -> None:
    directory = _package(tmp_path, '"""Doc."""\nimport os\n')
    assert rules_of(package_content_findings(directory, tmp_path)) == {"SCOPE-EMPTY"}


def test_a_module_in_the_package_is_content(tmp_path: Path) -> None:
    directory = _package(tmp_path, '"""Doc."""\n', {"engine.py": "x = 1\n"})
    findings = package_content_findings(directory, tmp_path)
    assert [(f.path, f.rule) for f in findings] == [("pkg/engine.py", "SCOPE-EMPTY")]


# --- Phase 2 grants: narrow, exact, and unable to hide a new breach ---------------------------

TRANSPORT_DIRECTORY = "src/trader/adapters/base/transport/"
GRANTED = Grant("src/x/a.py", "SCOPE-NET", "imports socket", "AR-P-02", "test")


def _finding(
    path: str = "src/x/a.py",
    rule: str = "SCOPE-NET",
    detail: str = "imports socket",
    line: int = 7,
) -> Violation:
    return Violation(path, line, rule, detail)


def test_a_grant_removes_exactly_the_finding_it_names_whatever_the_line() -> None:
    assert apply_grants([_finding(line=3), _finding(line=900)], (GRANTED,)) == []


@pytest.mark.parametrize(
    "other",
    [
        _finding(path="src/x/b.py"),
        _finding(rule="SCOPE-CRED"),
        _finding(detail="imports ssl"),
        _finding(detail="imports socket.x"),
        _finding(path="src/x/a.py.bak"),
    ],
    ids=["other file", "other rule", "other module", "longer text", "other path"],
)
def test_a_grant_does_not_cover_a_different_file_rule_or_text(other: Violation) -> None:
    assert apply_grants([other], (GRANTED,)) == [other]


def test_a_breach_in_a_granted_file_is_still_a_finding() -> None:
    """The file may import socket; importing subprocess or defining place_order there may not."""
    source = "import socket\nimport subprocess\n\n\ndef place_order(): ...\n"
    found = scan_text(scan_scope_law, source, label="src/x/a.py")
    remaining = apply_grants(found, (GRANTED,))
    assert {finding.detail for finding in found} >= {"imports socket", "imports subprocess"}
    assert {finding.rule for finding in remaining} == {"SCOPE-PROC", "SCOPE-TRADE"}


def test_a_grant_that_matches_nothing_is_reported_as_stale() -> None:
    assert unused_grants([_finding(path="src/x/b.py")], (GRANTED,)) == [GRANTED]
    assert unused_grants([_finding()], (GRANTED,)) == []


def test_the_grants_apply_in_order_and_keep_the_order_of_the_findings() -> None:
    first, second = _finding(path="src/x/b.py"), _finding(path="src/x/c.py")
    assert apply_grants([first, _finding(), second], (GRANTED,)) == [first, second]


def test_the_phase_2_table_has_no_duplicate_and_every_row_is_explained() -> None:
    keys = [(grant.path, grant.rule, grant.detail) for grant in PHASE_2_GRANTS]
    assert len(keys) == len(set(keys))
    assert PHASE_2_GRANTS
    for grant in PHASE_2_GRANTS:
        assert "AR-P-02" in grant.document
        assert grant.reason.strip()


def test_phase_2_grants_allow_no_process_no_dynamic_import_and_no_other_rule() -> None:
    rules = {grant.rule for grant in PHASE_2_GRANTS}
    assert rules <= {"SCOPE-NET", "SCOPE-URL", "SCOPE-CRED", "SCOPE-TRADE", "SCOPE-LATER"}
    assert "SCOPE-PROC" not in rules
    assert "SCOPE-DYNAMIC" not in rules


def test_phase_2_network_clients_are_granted_inside_the_transport_package_only() -> None:
    """AR-D-06: the HTTP seam is the only place that touches a socket or a TLS context."""
    paths = {grant.path for grant in PHASE_2_GRANTS if grant.rule == "SCOPE-NET"}
    assert paths
    assert all(path.startswith(TRANSPORT_DIRECTORY) for path in paths)


def test_phase_2_url_literals_are_granted_in_the_composition_root_only() -> None:
    urls = [grant for grant in PHASE_2_GRANTS if grant.rule == "SCOPE-URL"]
    assert {grant.path for grant in urls} == {"src/trader/admin/ctl/public_settings.py"}
    assert {grant.detail for grant in urls} == {
        "literal 'https://fapi.binance.com'",
        "literal 'https://api.binance.com'",
        "literal 'https://dapi.binance.com'",
    }


def test_phase_2_credential_libraries_are_granted_in_the_vault_and_the_signer_only() -> None:
    paths = {grant.path for grant in PHASE_2_GRANTS if grant.rule == "SCOPE-CRED"}
    assert paths == {
        "src/trader/adapters/base/transport/signing.py",
        "src/trader/admin/vault/keypairs.py",
        "src/trader/admin/vault/console.py",
    }


def test_phase_2_packages_are_sub_packages_not_their_parents() -> None:
    """trader.adapters, trader.admin and trader.sys stay docstring-only."""
    assert PHASE_2_PACKAGES.isdisjoint({"trader", "trader.adapters", "trader.admin", "trader.sys"})
    assert all(name.startswith("trader.") for name in PHASE_2_PACKAGES)


# --- Phase 3 plumbing: packages and grants (the grants are appended by the tasks that own them) ---


def test_phase_3_packages_are_the_two_named_ones() -> None:
    assert sorted(PHASE_3_PACKAGES) == [
        "trader.admin.ctl.marketcheck",
        "trader.marketdata",
        "trader.sys.marketcheck",
    ]


def test_phase_3_packages_are_sub_packages_and_new() -> None:
    """trader.sys stays docstring-only; Phase 3 opens no package that an earlier phase opened."""
    assert PHASE_3_PACKAGES.isdisjoint({"trader", "trader.adapters", "trader.admin", "trader.sys"})
    assert PHASE_3_PACKAGES.isdisjoint(PHASE_2_PACKAGES)
    assert all(name.startswith("trader.") for name in PHASE_3_PACKAGES)


def test_the_phase_3_table_has_no_duplicate_and_every_row_is_explained() -> None:
    """Vacuously true while the table is empty; binds every row a later task appends."""
    keys = [(grant.path, grant.rule, grant.detail) for grant in PHASE_3_GRANTS]
    assert len(keys) == len(set(keys))
    for grant in PHASE_3_GRANTS:
        assert "AR-P-03" in grant.document, grant
        assert grant.reason.strip(), grant
        assert grant.path.startswith("src/"), grant


MARKET_ROOT_WIRING = "src/trader/admin/ctl/market_real_wiring.py"


def test_phase_3_grants_are_exactly_the_three_rows_of_the_plan() -> None:
    """Scope finding F5: a SCOPE-NET or SCOPE-URL row anywhere else must fail a test, not pass."""
    assert {(grant.path, grant.rule, grant.detail) for grant in PHASE_3_GRANTS} == {
        (f"{TRANSPORT_DIRECTORY}ws_transport.py", "SCOPE-NET", "imports websockets"),
        (MARKET_ROOT_WIRING, "SCOPE-URL", "literal 'wss://fstream.binance.com'"),
        (MARKET_ROOT_WIRING, "SCOPE-URL", "literal 'wss://dstream.binance.com'"),
    }
    assert len(PHASE_3_GRANTS) == 3


def test_phase_3_network_grants_are_the_websocket_module_and_nothing_else() -> None:
    rows = [grant for grant in PHASE_3_GRANTS if grant.rule == "SCOPE-NET"]
    assert [(grant.path, grant.detail) for grant in rows] == [
        (f"{TRANSPORT_DIRECTORY}ws_transport.py", "imports websockets")
    ]


def test_phase_3_url_grants_are_the_two_stream_hosts_of_the_market_composition_root() -> None:
    rows = [grant for grant in PHASE_3_GRANTS if grant.rule == "SCOPE-URL"]
    assert {grant.path for grant in rows} == {MARKET_ROOT_WIRING}
    assert all(grant.detail.startswith("literal 'wss://") for grant in rows)
    assert all(grant.detail.endswith(".binance.com'") for grant in rows)


def test_phase_3_grants_use_no_rule_but_the_network_and_url_rules() -> None:
    assert {grant.rule for grant in PHASE_3_GRANTS} == {"SCOPE-NET", "SCOPE-URL"}


def test_phase_3_grants_never_use_a_restricted_rule_and_are_not_phase_2_rows() -> None:
    assert not {grant.rule for grant in PHASE_3_GRANTS} & RESTRICTED_GRANT_RULES
    assert not set(PHASE_3_GRANTS) & set(PHASE_2_GRANTS)


def test_the_restricted_rules_are_the_five_that_phase_3_never_grants() -> None:
    assert sorted(RESTRICTED_GRANT_RULES) == [
        "SCOPE-CRED",
        "SCOPE-LATER",
        "SCOPE-PROC",
        "SCOPE-STREAM",
        "SCOPE-TRADE",
    ]


@pytest.mark.parametrize("rule", sorted(RESTRICTED_GRANT_RULES))
def test_a_new_grant_of_a_restricted_rule_is_reported(rule: str) -> None:
    earlier = (Grant("src/x/a.py", "SCOPE-NET", "imports socket", "AR-P-02", "test"),)
    added = Grant("src/x/b.py", rule, "anything", "AR-P-03", "test")
    assert new_restricted_grants(earlier, (added,)) == [added]


@pytest.mark.parametrize("rule", ["SCOPE-NET", "SCOPE-URL", "SCOPE-DYNAMIC", "SCOPE-EMPTY"])
def test_a_new_grant_of_another_rule_is_not_reported(rule: str) -> None:
    added = Grant("src/x/b.py", rule, "anything", "AR-P-03", "test")
    assert new_restricted_grants((), (added,)) == []


def test_an_old_restricted_grant_is_not_reported_but_an_equal_copy_is() -> None:
    old = Grant("src/x/a.py", "SCOPE-LATER", "class Vault", "AR-P-02", "test")
    copy = Grant("src/x/a.py", "SCOPE-LATER", "class Vault", "AR-P-02", "test")
    assert copy == old
    assert copy is not old
    assert new_restricted_grants((old,), (old,)) == []
    assert new_restricted_grants((old,), (copy,)) == [copy]


def test_the_phase_2_tables_are_the_only_restricted_rows_that_exist() -> None:
    assert new_restricted_grants(PHASE_2_GRANTS, PHASE_2_GRANTS + PHASE_3_GRANTS) == []
    assert new_restricted_grants((), PHASE_2_GRANTS)  # without the identity list they are found


@pytest.mark.parametrize(
    ("filled_in", "phase", "named"),
    [
        ("Phase 2 (AR-P-02).", 2, True),
        ("Phases 2 and 19 (AR-P-02, AR-P-19).", 2, True),
        ("Phase 2 (AR-P-02, read side); write side with Phase 5 (AR-P-05).", 2, True),
        ("Phase 2 (AR-P-02, read side); write side with Phase 5 (AR-P-05).", 5, True),
        ("Phase 12 (AR-P-12).", 2, False),
        ("Phase 20 (AR-P-20).", 2, False),
        ("Phase 5 (AR-P-05).", 2, False),
        ("Phases 1 to 19 (AR-P-01..AR-P-19), per sub-package.", 2, False),
    ],
)
def test_names_phase_reads_the_number_not_a_prefix_of_it(
    filled_in: str, phase: int, named: bool
) -> None:
    assert names_phase(_docstring(filled_in), phase) is named


# --- Exact native-empty-list bypass: preserve the original generator consumer ------------


def _stream_findings_before_native_empty_bypass(tree: ast.Module, label: str) -> list[Violation]:
    """SCOPE-STREAM: no string token and no identifier names the private side of the exchange."""
    skip = _docstring_ids(tree)
    folded_children = {
        id(child)
        for node in ast.walk(tree)
        if isinstance(node, ast.BinOp) and _folded(node) is not None
        for child in (node.left, node.right)
    }
    findings: list[Violation] = []
    for node in ast.walk(tree):
        line = getattr(node, "lineno", 0)
        value = None
        if isinstance(node, ast.Constant) and id(node) not in skip:
            value = _folded(node)
        elif isinstance(node, ast.BinOp) and id(node) not in folded_children:
            value = _folded(node)  # 'PO' + 'ST': the pieces are harmless, the whole is not
        if value is not None and _stream_literal_hit(value):
            findings.append(Violation(label, line, "SCOPE-STREAM", f"literal {value[:60]!r}"))
        if isinstance(node, ast.JoinedStr):
            glued = _joined(node, "")
            if _stream_literal_hit(glued):
                findings.append(Violation(label, line, "SCOPE-STREAM", f"literal {glued[:60]!r}"))
        if isinstance(node, ast.Call):
            findings.extend(_http_call_findings(node, label))
        findings.extend(
            Violation(label, line, "SCOPE-STREAM", f"identifier {name}")
            for name in _identifiers(node)
            if _STREAM_IDENTIFIER.search(name) or name in _STREAM_WRITE_VERBS
        )
    return findings


def _before_native_empty_bypass() -> Callable[[ast.Module, str], list[Violation]]:
    # The literal body above is AST-exact to the preserved original function. Give it the
    # same live globals as the candidate, so alias/getter donations affect both equally.
    return cast(
        "Callable[[ast.Module, str], list[Violation]]",
        FunctionType(_stream_findings_before_native_empty_bypass.__code__, vars(scope_rule)),
    )


def _native_empty_bypass_identifiers(
    kind: str, events: list[object]
) -> Callable[[ast.AST], object]:
    values = (
        []
        if kind in {"empty", "empty-subclass", "foreign-empty"}
        else ["listen_key", "plain", "POST"]
    )

    class Names(list[str]):
        def __bool__(self) -> bool:
            raise AssertionError("a list subclass must use its original iterator")

        def __iter__(self) -> Iterator[str]:
            events.append("iter")
            for value in values:
                events.append(("yield", value))
                yield value

    class Foreign:
        def __getattribute__(self, name: str) -> object:
            if name == "__class__":
                raise AssertionError("the consumer must not query a foreign __class__")
            return cast("object", object.__getattribute__(self, name))

        def __bool__(self) -> bool:
            raise AssertionError("a foreign iterable must not be tested for truth")

        def __iter__(self) -> Iterator[str]:
            events.append("iter")
            for value in values:
                events.append(("yield", value))
                yield value

    def identifiers(node: ast.AST) -> object:
        events.append(("identifiers", node.lineno if hasattr(node, "lineno") else 0))
        if kind.endswith("subclass"):
            return Names()
        if kind.startswith("foreign"):
            return Foreign()
        return values.copy()

    return identifiers


@pytest.mark.parametrize(
    "kind",
    ["empty", "nonempty", "empty-subclass", "yielding-subclass", "foreign-empty", "foreign"],
)
def test_native_empty_bypass_preserves_iterator_protocol_and_order(
    monkeypatch: pytest.MonkeyPatch,
    kind: str,
) -> None:
    def run(
        scanner: Callable[[ast.Module, str], list[Violation]],
    ) -> tuple[list[Violation], list[object]]:
        events: list[object] = []
        identifiers = _native_empty_bypass_identifiers(kind, events)

        tree = ast.parse("x = 1\n")
        with monkeypatch.context() as patch:
            patch.setattr(scope_rule, "_identifiers", identifiers)
            found = scanner(tree, "same.py")
        return found, events

    old, old_events = run(_before_native_empty_bypass())
    current, current_events = run(scope_rule._stream_findings)
    assert current == old
    assert current_events == old_events
    assert len(
        [
            event
            for event in current_events
            if isinstance(event, tuple) and event[0] == "identifiers"
        ]
    ) == len(list(ast.walk(ast.parse("x = 1\n"))))
    expected = (
        []
        if kind in {"empty", "empty-subclass", "foreign-empty"}
        else ["identifier listen_key", "identifier POST"]
    )
    assert [finding.detail for finding in current] == expected * len(
        list(ast.walk(ast.parse("x = 1\n")))
    )
    if "subclass" in kind or kind.startswith("foreign"):
        assert current_events.count("iter") == len(list(ast.walk(ast.parse("x = 1\n"))))


def test_native_empty_bypass_keeps_custom_class_and_live_ast_alias_behavior(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    original_attribute, original_function = ast.Attribute, ast.FunctionDef

    def run(
        scanner: Callable[[ast.Module, str], list[Violation]],
    ) -> tuple[list[Violation], list[object]]:
        events: list[object] = []

        class AliasedName(ast.Name):
            attr: str
            name: str
            body: list[ast.stmt]
            reported: type[ast.AST]

            def __getattribute__(self, name: str) -> object:
                if name == "__class__":
                    events.append("reported-class")
                    return cast("object", object.__getattribute__(self, "reported"))
                return cast("object", object.__getattribute__(self, name))

        first = AliasedName(id="plain_a", ctx=ast.Load())
        first.reported = original_attribute
        first.attr = "listen_key"
        first.name = "plain_name_a"
        first.body = []
        first.lineno = 1
        second = AliasedName(id="plain_b", ctx=ast.Load())
        second.reported = original_function
        second.attr = "listen_key"
        second.name = "user_data_stream"
        second.body = []
        second.lineno = 2
        tree = ast.Module(body=[ast.Expr(value=first), ast.Expr(value=second)], type_ignores=[])
        with monkeypatch.context() as patch:
            patch.setattr(ast, "Name", AliasedName)
            found = scanner(tree, "aliases.py")
        return found, events

    old, old_events = run(_before_native_empty_bypass())
    current, current_events = run(scope_rule._stream_findings)
    assert current == old
    assert current_events == old_events
    assert current_events.count("reported-class") > 0
    assert [(finding.line, finding.detail) for finding in current] == [
        (1, "identifier listen_key"),
        (2, "identifier user_data_stream"),
    ]


def test_native_empty_bypass_retains_getter_donation_before_predicate(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def run(
        scanner: Callable[[ast.Module, str], list[Violation]],
    ) -> tuple[list[Violation], list[object]]:
        events: list[object] = []

        class Search:
            def search(self, value: str) -> bool:
                events.append(("search", value))
                return value == "listen_key"

        class GetterName(ast.Name):
            def __getattribute__(self, name: str) -> object:
                if name == "id":
                    events.append("id-getter")
                    scope_rule._STREAM_IDENTIFIER = cast("re.Pattern[str]", Search())
                return cast("object", object.__getattribute__(self, name))

        name = GetterName(id="listen_key", ctx=ast.Load(), lineno=4)
        tree = ast.Module(body=[ast.Expr(value=name)], type_ignores=[])
        with monkeypatch.context() as patch:
            patch.setattr(scope_rule, "_STREAM_IDENTIFIER", scope_rule._STREAM_IDENTIFIER)
            found = scanner(tree, "getter.py")
        return found, events

    old, old_events = run(_before_native_empty_bypass())
    current, current_events = run(scope_rule._stream_findings)
    assert current == old
    # Three ast.walk passes read Name.id; _identifiers performs the fourth read.
    assert current_events == old_events == ["id-getter"] * 4 + [("search", "listen_key")]
    assert [(finding.line, finding.detail) for finding in current] == [(4, "identifier listen_key")]


@pytest.mark.parametrize("stage", ["search", "truth", "membership"])
def test_native_empty_bypass_retains_generator_stopiteration_translation(
    monkeypatch: pytest.MonkeyPatch,
    stage: str,
) -> None:
    def run(
        scanner: Callable[[ast.Module, str], list[Violation]],
    ) -> tuple[str, tuple[object, ...], list[object]]:
        events: list[object] = []

        class Truth:
            def __bool__(self) -> bool:
                events.append("truth")
                raise StopIteration("same-stop")

        class Search:
            def search(self, value: str) -> object:
                events.append(("search", value))
                if stage == "search":
                    raise StopIteration("same-stop")
                return Truth() if stage == "truth" else False

        class Members:
            def __contains__(self, value: str) -> bool:
                events.append(("membership", value))
                raise StopIteration("same-stop")

        with monkeypatch.context() as patch:
            patch.setattr(scope_rule, "_identifiers", lambda _node: ["listen_key"])
            patch.setattr(scope_rule, "_STREAM_IDENTIFIER", Search())
            patch.setattr(scope_rule, "_STREAM_WRITE_VERBS", Members())
            with pytest.raises(RuntimeError, match=r"^generator raised StopIteration$") as caught:
                scanner(ast.parse(""), "stop.py")
        assert isinstance(caught.value.__cause__, StopIteration)
        assert caught.value.__cause__.args == ("same-stop",)
        return str(caught.value), caught.value.__cause__.args, events

    assert run(scope_rule._stream_findings) == run(_before_native_empty_bypass())


def test_native_empty_bypass_does_not_wrap_helper_stopiteration(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def identifiers(_node: ast.AST) -> list[str]:
        raise StopIteration("before-generator")

    with monkeypatch.context() as patch:
        patch.setattr(scope_rule, "_identifiers", identifiers)
        for scanner in (_before_native_empty_bypass(), scope_rule._stream_findings):
            with pytest.raises(StopIteration, match=r"^before-generator$") as caught:
                scanner(ast.parse(""), "helper-stop.py")
            assert caught.value.__cause__ is None


def test_native_empty_bypass_does_not_extend_fresh_name_lifetimes(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def run(scanner: Callable[[ast.Module, str], list[Violation]]) -> list[object]:
        events: list[object] = []

        class Name(str):
            __slots__ = ("marker",)
            marker: int

            def __del__(self) -> None:
                events.append(("delete", self.marker))

        def identifiers(_node: ast.AST) -> list[str]:
            events.append("identifiers")
            names: list[str] = []
            for index, text in enumerate(("plain_a", "plain_b", "listen_key")):
                value = Name(text)
                value.marker = index
                names.append(value)
            return names

        with monkeypatch.context() as patch:
            patch.setattr(scope_rule, "_identifiers", identifiers)
            found = scanner(ast.parse(""), "lifetime.py")
        assert [finding.detail for finding in found] == ["identifier listen_key"]
        assert sorted(event[1] for event in events if isinstance(event, tuple)) == [0, 1, 2]
        return events

    assert run(scope_rule._stream_findings) == run(_before_native_empty_bypass())


# L6 adds a separate one-row table; the original Phase 2/3 tables above stay exact.
def _assert_exact_linux_port_rows(rows: tuple[Grant, ...]) -> None:
    assert len(rows) == 1
    assert [(row.path, row.rule, row.detail, row.document, row.reason) for row in rows] == [
        (
            "src/trader/admin/vault/fileformat.py",
            "SCOPE-CRED",
            "imports cryptography",
            (
                "readme-answers 2026-10-15 'Windows dropped' and 'Linux port approvals'; "
                "RULES-PRECEDENCE M§56 amendment; ARCHITECTURE AR-P-02"
            ),
            "AES-256-GCM sealing of the encrypted local vault",
        )
    ]


def test_linux_port_table_has_only_its_literal_owned_crypto_row() -> None:
    _assert_exact_linux_port_rows(LINUX_PORT_GRANTS)


@pytest.mark.parametrize(
    "path", ["src/trader/admin/vault/fileformat.py", "src/trader/admin/vault/filevault.py"]
)
def test_a_second_linux_port_grant_cannot_pass_the_literal_pin(path: str) -> None:
    extra = Grant(path, "SCOPE-CRED", "imports cryptography", "unapproved", "unapproved")
    with pytest.raises(AssertionError):
        _assert_exact_linux_port_rows((*LINUX_PORT_GRANTS, extra))


@pytest.mark.parametrize(
    "source",
    [
        "from cryptography.hazmat.primitives.ciphers.aead import AESGCM\n",
        "from cryptography.hazmat.primitives.kdf.hkdf import HKDF\n",
    ],
    ids=["AEAD", "HKDF"],
)
def test_linux_port_grant_matches_the_original_raw_crypto_finding(source: str) -> None:
    found = scan_text(scan_scope_law, source, label="src/trader/admin/vault/fileformat.py")
    assert [(row.rule, row.detail) for row in found] == [("SCOPE-CRED", "imports cryptography")]
    assert apply_grants(found, LINUX_PORT_GRANTS) == []
    assert unused_grants(found, LINUX_PORT_GRANTS) == []


@pytest.mark.parametrize(
    "path",
    [
        "src/trader/admin/vault/filevault.py",
        "src/trader/admin/vault/vaultkey.py",
        "src/trader/admin/vault/fileformat_extra.py",
        "src/trader/risk/crypto.py",
    ],
)
def test_linux_port_grant_does_not_authorize_crypto_in_another_file(path: str) -> None:
    source = "from cryptography.hazmat.primitives.ciphers.aead import AESGCM\n"
    found = scan_text(scan_scope_law, source, label=path)
    assert [(row.rule, row.detail) for row in found] == [("SCOPE-CRED", "imports cryptography")]
    assert apply_grants(found, LINUX_PORT_GRANTS) == found


def test_linux_port_crypto_grant_does_not_hide_other_restricted_imports() -> None:
    source = "import cryptography\nimport getpass\nimport subprocess\n"
    found = scan_text(scan_scope_law, source, label="src/trader/admin/vault/fileformat.py")
    remaining = apply_grants(found, LINUX_PORT_GRANTS)
    assert {(row.rule, row.detail) for row in remaining} == {
        ("SCOPE-CRED", "imports getpass"),
        ("SCOPE-PROC", "imports subprocess"),
    }


def test_linux_port_identity_does_not_forgive_a_new_equal_restricted_row() -> None:
    original = LINUX_PORT_GRANTS[0]
    copied = Grant(
        original.path, original.rule, original.detail, original.document, original.reason
    )
    assert copied == original
    assert copied is not original
    assert new_restricted_grants(PHASE_2_GRANTS + LINUX_PORT_GRANTS, (copied,)) == [copied]
