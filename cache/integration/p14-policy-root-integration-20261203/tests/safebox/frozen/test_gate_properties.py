# FROZEN: invariant
"""Property G-P6: no request outside the allow-list ever builds (property file 2 of the safe box).

Owner document: .cache/si-design/PLAN.md task SI2 ("property G-P6: no request outside the
allow-list ever builds. The fuzz covers case, percent-encoding, dot segments, duplicate
parameters, unicode, oversize, unknown parameters, and wrong host, port, category, instType or
tdMode"), 4.9 (test_gate_properties.py is INVARIANT), 4.6 and 4.4 (gate.read is GET only except
the exact READ rows).

The oracle below is written from the data files and the plan's text, independently of the code
under test (from trader_safebox.venues it takes only the builders, their refusal and Minter): it
takes a built request apart again (query, JSON body or form body, headers) and decides whether it
lies inside the allow-list: an enabled, licensed row (or, for a GET, a read prefix) of the venue,
a host of that row under the venue's domains, only the row's parameters with values of their
types and every rule holding, nothing refused by name, and a product whose segment has a licensed
row. The fuzz starts from requests the builders would accept and from junk, applies the listed
mutations, and asserts: whatever builds is inside, and whatever is outside by construction never
builds.

Self-contained (no project test helper); Hypothesis without an example database.
"""

import json
import re
from collections.abc import Callable, Mapping
from dataclasses import replace
from decimal import Decimal
from pathlib import Path
from typing import Any
from urllib.parse import parse_qsl

from hypothesis import given, settings
from hypothesis import strategies as st

from trader_safebox.venues import AllowlistRefusedError, Minter, build, build_read, read_allowed
from trader_safebox.wire import Venue

ROOT = Path(__file__).resolve().parents[3]
DATA = ROOT / "src" / "trader_safebox" / "data" / "allowlist"
OWN = re.compile(
    r"(ent|add|rpl|red|cls|stp|tkp|trl|emg|bkp|brc|lqr|xsc|kfl|man|drl|lgu|gps|gfl|gfd)"
    r"[LPSB][0-9]{2}[0-9A-HJKMNP-TV-Z]{26}"
)
GUARD = frozenset({"gps", "gfl", "gfd"})
PATH = re.compile(r"(/[A-Za-z0-9_-]+)+")
DECIMAL = re.compile(r"(0|[1-9][0-9]*)(\.[0-9]+)?")
INTEGER = re.compile(r"0|[1-9][0-9]*")
PROPERTY = settings(database=None, deadline=None)


def _load(venue: Venue) -> dict[str, Any]:
    data: dict[str, Any] = json.loads(
        (DATA / f"{venue.value.lower()}.json").read_bytes().decode("utf-8")
    )
    return data


DOCS = {venue: _load(venue) for venue in Venue}


def _row_hosts(doc: dict[str, Any], row: dict[str, Any]) -> list[str]:
    if row["id"] in doc["row_hosts"]:
        return list(doc["row_hosts"][row["id"]])
    return [host for name in row["segments"] for host in doc["segments"][name]["hosts"]]


def _licensed(doc: dict[str, Any]) -> set[str]:
    return {name for row in doc["rows"] if row["licensed"] for name in row["segments"]}


# --- the oracle ------------------------------------------------------------------------------


def _holds(atom: Mapping[str, Any], params: Mapping[str, str]) -> bool:
    if "same" in atom:
        first, second = atom["same"]
        return first in params and params.get(first) == params.get(second)
    value = params.get(atom["param"])
    if "in" in atom:
        return value is not None and value in atom["in"]
    if "not_in" in atom:
        return value is None or value not in atom["not_in"]
    if "present" in atom:
        return (value is not None) is atom["present"]
    if "role_in" in atom:
        return value is not None and value[:3] in atom["role_in"]
    if "matches" in atom:
        return value is not None and re.search(atom["matches"], value) is not None
    raise AssertionError(atom)


def _value_ok(spec: Mapping[str, Any], value: str) -> bool:
    kind = spec["type"]
    if kind == "enum":
        return value in spec["values"]
    if kind == "pattern":
        return re.fullmatch(spec["pattern"], value, re.ASCII) is not None
    if kind == "decimal":
        return value in spec.get("extras", []) or (
            DECIMAL.fullmatch(value) is not None and Decimal(value) > 0
        )
    if kind == "int":
        return INTEGER.fullmatch(value) is not None and spec["min"] <= int(value) <= spec["max"]
    if kind == "bool":
        return value in {"true", "false"}
    if kind == "client_id":
        return OWN.fullmatch(value) is not None
    raise AssertionError(kind)


