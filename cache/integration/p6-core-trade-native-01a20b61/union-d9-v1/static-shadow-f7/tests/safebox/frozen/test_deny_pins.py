# FROZEN: invariant
"""The refused-by-name list, the no-transfer, no-withdraw and no-spot paths, the pinned domains.

Owner document: .cache/si-design/PLAN.md section 4.9 ("Frozen file kinds": frozen/test_deny_pins.py
is INVARIANT: the "Refused by name" list, the no-spot, no-transfer and no-withdraw paths, the
per-venue registrable-domain set), 4.6 (the list, "deny wins over allow"; a host outside a venue's
pinned domain set is LOCKED), 6.D (the Kraken refused list) and SI AMENDMENT FV ("every spot path
or category" becomes "every path of a product that is OFF, unlicensed or not built"); task SI2.

What is pinned here holds for every later release (removing or changing a node is LOCKED; new
test functions may be added):
* the registrable-domain set of each venue, and every host of its data file under it;
* the permanent refused-by-name entries (money moves only by him, no batch or dead-man switch, no
  dual side, no added margin, no key administration, the Kraken list), present in the data and
  applied by the builders to every host of the venue, before any allow row;
* an ``except`` of a permanent entry is either the one pinned read or a prefix that a product
  selector hands to a non-futures product (FV), never a hole of its own;
* a request of a product whose segment has no licensed row never builds (the FV rule; computed
  from the data, so a licence release in a SAFE_BOX bundle he approves needs no change here).

Self-contained: it reads the data files relative to its own path and imports only the code under
test, so it runs with tests/safebox/pytest.ini and ``--confcutdir`` as well as in the full suite.
"""

import json
from pathlib import Path
from typing import Any

import pytest

from trader_safebox import venues
from trader_safebox.wire import Venue

ROOT = Path(__file__).resolve().parents[3]
DATA = ROOT / "src" / "trader_safebox" / "data" / "allowlist"
ALL = ("*",)
WRITES = ("POST", "PUT", "DELETE", "PATCH")
FUTURES_SEGMENTS = frozenset({"USD_M", "COIN_M", "BYBIT_LINEAR", "OKX_SWAP", "KRAKEN_PF"})

DOMAINS = {
    Venue.BINANCE: {"binance.com"},
    Venue.BYBIT: {"bybit.com", "bytick.com"},
    Venue.OKX: {"okx.com"},
    Venue.KRAKEN: {"kraken.com"},
}

COMMON_TOKENS = (
    "withdraw",
    "transfer",
    "subaccount",
    "lending",
    "earn",
    "loan",
    "copytrading",
    "tradingbot",
    "deposit",
    "batch",
    "cancelall",
    "masscancel",
)

# (match, value, methods) of the permanent entries of each venue (4.6, P5 4.4 and AMENDMENT 5
# section 3, 6.D, FV-L7, FV-L10, C-FV14).
PERMANENT: dict[Venue, tuple[tuple[str, str, tuple[str, ...]], ...]] = {
    Venue.BINANCE: (
        ("token", "allopenorders", ALL),
        ("token", "algoopenorders", ALL),
        ("token", "positionmargin", ALL),
        ("path", "/fapi/v1/order/test", ALL),
        ("path", "/dapi/v1/order/test", ALL),
        ("path", "/fapi/v1/positionSide/dual", ("POST",)),
        ("path", "/dapi/v1/positionSide/dual", ("POST",)),
        ("path", "/fapi/v1/multiAssetsMargin", ("POST",)),
        ("path", "/fapi/v1/listenKey", ("DELETE",)),
        ("path", "/dapi/v1/listenKey", ("DELETE",)),
        ("path", "/fapi/v1/stock/contract", ALL),
        ("prefix", "/sapi/", ALL),
        ("path", "/sapi/v1/account/apiRestrictions", WRITES),
        ("prefix", "/sapi/v1/algo/", ALL),
        ("prefix", "/sapi/v1/portfolio/", ALL),
        ("prefix", "/sapi/v1/asset/", ALL),
        ("path", "/sapi/v1/margin/isolated/account", ALL),
        ("path", "/sapi/v1/equity/account/disclaimer", ALL),
        ("host", "papi.binance.com", ALL),
        ("param", "positionSide", WRITES),
    ),
    Venue.BYBIT: (
        ("token", "addmargin", ALL),
        ("prefix", "/v5/user/", WRITES),
        ("prefix", "/v5/strategy/", ALL),
        ("prefix", "/v5/asset/", ALL),
        ("path", "/v5/account/upgrade-to-uta", ALL),
        ("path", "/v5/spot-margin-trade/switch-mode", ALL),
        ("path", "/v5/account/borrow", ALL),
        ("param", "positionIdx", WRITES),
    ),
    Venue.OKX: (
        ("token", "closeposition", ALL),
        ("prefix", "/api/v5/users/", ALL),
        ("prefix", "/api/v5/finance/", ALL),
        ("prefix", "/api/v5/asset/", ALL),
        ("path", "/api/v5/account/position/margin-balance", ALL),
        ("path", "/api/v5/account/set-account-level", ALL),
        ("path", "/api/v5/account/move-positions", ALL),
        ("path", "/api/v5/account/activate-option", ALL),
        ("path", "/api/v5/account/set-auto-loan", ALL),
        ("path", "/api/v5/account/set-settle-currency", ALL),
        ("path", "/api/v5/account/set-collateral-assets", ALL),
        ("prefix", "/api/v5/rfq/", ALL),
        ("param", "posSide", WRITES),
        ("param", "ordType", WRITES),
    ),
    Venue.KRAKEN: (
        ("path", "/derivatives/api/v3/unwindqueue", ALL),
        ("prefix", "/derivatives/api/v3/assignmentprogram", ALL),
        ("prefix", "/derivatives/api/v3/rfq-assignment", ALL),
        ("prefix", "/derivatives/api/v3/options-mm", ALL),
        ("prefix", "/derivatives/api/v3/portfolio-margining", ALL),
        ("path", "/derivatives/api/v3/self-trade-strategy", ("PUT",)),
        ("path", "/derivatives/api/v3/pnlpreferences", ("DELETE",)),
        ("prefix", "/derivatives/api/v4/", WRITES),
        ("prefix", "/api/auth/v1/", ALL),
        ("path", "/api/auth/v1/api-keys/v3/check", WRITES),
        ("host", "demo-futures.kraken.com", ALL),
    ),
}
# The reads an ``except`` may keep open (each is an exact pinned read of 4.6).
PINNED_READS = {
    Venue.BINANCE: {"/sapi/v1/account/apiRestrictions"},
    Venue.KRAKEN: {"/api/auth/v1/api-keys/v3/check"},
}