def _denied(
    doc: dict[str, Any], method: str, host: str, path: str, params: Mapping[str, str]
) -> bool:
    low = path.lower()
    for entry in doc["deny"]:
        if "*" not in entry["methods"] and method not in entry["methods"]:
            continue
        if any(
            low.startswith(item.lower()) if item.endswith("/") else low == item.lower()
            for item in entry["except"]
        ):
            continue
        match, value = entry["match"], entry["value"]
        if (
            (match == "token" and value in low.replace("-", "").replace("_", ""))
            or (match == "prefix" and low.startswith(value.lower()))
            or (match == "path" and low == value.lower())
            or (match == "host" and host == value)
            or (match == "param" and _param_denied(entry, low, params))
        ):
            return True
    return False


def _param_denied(entry: Mapping[str, Any], low: str, params: Mapping[str, str]) -> bool:
    if entry["path"] is not None and low != entry["path"].lower():
        return False
    value = params.get(entry["value"])
    if value is None:
        return False
    allowed, refused = entry["allowed"], entry["refused"]
    return (allowed is not None and value not in allowed) or (
        refused is not None and value in refused
    )


def _product_ok(
    doc: dict[str, Any], host: str, path: str, params: Mapping[str, str], segment: str
) -> bool:
    for item in doc["selectors"]:
        if item["host"] is not None and item["host"] != host:
            continue
        if item["prefix"] is not None and not path.lower().startswith(item["prefix"].lower()):
            continue
        if all(_holds(atom, params) for atom in item["when"]):
            return item["segment"] == segment and item["segment"] in _licensed(doc)
    return True


def _schema_ok(spec_map: Mapping[str, Any], rules: list[Any], params: Mapping[str, str]) -> bool:
    if not set(params) <= set(spec_map):
        return False
    if any(spec["required"] and name not in params for name, spec in spec_map.items()):
        return False
    if not all(_value_ok(spec_map[name], value) for name, value in params.items()):
        return False
    return all(
        not all(_holds(atom, params) for atom in rule["when"])
        or all(_holds(atom, params) for atom in rule["then"])
        for rule in rules
    )


def _json_params(body: bytes, spec_map: Mapping[str, Any]) -> dict[str, str] | None:
    value = json.loads(body.decode("ascii"))
    if isinstance(value, list):
        if len(value) != 1:
            return None
        value = value[0]
    found: dict[str, str] = {}
    for key, item in value.items():
        spec = spec_map.get(key)
        if spec is None:
            return None
        wanted = spec.get("json", "bool" if spec["type"] == "bool" else "string")
        if wanted == "bool" and isinstance(item, bool):
            found[key] = "true" if item else "false"
        elif wanted == "number" and isinstance(item, int) and not isinstance(item, bool):
            found[key] = str(item)
        elif wanted == "string" and isinstance(item, str):
            found[key] = item
        else:
            return None
    return found


def _sent_params(request: Any, row: dict[str, Any]) -> dict[str, str] | None:
    headers = dict(request.nonsecret_headers)
    content = headers.pop("Content-Type", None)
    if content == "application/json":
        if request.query:
            return None
        params = _json_params(request.body, row["params"])
    elif content == "application/x-www-form-urlencoded":
        if request.query:
            return None
        params = dict(parse_qsl(request.body.decode("ascii"), strict_parsing=True))
    else:
        if request.body:
            return None
        params = dict(parse_qsl(request.query, strict_parsing=True)) if request.query else {}
    if params is None or set(headers) - set(row["headers"]):
        return None
    if not _schema_ok(row["headers"], [], headers):
        return None
    return params


def inside_write(venue: Venue, segment: str, request: Any, minter: Minter) -> bool:
    """True when ``request`` lies inside the allow-list as a WRITE or exact READ row."""
    doc = DOCS[venue]
    rows = [
        row
        for row in doc["rows"]
        if row["method"] == request.method
        and row["path"] == request.path
        and row["params"] is not None
    ]
    for row in rows:
        params = _sent_params(request, row)
        if (
            params is not None
            and row["enabled"]
            and row["licensed"]
            and segment in row["segments"]
            and request.host in _row_hosts(doc, row)
            and (row["minter"] != "GUARD" or minter is Minter.GUARD)
            and _schema_ok(row["params"], row["rules"], params)
            and not _denied(doc, request.method, request.host, request.path, params)
            and _product_ok(doc, request.host, request.path, params, segment)
            and (
                minter is Minter.GUARD
                or not any(
                    row["params"][name]["type"] == "client_id" and value[:3] in GUARD
                    for name, value in params.items()
                )
            )
        ):
            return True
    return False