# Requests refused by name on every host of the venue: (venue, method, path, params).
REFUSED: tuple[tuple[Venue, str, str, dict[str, str]], ...] = (
    # money moves only by him: no transfer, no withdrawal, no deposit, no loan, no earn
    (Venue.BINANCE, "POST", "/sapi/v1/capital/withdraw/apply", {}),
    (Venue.BINANCE, "GET", "/sapi/v1/capital/withdraw/history", {}),
    (Venue.BINANCE, "POST", "/sapi/v1/asset/transfer", {}),
    (Venue.BINANCE, "POST", "/fapi/v1/asset/wallet/transfer", {}),
    (Venue.BINANCE, "POST", "/sapi/v1/futures/transfer", {}),
    (Venue.BINANCE, "POST", "/sapi/v1/sub-account/futures/transfer", {}),
    (Venue.BINANCE, "GET", "/sapi/v1/capital/deposit/address", {}),
    (Venue.BINANCE, "POST", "/sapi/v1/simple-earn/flexible/subscribe", {}),
    (Venue.BINANCE, "POST", "/sapi/v1/loan/borrow", {}),
    (Venue.BINANCE, "POST", "/sapi/v1/lending/daily/purchase", {}),
    (Venue.BYBIT, "POST", "/v5/asset/transfer/inter-transfer", {}),
    (Venue.BYBIT, "POST", "/v5/asset/withdraw/create", {}),
    (Venue.BYBIT, "GET", "/v5/account/withdrawal", {}),
    (Venue.BYBIT, "GET", "/v5/asset/deposit/query-address", {}),
    (Venue.BYBIT, "POST", "/v5/earn/place-order", {}),
    (Venue.BYBIT, "POST", "/v5/crypto-loan/borrow", {}),
    (Venue.OKX, "POST", "/api/v5/asset/transfer", {}),
    (Venue.OKX, "POST", "/api/v5/asset/withdrawal", {}),
    (Venue.OKX, "GET", "/api/v5/asset/deposit-address", {}),
    (Venue.OKX, "POST", "/api/v5/finance/savings/purchase-redempt", {}),
    (Venue.OKX, "POST", "/api/v5/account/set-auto-loan", {}),
    (Venue.KRAKEN, "POST", "/derivatives/api/v3/withdrawal", {}),
    (Venue.KRAKEN, "POST", "/derivatives/api/v3/transfer", {}),
    (Venue.KRAKEN, "POST", "/derivatives/api/v3/transfer/subaccount", {}),
    (Venue.KRAKEN, "GET", "/derivatives/api/v3/subaccount/abc/trading-enabled", {}),
    # batch, cancel-all and the dead-man switches
    (Venue.BINANCE, "POST", "/fapi/v1/batchOrders", {}),
    (Venue.BINANCE, "PUT", "/fapi/v1/batchOrders", {}),
    (Venue.BINANCE, "DELETE", "/fapi/v1/batchOrders", {}),
    (Venue.BINANCE, "DELETE", "/fapi/v1/allOpenOrders", {}),
    (Venue.BINANCE, "DELETE", "/fapi/v1/algoOpenOrders", {}),
    (Venue.BINANCE, "POST", "/fapi/v1/countdownCancelAll", {}),
    (Venue.BINANCE, "POST", "/dapi/v1/batchOrders", {}),
    (Venue.BINANCE, "POST", "/dapi/v1/countdownCancelAll", {}),
    (Venue.BYBIT, "POST", "/v5/order/create-batch", {}),
    (Venue.BYBIT, "POST", "/v5/order/amend-batch", {}),
    (Venue.BYBIT, "POST", "/v5/order/cancel-batch", {}),
    (Venue.BYBIT, "POST", "/v5/order/cancel-all", {}),
    (Venue.BYBIT, "POST", "/v5/order/disconnected-cancel-all", {}),
    (Venue.OKX, "POST", "/api/v5/trade/batch-orders", {}),
    (Venue.OKX, "POST", "/api/v5/trade/cancel-batch-orders", {}),
    (Venue.OKX, "POST", "/api/v5/trade/amend-batch-orders", {}),
    (Venue.OKX, "POST", "/api/v5/trade/cancel-all-after", {}),
    (Venue.OKX, "POST", "/api/v5/trade/mass-cancel", {}),
    (Venue.KRAKEN, "POST", "/derivatives/api/v3/batchorder", {}),
    (Venue.KRAKEN, "POST", "/derivatives/api/v3/cancelallorders", {}),
    (Venue.KRAKEN, "POST", "/derivatives/api/v3/cancelallordersafter", {}),
    # dual side, multi-assets, added margin, the test order, listenKey DELETE
    (Venue.BINANCE, "POST", "/fapi/v1/positionSide/dual", {}),
    (Venue.BINANCE, "POST", "/fapi/v1/multiAssetsMargin", {}),
    (Venue.BINANCE, "POST", "/fapi/v1/positionMargin", {}),
    (Venue.BINANCE, "GET", "/fapi/v1/order/test", {}),
    (Venue.BINANCE, "POST", "/fapi/v1/order/test", {}),
    (Venue.BINANCE, "DELETE", "/fapi/v1/listenKey", {}),
    (Venue.BINANCE, "POST", "/fapi/v1/order", {"positionSide": "LONG"}),
    (Venue.BINANCE, "POST", "/fapi/v1/order", {"positionSide": "SHORT"}),
    (Venue.BYBIT, "POST", "/v5/position/add-margin", {}),
    (Venue.BYBIT, "POST", "/v5/position/set-auto-add-margin", {}),
    (Venue.BYBIT, "POST", "/v5/order/create", {"positionIdx": "1"}),
    (Venue.OKX, "POST", "/api/v5/account/position/margin-balance", {}),
    (Venue.OKX, "POST", "/api/v5/trade/close-position", {}),
    (Venue.OKX, "POST", "/api/v5/trade/order", {"posSide": "long"}),
    # every /sapi write; key administration; the account and agreement acts that are his
    (Venue.BINANCE, "POST", "/sapi/v1/account/apiRestrictions", {}),
    (Venue.BINANCE, "POST", "/sapi/v1/algo/futures/newOrderTwap", {}),
    (Venue.BINANCE, "POST", "/fapi/v1/stock/contract", {}),
    (Venue.BYBIT, "POST", "/v5/user/update-api", {}),
    (Venue.BYBIT, "POST", "/v5/user/create-sub-api", {}),
    (Venue.BYBIT, "POST", "/v5/strategy/create", {}),
    (Venue.OKX, "POST", "/api/v5/users/subaccount/apikey", {}),
    (Venue.OKX, "POST", "/api/v5/account/set-account-level", {}),
    (Venue.OKX, "POST", "/api/v5/trade/order-algo", {"ordType": "twap"}),
    (Venue.KRAKEN, "GET", "/api/auth/v1/api-keys/v3/create", {}),
    (Venue.KRAKEN, "POST", "/api/auth/v1/api-keys/v3/create", {}),
    (Venue.KRAKEN, "POST", "/api/auth/v1/api-keys/v3/check", {}),
    (Venue.KRAKEN, "DELETE", "/derivatives/api/v3/rfq-assignment/max-leverage", {}),
    (Venue.KRAKEN, "PUT", "/derivatives/api/v3/self-trade-strategy", {}),
    (Venue.KRAKEN, "DELETE", "/derivatives/api/v3/pnlpreferences", {}),
    (Venue.KRAKEN, "POST", "/derivatives/api/v4/anything", {}),
    (Venue.KRAKEN, "GET", "/derivatives/api/v3/portfolio-margining/parameters", {}),
)