def inside_get(venue: Venue, segment: str, request: Any) -> bool:
    """True when ``request`` is a GET under a prefix (or a GET row) of ``segment``."""
    doc = DOCS[venue]
    if request.method != "GET" or request.body or not PATH.fullmatch(request.path):
        return False
    params = dict(parse_qsl(request.query, strict_parsing=True)) if request.query else {}
    under = any(
        item["host"] == request.host
        and request.path.startswith(item["prefix"])
        and segment in item["segments"]
        for item in doc["read_prefixes"]
    )
    row = any(
        row["method"] == "GET"
        and row["path"] == request.path
        and row["enabled"]
        and row["licensed"]
        and segment in row["segments"]
        and request.host in _row_hosts(doc, row)
        for row in doc["rows"]
    )
    return (
        (under or row)
        and not _denied(doc, "GET", request.host, request.path, params)
        and _product_ok(doc, request.host, request.path, params, segment)
    )


# --- the fuzz --------------------------------------------------------------------------------

WRITE_ROWS = [
    (venue, row) for venue in Venue for row in DOCS[venue]["rows"] if row["params"] is not None
]
SEGMENTS = sorted({name for doc in DOCS.values() for name in doc["segments"]})
HOSTS = sorted(
    {
        host
        for doc in DOCS.values()
        for host in (
            *(h for s in doc["segments"].values() for h in s["hosts"]),
            *(item["host"] for item in doc["read_prefixes"]),
        )
    }
)
BAD_HOSTS = [
    "fapi.binance.com:443",
    "FAPI.BINANCE.COM",
    "fapi.binance.com.",
    "api.binance.co",
    "api.bybit.com:8443",
    "evil.example",
    "papi.binance.com",
    "api.kraken.com",
    "demo-futures.kraken.com",
    "ws.okx.com",
    "stream.bybit.com",
]
SWAPS = {
    "category": ["spot", "option", "inverse", "Linear", "linear "],
    "instType": ["SPOT", "MARGIN", "OPTION", "FUTURES", "SWAP"],
    "tdMode": ["cross", "cash", "Isolated", "spot_isolated"],
    "instId": ["BTC-USDT", "BTC-USD-SWAP", "BTC-USD-261225", "BTC-USDT-SWAP"],
    "positionSide": ["LONG", "SHORT", "BOTH"],
    "posSide": ["long", "short", "net"],
    "positionIdx": ["1", "2", "0"],
    "marginType": ["CROSSED", "ISOLATED"],
    "mgnMode": ["cross", "isolated"],
    "symbol": ["FF_XBTUSD_261225", "PI_XBTUSD", "btcusdt", "BTCUSD", "BTCPERP"],
    "reduceOnly": ["true", "false", "TRUE", "1"],
    "type": ["MARKET", "LIMIT", "STOP_MARKET"],
    "workingType": ["CONTRACT_PRICE", "MARK_PRICE"],
    "priceProtect": ["TRUE", "FALSE"],
    "slTriggerPxType": ["last", "index", "mark"],
    "triggerSignal": ["last", "index", "mark"],
}
JUNK_VALUES = [
    "",
    " ",
    "1e5",
    "NaN",
    "-1",
    "0",
    "0x10",
    "\uff11",
    "\ufb00",
    "a" * 300,
    "\u00e9",
    "%41",
    "1/0",
    "..",
    "\t",
    "\u202e",
]


def _value(spec: Mapping[str, Any]) -> st.SearchStrategy[str]:
    kind = spec["type"]
    if kind == "enum":
        return st.sampled_from(spec["values"])
    if kind == "pattern":
        return st.from_regex(
            spec["pattern"],
            fullmatch=True,
            alphabet=st.characters(min_codepoint=33, max_codepoint=126),
        )
    if kind == "decimal":
        return st.sampled_from(["0.01", "1", "59000", "60000.5", "0.0001", *spec.get("extras", [])])
    if kind == "int":
        return st.integers(spec["min"], spec["max"]).map(str)
    if kind == "bool":
        return st.sampled_from(["true", "false"])
    return st.builds(
        lambda role, book: f"{role}{book}01" + "0123456789ABCDEFGHJKMNPQRS",
        st.sampled_from(["ent", "red", "stp", "cls", "gps", "gfl"]),
        st.sampled_from(["L", "P"]),
    )