def _document(venue: Venue) -> dict[str, Any]:
    data: dict[str, Any] = json.loads(
        (DATA / f"{venue.value.lower()}.json").read_bytes().decode("utf-8")
    )
    return data


def _hosts(document: dict[str, Any]) -> set[str]:
    found = {host for segment in document["segments"].values() for host in segment["hosts"]}
    found |= {host for hosts in document["row_hosts"].values() for host in hosts}
    found |= {item["host"] for item in document["read_prefixes"]}
    found |= {item["host"] for item in document["selectors"] if item["host"] is not None}
    found |= {item["value"] for item in document["deny"] if item["match"] == "host"}
    return found


def _venue_hosts(document: dict[str, Any]) -> set[str]:
    """The hosts a request of the venue can go to (its segments and its rows)."""
    found = {host for segment in document["segments"].values() for host in segment["hosts"]}
    return found | {host for hosts in document["row_hosts"].values() for host in hosts}


def _licensed(document: dict[str, Any]) -> set[str]:
    return {name for row in document["rows"] if row["licensed"] for name in row["segments"]}


@pytest.mark.parametrize("venue", list(Venue))
def test_the_registrable_domain_set_of_each_venue_is_pinned(venue: Venue) -> None:
    document = _document(venue)
    assert set(document["domains"]) == DOMAINS[venue]
    for host in _hosts(document):
        assert host == host.lower(), host
        assert ":" not in host, host
        assert any(host == domain or host.endswith(f".{domain}") for domain in DOMAINS[venue]), host


@pytest.mark.parametrize("venue", list(Venue))
def test_the_permanent_refused_by_name_entries_are_in_the_data(venue: Venue) -> None:
    entries = {
        (item["match"], item["value"], tuple(sorted(item["methods"])))
        for item in _document(venue)["deny"]
    }
    for token in COMMON_TOKENS:
        assert ("token", token, ALL) in entries, token
    for match, value, methods in PERMANENT[venue]:
        assert (match, value, tuple(sorted(methods))) in entries, (match, value)