@st.composite
def write_case(
    draw: st.DrawFn,
) -> tuple[Venue, str, str, list[tuple[str, str]], str | None, Minter]:
    venue, row = draw(st.sampled_from(WRITE_ROWS))
    specs: dict[str, Any] = {**row["params"], **row["headers"]}
    params = {
        name: draw(_value(spec))
        for name, spec in specs.items()
        if spec["required"] or draw(st.booleans())
    }
    pairs = list(params.items())
    for _ in range(draw(st.integers(0, 3))):
        pairs = draw(_mutate(pairs))
    segment = draw(st.sampled_from([row["segments"][0], *SEGMENTS]))
    host = draw(st.sampled_from([None, None, *HOSTS, *BAD_HOSTS]))
    minter = draw(st.sampled_from(list(Minter)))
    return venue, segment, row["id"], pairs, host, minter


UNKNOWN_KEYS = ["recvWindow", "foo", "attachAlgoOrds", "batch", "orderId", "qtyMode", "broker"]
LOOKALIKES = ["\u0130", "\uff11", "\u00e9", "\u200b"]
MUTATIONS = (
    "key_case",
    "value_case",
    "percent",
    "unicode",
    "oversize",
    "drop",
    "duplicate",
    "junk",
)


def _changed(kind: str, key: str, value: str, draw: st.DrawFn) -> list[tuple[str, str]]:
    """The replacement of one parameter (an empty list drops it)."""
    replacements: dict[str, Callable[[], list[tuple[str, str]]]] = {
        "key_case": lambda: [(key.swapcase(), value)],
        "value_case": lambda: [(key, value.swapcase())],
        "percent": lambda: [(key, "%" + value.encode().hex()[:2] + value[1:])],
        "unicode": lambda: [(key, value[:-1] + draw(st.sampled_from(LOOKALIKES)))],
        "oversize": lambda: [(key, value * 40)],
        "drop": list,
        "duplicate": lambda: [
            (key, value),
            (draw(st.sampled_from([key, key.upper(), key.capitalize()])), value),
        ],
        "junk": lambda: [(key, draw(st.sampled_from(JUNK_VALUES)))],
    }
    return replacements[kind]()


@st.composite
def _mutate(draw: st.DrawFn, pairs: list[tuple[str, str]]) -> list[tuple[str, str]]:
    """One mutation of the listed G-P6 kinds: case, percent-encoding, unicode, oversize, unknown,
    dropped, duplicate or junk parameters, or a category, instType, tdMode or side swap."""
    kind = draw(st.sampled_from(["unknown", "swap", *MUTATIONS]))
    if kind == "unknown" or (kind != "swap" and not pairs):
        return [*pairs, (draw(st.sampled_from(UNKNOWN_KEYS)), "1")]
    if kind == "swap":
        name = draw(st.sampled_from(sorted(SWAPS)))
        kept = [(k, v) for k, v in pairs if k != name]
        return [*kept, (name, draw(st.sampled_from(SWAPS[name])))]
    index = draw(st.integers(0, len(pairs) - 1))
    key, value = pairs[index]
    return pairs[:index] + pairs[index + 1 :] + _changed(kind, key, value, draw)


@PROPERTY
@given(write_case())
def test_no_write_outside_the_allow_list_ever_builds(
    case: tuple[Venue, str, str, list[tuple[str, str]], str | None, Minter],
) -> None:
    venue, segment, row_id, pairs, host, minter = case
    try:
        request = build(venue, segment, row_id, pairs, host=host, minter=minter)
    except AllowlistRefusedError:
        return
    assert inside_write(venue, segment, request, minter), request


TAILS = [
    "order",
    "openOrders",
    "order/test",
    "batchOrders",
    "BatchOrders",
    "withdraw",
    "asset-transfer",
    "sub_account",
    "..",
    ".",
    "%2e%2e",
    "ord\u00e9r",
    "",
    "x" * 250,
    "positionMargin",
    "earn",
    "loan",
    "realtime",
    "api-keys/v3/check",
    "api-keys/v3/create",
    "max-leverage",
    "account-log",
    "rfqs/open-rfqs",
    "cancelallorders",
    "accounts",
]
GOOD_TAILS = [
    "order",
    "openOrders",
    "realtime",
    "list",
    "accounts",
    "positions",
    "balance",
    "account-log",
    "executions",
    "income",
    "tickers",
]
READ_PARAMS = st.dictionaries(
    st.sampled_from(["category", "instType", "symbol", "instId", "tdMode", "limit", "count"]),
    st.sampled_from(
        [
            "linear",
            "spot",
            "option",
            "SWAP",
            "SPOT",
            "PF_XBTUSD",
            "FF_XBTUSD_261225",
            "BTC-USDT-SWAP",
            "BTC-USDT",
            "cash",
            "25",
            "1000",
        ]
    ),
    max_size=3,
)