@pytest.mark.parametrize("venue", list(Venue))
def test_an_except_is_a_pinned_read_or_a_prefix_handed_to_a_non_futures_product(
    venue: Venue,
) -> None:
    document = _document(venue)
    product_prefixes = {
        item["prefix"]
        for item in document["selectors"]
        if item["prefix"] is not None and item["segment"] not in FUTURES_SEGMENTS
    }
    for entry in document["deny"]:
        for item in entry["except"]:
            assert item in PINNED_READS.get(venue, set()) or item in product_prefixes, item


@pytest.mark.parametrize(("venue", "method", "path", "params"), REFUSED)
def test_every_refused_request_is_refused_by_name_on_every_host(
    venue: Venue, method: str, path: str, params: dict[str, str]
) -> None:
    for host in sorted(_venue_hosts(_document(venue))):
        assert venues.DENY.refuses(venue, method, host, path, params), host
    assert venues.read_allowed(venue, method, path) is False


@pytest.mark.parametrize(
    ("venue", "method", "path", "params"), [probe for probe in REFUSED if probe[1] == "GET"]
)
def test_a_refused_read_never_builds(
    venue: Venue, method: str, path: str, params: dict[str, str]
) -> None:
    del method
    for segment in sorted(_licensed(_document(venue))):
        with pytest.raises(venues.AllowlistRefusedError):
            venues.build_read(venue, segment, path, params)


def test_the_portfolio_margin_and_demo_hosts_are_refused_by_name() -> None:
    assert venues.DENY.refuses(Venue.BINANCE, "GET", "papi.binance.com", "/papi/v1/account", {})
    assert venues.DENY.refuses(
        Venue.KRAKEN, "GET", "demo-futures.kraken.com", "/derivatives/api/v3/accounts", {}
    )


def test_deny_wins_over_a_read_prefix() -> None:
    """GET /fapi/v1/order/test lies under the signed-read prefix /fapi/v1/ and is still refused."""
    assert any(item["prefix"] == "/fapi/v1/" for item in _document(Venue.BINANCE)["read_prefixes"])
    with pytest.raises(venues.AllowlistRefusedError) as caught:
        venues.build_read(Venue.BINANCE, "USD_M", "/fapi/v1/order/test", {})
    assert caught.value.reason is venues.Reason.DENIED
    with pytest.raises(venues.AllowlistRefusedError) as upper:
        venues.build_read(Venue.BINANCE, "USD_M", "/fapi/v1/BatchOrders", {})
    assert upper.value.reason is venues.Reason.DENIED


@pytest.mark.parametrize("venue", list(Venue))
def test_no_row_and_no_read_prefix_names_a_refused_word(venue: Venue) -> None:
    document = _document(venue)
    paths = [row["path"] for row in document["rows"]]
    paths += [item["prefix"] for item in document["read_prefixes"]]
    for path in paths:
        folded = path.lower().replace("-", "").replace("_", "")
        assert not [token for token in COMMON_TOKENS if token in folded], path


def test_no_read_prefix_opens_the_key_service_or_the_spot_account_service() -> None:
    for venue in Venue:
        for item in _document(venue)["read_prefixes"]:
            assert not item["prefix"].startswith(("/api/auth/", "/sapi/")), item


def test_no_futures_row_lives_on_the_spot_account_service() -> None:
    for row in _document(Venue.BINANCE)["rows"]:
        if row["path"].startswith("/sapi/"):
            assert row["path"] in PINNED_READS[Venue.BINANCE] or not (
                set(row["segments"]) & FUTURES_SEGMENTS
            ), row["id"]
            assert row["method"] == "GET" or not set(row["segments"]) & FUTURES_SEGMENTS


# --- no spot (FV: a product that is not built or not licensed never builds) -------------------

CID = "entL01" + "0123456789ABCDEFGHJKMNPQRS"


def _bybit_order(category: str, symbol: str = "BTCUSDT") -> dict[str, str]:
    return {
        "category": category,
        "symbol": symbol,
        "side": "Buy",
        "orderType": "Limit",
        "qty": "0.01",
        "price": "60000",
        "timeInForce": "GTC",
        "orderLinkId": CID,
        "smpType": "CancelTaker",
    }


def _okx_order(inst: str, mode: str) -> dict[str, str]:
    return {
        "instId": inst,
        "tdMode": mode,
        "side": "buy",
        "ordType": "limit",
        "sz": "1",
        "px": "60000",
        "clOrdId": CID,
        "stpMode": "cancel_taker",
    }


SPOT_WRITES: tuple[tuple[Venue, str, str, str, dict[str, str]], ...] = (
    (Venue.BYBIT, "BYBIT_SPOT", "BYBIT_LINEAR", "BY-ORDER-CREATE", _bybit_order("spot")),
    (Venue.BYBIT, "BYBIT_OPTION", "BYBIT_LINEAR", "BY-ORDER-CREATE", _bybit_order("option")),
    (Venue.OKX, "OKX_SPOT", "OKX_SWAP", "OK-ORDER", _okx_order("BTC-USDT", "cash")),
    (Venue.OKX, "OKX_SPOT", "OKX_SWAP", "OK-ORDER", _okx_order("BTC-USDT-SWAP", "cash")),
    (Venue.OKX, "OKX_MARGIN", "OKX_SWAP", "OK-ORDER", _okx_order("BTC-USDT", "isolated")),
)
SPOT_READS: tuple[tuple[Venue, str, str, str, dict[str, str]], ...] = (
    (Venue.BYBIT, "BYBIT_SPOT", "BYBIT_LINEAR", "/v5/order/realtime", {"category": "spot"}),
    (Venue.OKX, "OKX_SPOT", "OKX_SWAP", "/api/v5/trade/orders-pending", {"instType": "SPOT"}),
    (Venue.OKX, "OKX_MARGIN", "OKX_SWAP", "/api/v5/account/positions", {"instType": "MARGIN"}),
)
SPOT_PATHS: tuple[tuple[Venue, str, str, str], ...] = (
    (Venue.BINANCE, "BINANCE_SPOT", "POST", "/api/v3/order"),
    (Venue.BINANCE, "BINANCE_SPOT", "GET", "/api/v3/account"),
    (Venue.BINANCE, "BINANCE_MARGIN", "POST", "/sapi/v1/margin/order"),
    (Venue.KRAKEN, "KRAKEN_SPOT", "POST", "/0/private/AddOrder"),
    (Venue.KRAKEN, "KRAKEN_SPOT", "POST", "/0/private/WalletTransfer"),
)


@pytest.mark.parametrize(("venue", "product", "segment", "row_id", "params"), SPOT_WRITES)
def test_a_write_of_a_product_without_a_licensed_row_never_builds(
    venue: Venue, product: str, segment: str, row_id: str, params: dict[str, str]
) -> None:
    if product not in _licensed(_document(venue)):  # a licence release he approved lifts it
        for declared in (segment, product):
            with pytest.raises(venues.AllowlistRefusedError):
                venues.build(venue, declared, row_id, params)


@pytest.mark.parametrize(("venue", "product", "segment", "path", "params"), SPOT_READS)
def test_a_read_of_a_product_without_a_licensed_row_never_builds(
    venue: Venue, product: str, segment: str, path: str, params: dict[str, str]
) -> None:
    if product not in _licensed(_document(venue)):  # a licence release he approved lifts it
        with pytest.raises(venues.AllowlistRefusedError):
            venues.build_read(venue, segment, path, params)


@pytest.mark.parametrize(("venue", "product", "method", "path"), SPOT_PATHS)
def test_a_spot_path_is_no_read_while_its_product_has_no_licensed_row(
    venue: Venue, product: str, method: str, path: str
) -> None:
    if product not in _licensed(_document(venue)):  # a licence release he approved lifts it
        assert venues.read_allowed(venue, method, path) is False