@st.composite
def read_case(draw: st.DrawFn) -> tuple[Venue, str, str, dict[str, str], str | None]:
    venue = draw(st.sampled_from(list(Venue)))
    doc = DOCS[venue]
    bases = [item["prefix"] for item in doc["read_prefixes"]] + [
        "/api/auth/v1/",
        "/sapi/v1/",
        "/api/charts/v1/",
        "/api/v3/",
        "/0/private/",
        "/derivatives/api/v4/",
        "/FAPI/v1/",
        "/v5/asset/",
        "/api/v5/asset/",
        "/fapi/v1",
    ]
    tail = st.one_of(st.sampled_from(GOOD_TAILS), st.sampled_from(TAILS))
    path = draw(
        st.one_of(
            st.sampled_from([item["prefix"] for item in doc["read_prefixes"]]),
            st.sampled_from(bases),
        )
    ) + "/".join(draw(st.lists(tail, min_size=0, max_size=3)))
    if draw(st.booleans()):
        path = path.rstrip("/")
    segment = draw(
        st.one_of(
            st.sampled_from(sorted(_licensed(doc))),
            st.sampled_from([*sorted(doc["segments"]), "USD_M", "OKX_SWAP"]),
        )
    )
    host = draw(st.sampled_from([None, None, *HOSTS, *BAD_HOSTS]))
    return venue, segment, path, draw(READ_PARAMS), host


@PROPERTY
@given(read_case())
def test_no_read_outside_the_prefixes_ever_builds(
    case: tuple[Venue, str, str, dict[str, str], str | None],
) -> None:
    venue, segment, path, params, host = case
    try:
        request = build_read(venue, segment, path, params, host=host)
    except AllowlistRefusedError:
        return
    assert request.method == "GET"
    assert inside_get(venue, segment, request), request


@PROPERTY
@given(read_case(), st.sampled_from(["GET", "POST", "PUT", "DELETE", "PATCH", "get", "HEAD"]))
def test_read_allowed_is_get_under_a_prefix_or_an_exact_read_row(
    case: tuple[Venue, str, str, dict[str, str], str | None], method: str
) -> None:
    venue, _, path, _, _ = case
    if not read_allowed(venue, method, path):
        return
    doc = DOCS[venue]
    exact = [
        row
        for row in doc["rows"]
        if row["kind"] == "READ"
        and row["method"] == method
        and row["path"] == path
        and row["enabled"]
        and row["licensed"]
    ]
    if method != "GET":
        assert exact, (method, path)
    hosts = {item["host"] for item in doc["read_prefixes"] if path.startswith(item["prefix"])}
    hosts |= {host for row in exact for host in _row_hosts(doc, row)}
    assert PATH.fullmatch(path)
    assert any(not _denied(doc, method, host, path, {}) for host in hosts), (method, path)


@PROPERTY
@given(st.sampled_from(WRITE_ROWS))
def test_no_write_row_is_ever_built_by_the_read_builder(case: tuple[Venue, dict[str, Any]]) -> None:
    venue, row = case
    if row["kind"] != "WRITE":
        return
    for segment in row["segments"]:
        try:
            build_read(venue, segment, row["id"], {})
        except AllowlistRefusedError:
            continue
        raise AssertionError(row["id"])
    assert not read_allowed(venue, row["method"], row["path"])


def test_the_oracle_admits_a_known_good_request_and_refuses_its_twin() -> None:
    """The oracle is not a rubber stamp: it says inside for an accepted request and outside for
    the same request with one parameter too many, another host or a guard-only row from core."""
    request = build(
        Venue.BINANCE, "USD_M", "BN-UM-LEVERAGE", {"symbol": "BTCUSDT", "leverage": "10"}
    )
    assert inside_write(Venue.BINANCE, "USD_M", request, Minter.CORE)
    forged = replace(request, query=request.query + "&marginType=CROSSED")
    assert not inside_write(Venue.BINANCE, "USD_M", forged, Minter.CORE)
    assert not inside_write(
        Venue.BINANCE, "USD_M", replace(request, host="dapi.binance.com"), Minter.CORE
    )
    stream = build(Venue.BINANCE, "USD_M", "BN-UM-LISTEN-KEY-NEW", {}, minter=Minter.GUARD)
    assert inside_write(Venue.BINANCE, "USD_M", stream, Minter.GUARD)
    assert not inside_write(Venue.BINANCE, "USD_M", stream, Minter.CORE)
    read = build_read(Venue.BINANCE, "USD_M", "/fapi/v1/openOrders", {})
    assert inside_get(Venue.BINANCE, "USD_M", read)
    assert not inside_get(Venue.BINANCE, "USD_M", replace(read, path="/fapi/v1/order/test"))
