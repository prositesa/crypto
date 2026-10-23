"""SB-SI2: write the four allow-list data files of the candidate (deterministic, stdlib only).

The rows, schemas, rules, protect forms, deny lists, product selectors and the Kraken constants are
the text of .cache/si-design/PLAN.md 4.6, 4.5 (VALID_STOP), 6.D (Kraken), SI AMENDMENT FV and the
P5 plan 4.4/4.5 (Binance WRITE_TABLE and signed reads) and AMENDMENT 5 section 3, written as data.
Each row and entry carries "why" (the plan text it implements). Run:
    C:/Python314/python.exe -I make_data.py
Writes candidate/src/trader_safebox/data/allowlist/{binance,bybit,okx,kraken}.json (LF, UTF-8).
"""

import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
OUT = HERE.parent / "candidate" / "src" / "trader_safebox" / "data" / "allowlist"

WRITE_METHODS = ["POST", "PUT", "DELETE", "PATCH"]

# --- builders of the data vocabulary --------------------------------------------------------


def enum(*values: str, req: bool = False, json_type: str | None = None) -> dict[str, object]:
    spec: dict[str, object] = {"type": "enum", "values": list(values), "required": req}
    if json_type:
        spec["json"] = json_type
    return spec


def pat(pattern: str, req: bool = False) -> dict[str, object]:
    return {"type": "pattern", "pattern": pattern, "required": req}


def dec(req: bool = False, extras: tuple[str, ...] = ()) -> dict[str, object]:
    spec: dict[str, object] = {"type": "decimal", "required": req}
    if extras:
        spec["extras"] = list(extras)
    return spec


def integer(lo: int, hi: int, req: bool = False, json_type: str | None = None) -> dict[str, object]:
    spec: dict[str, object] = {"type": "int", "min": lo, "max": hi, "required": req}
    if json_type:
        spec["json"] = json_type
    return spec


def boolean(req: bool = False) -> dict[str, object]:
    return {"type": "bool", "required": req}


def cid(req: bool = True) -> dict[str, object]:
    return {"type": "client_id", "required": req}


def IN(param: str, *values: str) -> dict[str, object]:
    return {"param": param, "in": list(values)}


def NOT_IN(param: str, *values: str) -> dict[str, object]:
    return {"param": param, "not_in": list(values)}


def PRESENT(param: str) -> dict[str, object]:
    return {"param": param, "present": True}


def ABSENT(param: str) -> dict[str, object]:
    return {"param": param, "present": False}


def SAME(first: str, second: str) -> dict[str, object]:
    return {"same": [first, second]}


def ROLE_IN(param: str, *roles: str) -> dict[str, object]:
    return {"param": param, "role_in": list(roles)}


def MATCHES(param: str, pattern: str) -> dict[str, object]:
    return {"param": param, "matches": pattern}


def rule(when: list[dict[str, object]], then: list[dict[str, object]], why: str) -> dict[str, object]:
    return {"when": when, "then": then, "why": why}


def row(
    row_id: str,
    kind: str,
    method: str,
    segments: list[str],
    path: str,
    *,
    families: list[str],
    weight: int | None,
    weight_source: str,
    params: dict[str, dict[str, object]] | None,
    why: str,
    rules: list[dict[str, object]] | None = None,
    protect_forms: list[dict[str, object]] | None = None,
    licensed: bool = True,
    enabled: bool = True,
    minter: str = "ANY",
    weight_without_symbol: int | None = None,
    headers: dict[str, dict[str, object]] | None = None,
    body: str = "DEFAULT",
    pool: str = "IP",
) -> dict[str, object]:
    return {
        "id": row_id,
        "kind": kind,
        "method": method,
        "segments": segments,
        "path": path,
        "families": families,
        "slot": "MAIN",
        "licensed": licensed,
        "enabled": enabled,
        "minter": minter,
        "pool": pool,
        "weight": weight,
        "weight_without_symbol": weight_without_symbol,
        "weight_source": weight_source,
        "body": body,
        "params": params,
        "headers": headers or {},
        "rules": rules or [],
        "protect_forms": protect_forms or [],
        "why": why,
    }


def read(
    row_id: str,
    segments: list[str],
    path: str,
    weight: int | None,
    source: str,
    *,
    families: list[str],
    without: int | None = None,
    pool: str = "IP",
) -> dict[str, object]:
    return row(
        row_id, "READ", "GET", segments, path, families=families, weight=weight,
        weight_source=source, params=None, why="signed GET read with its DOC weight (4.6, G18)",
        weight_without_symbol=without, pool=pool,
    )


def deny_token(value: str, why: str) -> dict[str, object]:
    return {"match": "token", "value": value, "methods": ["*"], "except": [], "why": why}


def deny_prefix(value: str, why: str, methods: list[str] | None = None,
                except_: list[str] | None = None) -> dict[str, object]:
    return {"match": "prefix", "value": value, "methods": methods or ["*"],
            "except": except_ or [], "why": why}


def deny_path(value: str, why: str, methods: list[str] | None = None) -> dict[str, object]:
    return {"match": "path", "value": value, "methods": methods or ["*"], "except": [], "why": why}


def deny_host(value: str, why: str) -> dict[str, object]:
    return {"match": "host", "value": value, "methods": ["*"], "except": [], "why": why}


def deny_param(param: str, *, allowed: list[str] | None = None, refused: list[str] | None = None,
               path: str | None = None, why: str) -> dict[str, object]:
    return {"match": "param", "value": param, "methods": WRITE_METHODS, "except": [],
            "allowed": allowed, "refused": refused, "path": path, "why": why}


def selector(segment: str, *, host: str | None = None, prefix: str | None = None,
             when: list[dict[str, object]] | None = None, why: str) -> dict[str, object]:
    return {"segment": segment, "host": host, "prefix": prefix, "when": when or [], "why": why}


# The refused-by-name words that every venue carries (4.6 "every path containing ...", P5
# AMENDMENT 5 section 3, FV-L7 money moves only by him, C-FV14 execution services, MV/P5
# no dead-man switch). Compared on the path in lower case with "-" and "_" removed.
COMMON_TOKENS = [
    ("withdraw", "4.6: every path containing withdraw; FV-L7"),
    ("transfer", "4.6: every path containing transfer; FV-L7"),
    ("subaccount", "4.6: every path containing sub-account; FV-L7 (sub-account administration)"),
    ("lending", "4.6: every path containing lending; FV-L7"),
    ("earn", "4.6: every path containing earn; FV-L7"),
    ("loan", "4.6: every path containing loan; FV-L7"),
    ("copytrading", "4.6: every path containing copytrading"),
    ("tradingbot", "4.6: every path containing tradingBot; C-FV14"),
    ("deposit", "FV-L7: no deposit-address path"),
    ("batch", "4.6: batch orders (create, amend, cancel)"),
    ("cancelall", "4.6: cancel-all, cancel-all-after, countdownCancelAll (no dead-man switch)"),
    ("masscancel", "4.6: mass-cancel"),
]


def tokens(*extra: tuple[str, str]) -> list[dict[str, object]]:
    return [deny_token(value, why) for value, why in [*COMMON_TOKENS, *extra]]


# --- Binance ----------------------------------------------------------------------------------

UM = ["USD_M"]
CM = ["COIN_M"]
UM_FAMILIES = ["CRYPTO_PERPETUAL", "QUARTERLY_DELIVERY", "TRADIFI_PERPETUAL"]
CM_FAMILIES = ["COIN_M_PERPETUAL", "COIN_M_DELIVERY"]
SYM_UM = r"^[A-Z0-9]{2,30}(?:_[0-9]{6})?$"
SYM_CM = r"^[A-Z0-9]{2,20}USD_(?:PERP|[0-9]{6})$"
CONTRACTS = r"^[1-9][0-9]{0,9}$"
STP = ("EXPIRE_TAKER", "EXPIRE_MAKER", "EXPIRE_BOTH")
STOP_TYPES = ("STOP", "STOP_MARKET", "TRAILING_STOP_MARKET")


def binance_order_new(prefix: str, segments: list[str], families: list[str], *, coin_m: bool
                      ) -> dict[str, object]:
    params: dict[str, dict[str, object]] = {
        "symbol": pat(SYM_CM if coin_m else SYM_UM, req=True),
        "side": enum("BUY", "SELL", req=True),
        "positionSide": enum("BOTH"),
        "type": enum("LIMIT", "MARKET", req=True),
        "timeInForce": (enum("GTC", "IOC", "FOK", "GTX") if coin_m
                        else enum("GTC", "IOC", "FOK", "GTX", "GTD")),
        "quantity": pat(CONTRACTS, req=True) if coin_m else dec(req=True),
        "price": dec(),
        "reduceOnly": boolean(),
        "newClientOrderId": cid(),
        "selfTradePreventionMode": enum(*STP, req=not coin_m),
        "newOrderRespType": enum("ACK", "RESULT"),
    }
    rules = [
        rule([IN("type", "MARKET")], [IN("reduceOnly", "true"), ABSENT("price"),
                                      ABSENT("timeInForce")],
             "4.6: MARKET only with reduceOnly=true"),
        rule([IN("type", "LIMIT")] if coin_m else [IN("type", "LIMIT"), ABSENT("priceMatch")],
             [PRESENT("price"), PRESENT("timeInForce")],
             "4.6: a risk-increasing order is LIMIT with a price and a timeInForce"),
    ]
    if coin_m:
        rules.append(rule([], [IN("reduceOnly", "true")],
                          "4.6 / Q22: COIN-M risk-increasing writes stay refused until P5 C-11's "
                          "COIN-M algo parameters are VERIFIED and Q24 is answered"))
    else:
        params["goodTillDate"] = integer(1, 253402300799000)
        params["priceMatch"] = enum("OPPONENT", "OPPONENT_5", "QUEUE", "QUEUE_5")
        rules += [
            rule([PRESENT("priceMatch")], [IN("reduceOnly", "true"), ABSENT("price")],
                 "4.6: no priceMatch on risk-increasing orders (refused by name on entries)"),
            rule([IN("timeInForce", "GTD")], [PRESENT("goodTillDate")],
                 "DOC: GTD carries goodTillDate"),
            rule([PRESENT("goodTillDate")], [IN("timeInForce", "GTD")],
                 "DOC: goodTillDate only with GTD"),
        ]
    return row(
        f"{prefix}-ORDER-NEW", "WRITE", "POST", segments,
        "/dapi/v1/order" if coin_m else "/fapi/v1/order",
        families=families, weight=1 if coin_m else 0,
        weight_source=("COIN-M IP weight UNVERIFIED: costed 1 (conservative)" if coin_m
                       else "P5 4.4: ORDER count 1, IP 0"),
        params=params, rules=rules,
        why="4.6 Binance POST order; P5 4.4 WRITE_TABLE",
    )


def binance_algo_new(prefix: str, segments: list[str], families: list[str], *, coin_m: bool
                     ) -> dict[str, object]:
    params: dict[str, dict[str, object]] = {
        "algoType": enum("CONDITIONAL", req=True),
        "symbol": pat(SYM_CM if coin_m else SYM_UM, req=True),
        "side": enum("BUY", "SELL", req=True),
        "positionSide": enum("BOTH"),
        "type": enum("STOP_MARKET", "TAKE_PROFIT_MARKET", "STOP", "TAKE_PROFIT",
                     "TRAILING_STOP_MARKET", req=True),
        "timeInForce": enum("GTC", "IOC", "FOK", "GTX"),
        "quantity": pat(CONTRACTS) if coin_m else dec(),
        "price": dec(),
        "triggerPrice": dec(),
        "workingType": enum("MARK_PRICE", "CONTRACT_PRICE"),
        "priceProtect": enum("TRUE", "FALSE"),
        "reduceOnly": boolean(),
        "closePosition": enum("true"),
        "clientAlgoId": cid(),
        "activatePrice": dec(),
        "callbackRate": dec(),
        "selfTradePreventionMode": enum(*STP),
        "newOrderRespType": enum("ACK", "RESULT"),
    }
    rules = [
        rule([ABSENT("closePosition")], [IN("reduceOnly", "true")],
             "4.6: algo orders closePosition=true or reduceOnly=true ONLY"),
        rule([PRESENT("closePosition")], [ABSENT("quantity"),
                                          IN("type", "STOP_MARKET", "TAKE_PROFIT_MARKET")],
             "DOC -4137: no quantity with closePosition; closePosition only on the MARKET types"),
        rule([IN("type", *STOP_TYPES)], [IN("workingType", "MARK_PRICE"),
                                        NOT_IN("priceProtect", "TRUE")],
             "4.6: STOP, STOP_MARKET and TRAILING_STOP_MARKET require workingType=MARK_PRICE and "
             "priceProtect absent or false (G1: an omission is refused; the venue default is "
             "contract price, QR-07)"),
        rule([IN("type", "STOP_MARKET", "TAKE_PROFIT_MARKET", "STOP", "TAKE_PROFIT")],
             [PRESENT("triggerPrice"), ABSENT("callbackRate"), ABSENT("activatePrice")],
             "DOC: a stop or take-profit carries triggerPrice, no trailing fields"),
        rule([IN("type", "STOP", "TAKE_PROFIT")], [PRESENT("price")],
             "DOC: the limit stop types carry a price"),
        rule([IN("type", "STOP_MARKET", "TAKE_PROFIT_MARKET", "TRAILING_STOP_MARKET")],
             [ABSENT("price"), ABSENT("timeInForce")],
             "DOC: the market stop types carry no price"),
        rule([IN("type", "TRAILING_STOP_MARKET")], [PRESENT("callbackRate"), ABSENT("triggerPrice")],
             "DOC: a trailing stop carries callbackRate"),
    ]
    forms = [{
        "form": "VALID_STOP",
        "all": [IN("algoType", "CONDITIONAL"), IN("type", "STOP_MARKET"),
                IN("workingType", "MARK_PRICE"), NOT_IN("priceProtect", "TRUE"),
                ABSENT("activatePrice"), ABSENT("callbackRate"), ABSENT("price")],
        "why": "4.5 VALID_STOP: Binance algo STOP_MARKET, MARK_PRICE, priceProtect false, no "
               "activatePrice or callbackRate; only STOP_MARKET can be a VALID_STOP (4.6)",
    }]
    return row(
        f"{prefix}-ALGO-NEW", "WRITE", "POST", segments,
        "/dapi/v1/algoOrder" if coin_m else "/fapi/v1/algoOrder",
        families=families, weight=1 if coin_m else 0,
        weight_source=("COIN-M IP weight UNVERIFIED (P5 C-11): costed 1 (conservative)" if coin_m
                       else "change log 2026-06-20: algoOrder weight follows the order limits"),
        params=params, rules=rules, protect_forms=forms,
        why="4.6 Binance POST algoOrder (algoType CONDITIONAL); P5 4.4"
            + ("; COIN-M parameters UNVERIFIED (P5 C-11)" if coin_m else ""),
    )


def binance_rows() -> list[dict[str, object]]:
    rows: list[dict[str, object]] = []
    for prefix, segments, families, coin_m, base in (
        ("BN-UM", UM, UM_FAMILIES, False, "/fapi/v1"),
        ("BN-CM", CM, CM_FAMILIES, True, "/dapi/v1"),
    ):
        symbol = pat(SYM_CM if coin_m else SYM_UM, req=True)
        rows.append(binance_order_new(prefix, segments, families, coin_m=coin_m))
        rows.append(row(
            f"{prefix}-ORDER-CANCEL", "WRITE", "DELETE", segments, f"{base}/order",
            families=families, weight=1, weight_source="DOC: DELETE order weight 1",
            params={"symbol": symbol, "origClientOrderId": cid()},
            why="4.6 DELETE order (by origClientOrderId); P5 4.4",
        ))
        amend: dict[str, dict[str, object]] = {
            "symbol": symbol,
            "side": enum("BUY", "SELL", req=True),
            "quantity": pat(CONTRACTS, req=True) if coin_m else dec(req=True),
            "price": dec(req=True),
            "origClientOrderId": cid(),
        }
        if not coin_m:
            amend["reduceOnly"] = boolean()
        rows.append(row(
            f"{prefix}-ORDER-AMEND", "WRITE", "PUT", segments, f"{base}/order",
            families=families, weight=1 if coin_m else 0,
            weight_source=("COIN-M IP weight UNVERIFIED: costed 1" if coin_m
                           else "P5 notes: PUT order IP 0"),
            params=amend,
            why="4.6 PUT order (an amend is re-checked as it will stand); P5 4.4 (LIMIT only; "
                "COIN-M needs price and quantity, DOC CM-UM C.2)",
        ))
        rows.append(binance_algo_new(prefix, segments, families, coin_m=coin_m))
        rows.append(row(
            f"{prefix}-ALGO-CANCEL", "WRITE", "DELETE", segments, f"{base}/algoOrder",
            families=families, weight=1, weight_source="DOC: DELETE algoOrder weight 1",
            params={"symbol": pat(SYM_CM if coin_m else SYM_UM), "clientAlgoId": cid()},
            why="4.6 DELETE algoOrder (by clientAlgoId); P5 4.4",
        ))
        rows.append(row(
            f"{prefix}-LEVERAGE", "WRITE", "POST", segments, f"{base}/leverage",
            families=families, weight=1, weight_source="DOC: leverage weight 1",
            params={"symbol": symbol, "leverage": integer(1, 50, req=True)},
            why="4.6 POST leverage (1..50; SETTING, flat-only, G15)",
        ))
        rows.append(row(
            f"{prefix}-MARGIN-TYPE", "WRITE", "POST", segments, f"{base}/marginType",
            families=families, weight=1, weight_source="DOC: marginType weight 1",
            params={"symbol": symbol, "marginType": enum("ISOLATED", req=True)},
            why="4.6 POST marginType (ISOLATED only)",
        ))
        for method, suffix in (("POST", "NEW"), ("PUT", "KEEP")):
            rows.append(row(
                f"{prefix}-LISTEN-KEY-{suffix}", "WRITE", method, segments,
                f"{base}/listenKey", families=families, weight=1,
                weight_source="DOC: listenKey weight 1", params={}, minter="GUARD",
                why="4.6 POST and PUT listenKey (sbox's own user stream only: core never holds a "
                    "listenKey, ATK-21)",
            ))
    um_reads = [
        ("ORDER", "/fapi/v1/order", 1, None),
        ("ALGO-ORDER", "/fapi/v1/algoOrder", 1, None),
        ("OPEN-ORDERS", "/fapi/v1/openOrders", 1, 40),
        ("OPEN-ALGO-ORDERS", "/fapi/v1/openAlgoOrders", 1, 40),
        ("ALL-ORDERS", "/fapi/v1/allOrders", 5, None),
        ("ALL-ALGO-ORDERS", "/fapi/v1/allAlgoOrders", 5, None),
        ("USER-TRADES", "/fapi/v1/userTrades", 5, None),
        ("FORCE-ORDERS", "/fapi/v1/forceOrders", 20, 50),
        ("INCOME", "/fapi/v1/income", 30, None),
        ("SYMBOL-CONFIG", "/fapi/v1/symbolConfig", 5, None),
        ("ACCOUNT-CONFIG", "/fapi/v1/accountConfig", 5, None),
        ("POSITION-SIDE-DUAL", "/fapi/v1/positionSide/dual", 30, None),
        ("MULTI-ASSETS-MARGIN", "/fapi/v1/multiAssetsMargin", 30, None),
        ("API-TRADING-STATUS", "/fapi/v1/apiTradingStatus", 1, 10),
        ("LEVERAGE-BRACKET", "/fapi/v1/leverageBracket", 1, None),
        ("COMMISSION-RATE", "/fapi/v1/commissionRate", 20, None),
        ("ORDER-AMENDMENT", "/fapi/v1/orderAmendment", 1, None),
        ("POSITION-RISK", "/fapi/v3/positionRisk", 5, None),
        ("BALANCE", "/fapi/v3/balance", 5, None),
        ("ACCOUNT", "/fapi/v3/account", 5, None),
    ]
    for name, path, weight, without in um_reads:
        rows.append(read(f"BN-UM-R-{name}", UM, path, weight, "P5 4.5 (DOC weight)",
                         without=without, families=UM_FAMILIES))
    unverified = "P5 4.5 twin; DOC weight not in the saved sources: costed at the venue maximum"
    cm_reads: list[tuple[str, str, int | None, int | None, str]] = [
        ("ORDER", "/dapi/v1/order", 1, None, "P5 4.5 twin; weight as USD-M (connector)"),
        ("OPEN-ORDERS", "/dapi/v1/openOrders", 1, 40,
         "P5 4.5 twin; endpoints.py: COIN-M openOrders costs the same (connector)"),
        ("OPEN-ALGO-ORDERS", "/dapi/v1/openAlgoOrders", None, None, unverified),
        ("ALL-ORDERS", "/dapi/v1/allOrders", 5, None,
         "P5 4.5 twin; endpoints.py: 'After CM migration: 5 flat' (measured counter)"),
        ("USER-TRADES", "/dapi/v1/userTrades", None, None, unverified),
        ("FORCE-ORDERS", "/dapi/v1/forceOrders", None, None, unverified),
        ("INCOME", "/dapi/v1/income", None, None, unverified),
        ("POSITION-RISK", "/dapi/v1/positionRisk", 5, None,
         "P5 4.5 twin; endpoints.py: MEASURED 2026-10-10, 5"),
        ("BALANCE", "/dapi/v1/balance", None, None, unverified),
        ("ACCOUNT", "/dapi/v1/account", None, None, unverified),
        ("LEVERAGE-BRACKET", "/dapi/v2/leverageBracket", None, None, unverified),
        ("COMMISSION-RATE", "/dapi/v1/commissionRate", None, None, unverified),
    ]
    for name, path, weight, without, source in cm_reads:
        rows.append(read(f"BN-CM-R-{name}", CM, path, weight, source, without=without,
                         families=CM_FAMILIES))
    rows.append(read("BN-R-API-RESTRICTIONS", ["USD_M", "COIN_M"],
                     "/sapi/v1/account/apiRestrictions", 1,
                     "P5 4.5: spot host, weight 1 (the only /sapi row, 4.6)",
                     families=[*UM_FAMILIES, *CM_FAMILIES]))
    return rows


def binance() -> dict[str, object]:
    return {
        "format": 1,
        "venue": "BINANCE",
        "why": "si-design 4.6 Binance USD-M and COIN-M; P5 4.4, 4.5 and AMENDMENT 5 section 3",
        "domains": ["binance.com"],
        "write_encoding": "QUERY",
        "max_read_weight": 200,
        "segments": {
            "USD_M": {"hosts": ["fapi.binance.com"], "families": UM_FAMILIES, "slot": "MAIN"},
            "COIN_M": {"hosts": ["dapi.binance.com"], "families": CM_FAMILIES, "slot": "MAIN"},
            "BINANCE_SPOT": {"hosts": [], "families": ["SPOT"], "slot": "MAIN"},
            "BINANCE_MARGIN": {"hosts": [], "families": ["MARGIN"], "slot": "MAIN"},
            "BINANCE_OPTIONS": {"hosts": [], "families": ["OPTION", "OPTION_TRADFI"],
                                "slot": "MAIN"},
            "BINANCE_STOCKS": {"hosts": [], "families": ["STOCK"], "slot": "MAIN"},
            "BINANCE_CONVERT": {"hosts": [], "families": ["CONVERT"], "slot": "MAIN"},
        },
        "row_hosts": {"BN-R-API-RESTRICTIONS": ["api.binance.com"]},
        "read_prefixes": [
            {"host": "fapi.binance.com", "prefix": "/fapi/v1/", "segments": UM, "pool": "IP"},
            {"host": "fapi.binance.com", "prefix": "/fapi/v2/", "segments": UM, "pool": "IP"},
            {"host": "fapi.binance.com", "prefix": "/fapi/v3/", "segments": UM, "pool": "IP"},
            {"host": "dapi.binance.com", "prefix": "/dapi/v1/", "segments": CM, "pool": "IP"},
            {"host": "dapi.binance.com", "prefix": "/dapi/v2/", "segments": CM, "pool": "IP"},
        ],
        "rows": binance_rows(),
        "deny": [
            *tokens(
                ("allopenorders", "P5 4.4: allOpenOrders refused by name (cancel-all)"),
                ("algoopenorders", "P5 4.4: algoOpenOrders refused by name (cancel-all)"),
                ("positionmargin", "4.6 / P5 4.4: positionMargin (add-margin) refused by name"),
            ),
            deny_path("/fapi/v1/order/test", "4.6 / P5 4.4: /order/test"),
            deny_path("/dapi/v1/order/test", "4.6 / P5 4.4: /order/test"),
            deny_path("/fapi/v1/positionSide/dual", "4.6: positionSide dual (POST)", ["POST"]),
            deny_path("/dapi/v1/positionSide/dual", "4.6: positionSide dual (POST)", ["POST"]),
            deny_path("/fapi/v1/multiAssetsMargin", "4.6: multi-assets (POST)", ["POST"]),
            deny_path("/fapi/v1/listenKey", "4.6: listenKey DELETE", ["DELETE"]),
            deny_path("/dapi/v1/listenKey", "4.6: listenKey DELETE", ["DELETE"]),
            deny_path("/fapi/v1/stock/contract", "FV-L10: the TradFi agreement is his act"),
            deny_prefix("/sapi/v1/algo/", "C-FV14: venue execution services (TWAP, VP)"),
            deny_prefix("/sapi/v1/portfolio/", "readme :78: Portfolio Margin refused"),
            deny_prefix("/sapi/v1/asset/", "4.6: every path containing asset (Binance asset "
                        "service: transfers, dust conversion, dividends)"),
            deny_prefix("/sapi/", "4.6: every /sapi path except the one GET (the FV products "
                        "keep their own prefixes, judged by their selectors)",
                        except_=["/sapi/v1/account/apiRestrictions", "/sapi/v1/margin/",
                                 "/sapi/v1/convert/", "/sapi/v1/equity/"]),
            deny_path("/sapi/v1/account/apiRestrictions", "4.6: the one /sapi row is a GET",
                      WRITE_METHODS),
            deny_path("/sapi/v1/margin/isolated/account",
                      "FV-L10: enabling or disabling an isolated margin account is his act"),
            deny_path("/sapi/v1/equity/account/disclaimer", "FV-L10: the stocks disclaimer is his"),
            deny_host("papi.binance.com", "readme :78 / FV 5.2: Portfolio Margin refused"),
            deny_param("positionSide", allowed=["BOTH"],
                       why="4.6 / P5 AMENDMENT 5: positionSide other than BOTH"),
        ],
        "selectors": [
            selector("BINANCE_SPOT", host="api.binance.com", prefix="/api/",
                     why="FV 5.2 Spot: api.binance.com /api/v3 (not built)"),
            selector("BINANCE_MARGIN", host="api.binance.com", prefix="/sapi/v1/margin/",
                     why="FV 5.2 isolated margin (not built)"),
            selector("BINANCE_CONVERT", host="api.binance.com", prefix="/sapi/v1/convert/",
                     why="FV 5.2 Convert (not built)"),
            selector("BINANCE_CONVERT", host="fapi.binance.com", prefix="/fapi/v1/convert/",
                     why="FV 5.2 Futures Convert (not built)"),
            selector("BINANCE_STOCKS", host="api.binance.com", prefix="/sapi/v1/equity/",
                     why="FV 5.2 US Stocks (not built)"),
            selector("BINANCE_OPTIONS", host="eapi.binance.com", why="FV 5.2 Options (not built)"),
            selector("USD_M", host="fapi.binance.com", why="the USD-M host"),
            selector("COIN_M", host="dapi.binance.com", why="the COIN-M host"),
        ],
        "replace": [],
        "constants": {},
    }


# --- Bybit ------------------------------------------------------------------------------------

BY = ["BYBIT_LINEAR"]
BY_FAMILIES = ["CRYPTO_PERPETUAL"]
SYM_BY = r"^[A-Z0-9]{2,30}USDT$"
TRIGGER_BY = ("LastPrice", "IndexPrice", "MarkPrice")


def bybit_rows() -> list[dict[str, object]]:
    category = enum("linear", req=True)
    symbol = pat(SYM_BY, req=True)
    return [
        row(
            "BY-ORDER-CREATE", "WRITE", "POST", BY, "/v5/order/create", families=BY_FAMILIES,
            weight=1, weight_source="per-UID endpoint limit; G18 Bybit counts requests",
            params={
                "category": category,
                "symbol": symbol,
                "side": enum("Buy", "Sell", req=True),
                "orderType": enum("Limit", "Market", req=True),
                "qty": dec(req=True),
                "price": dec(),
                "timeInForce": enum("GTC", "IOC", "FOK", "PostOnly"),
                "orderLinkId": cid(),
                "positionIdx": enum("0", json_type="number"),
                "reduceOnly": boolean(),
                "closeOnTrigger": boolean(),
                "triggerPrice": dec(),
                "triggerDirection": enum("1", "2", json_type="number"),
                "triggerBy": enum(*TRIGGER_BY),
                "smpType": enum("CancelMaker", "CancelTaker", "CancelBoth", req=True),
                "takeProfit": dec(),
                "stopLoss": dec(),
                "tpTriggerBy": enum(*TRIGGER_BY),
                "slTriggerBy": enum(*TRIGGER_BY),
                "tpslMode": enum("Full", "Partial"),
                "tpLimitPrice": dec(),
                "slLimitPrice": dec(),
                "tpOrderType": enum("Market", "Limit"),
                "slOrderType": enum("Market", "Limit"),
            },
            rules=[
                rule([IN("orderType", "Market")], [IN("reduceOnly", "true"), ABSENT("price")],
                     "4.6: Market only when reduce-only"),
                rule([IN("orderType", "Limit")], [PRESENT("price")],
                     "4.6: Limit for risk-increasing orders (with a price)"),
                rule([PRESENT("triggerPrice")],
                     [IN("reduceOnly", "true"), PRESENT("triggerDirection"), PRESENT("triggerBy")],
                     "4.6: a triggerPrice implies reduceOnly (and a stated direction and trigger)"),
                rule([PRESENT("triggerDirection")], [PRESENT("triggerPrice")],
                     "DOC: triggerDirection belongs to a conditional order"),
                rule([IN("side", "Sell"), IN("triggerDirection", "2")],
                     [IN("triggerBy", "MarkPrice")],
                     "4.6: a triggerPrice on the stop-loss side requires triggerBy=MarkPrice "
                     "(a Sell that triggers on a fall closes a long at a loss)"),
                rule([IN("side", "Buy"), IN("triggerDirection", "1")],
                     [IN("triggerBy", "MarkPrice")],
                     "4.6: a triggerPrice on the stop-loss side requires triggerBy=MarkPrice "
                     "(a Buy that triggers on a rise closes a short at a loss)"),
                rule([PRESENT("stopLoss")], [IN("slTriggerBy", "MarkPrice")],
                     "4.6: any stopLoss requires slTriggerBy=MarkPrice"),
                rule([IN("closeOnTrigger", "true")], [IN("reduceOnly", "true")],
                     "4.5 Effect: closeOnTrigger is a reduce flag; written with reduceOnly"),
            ],
            protect_forms=[
                {"form": "VALID_STOP", "all": [
                    IN("orderType", "Market"), PRESENT("triggerPrice"),
                    IN("triggerBy", "MarkPrice"), IN("reduceOnly", "true"),
                    IN("closeOnTrigger", "true"), IN("side", "Sell"), IN("triggerDirection", "2")],
                 "why": "4.5 VALID_STOP Bybit (a): Market, triggerPrice, MarkPrice, reduceOnly, "
                        "closeOnTrigger, the direction of a long's stop"},
                {"form": "VALID_STOP", "all": [
                    IN("orderType", "Market"), PRESENT("triggerPrice"),
                    IN("triggerBy", "MarkPrice"), IN("reduceOnly", "true"),
                    IN("closeOnTrigger", "true"), IN("side", "Buy"), IN("triggerDirection", "1")],
                 "why": "4.5 VALID_STOP Bybit (a): the direction of a short's stop"},
                {"form": "VALID_STOP", "all": [
                    PRESENT("stopLoss"), IN("slTriggerBy", "MarkPrice"), IN("tpslMode", "Full"),
                    NOT_IN("slOrderType", "Limit")],
                 "why": "4.5 VALID_STOP Bybit (b): an attached stopLoss with tpslMode Full and "
                        "slTriggerBy MarkPrice (Full mode supports only Market)"},
            ],
            why="4.6 Bybit POST /v5/order/create (category linear)",
        ),
        row(
            "BY-ORDER-AMEND", "WRITE", "POST", BY, "/v5/order/amend", families=BY_FAMILIES,
            weight=1, weight_source="per-UID endpoint limit",
            params={
                "category": category, "symbol": symbol, "orderLinkId": cid(),
                "qty": dec(), "price": dec(), "triggerPrice": dec(),
                "triggerBy": enum(*TRIGGER_BY),
                "takeProfit": dec(extras=("0",)), "stopLoss": dec(extras=("0",)),
                "tpTriggerBy": enum(*TRIGGER_BY), "slTriggerBy": enum(*TRIGGER_BY),
                "tpLimitPrice": dec(), "slLimitPrice": dec(),
            },
            rules=[
                rule([PRESENT("stopLoss"), NOT_IN("stopLoss", "0")],
                     [IN("slTriggerBy", "MarkPrice")],
                     "4.6: any stopLoss requires slTriggerBy=MarkPrice (\"0\" is a cancel, 4.5)"),
            ],
            why="4.6 Bybit POST /v5/order/amend (by orderLinkId)",
        ),
        row(
            "BY-ORDER-CANCEL", "WRITE", "POST", BY, "/v5/order/cancel", families=BY_FAMILIES,
            weight=1, weight_source="per-UID endpoint limit",
            params={"category": category, "symbol": symbol, "orderLinkId": cid()},
            why="4.6 Bybit POST /v5/order/cancel (by orderLinkId)",
        ),
        row(
            "BY-SET-LEVERAGE", "WRITE", "POST", BY, "/v5/position/set-leverage",
            families=BY_FAMILIES, weight=1, weight_source="per-UID settings limit",
            params={"category": category, "symbol": symbol,
                    "buyLeverage": integer(1, 50, req=True),
                    "sellLeverage": integer(1, 50, req=True)},
            rules=[rule([], [SAME("buyLeverage", "sellLeverage")],
                        "4.6: buy = sell, at most 50 (SETTING, flat-only, G15)")],
            why="4.6 Bybit POST /v5/position/set-leverage",
        ),
        row(
            "BY-TRADING-STOP", "WRITE", "POST", BY, "/v5/position/trading-stop",
            families=BY_FAMILIES, weight=1, weight_source="per-UID endpoint limit",
            params={
                "category": category, "symbol": symbol,
                "tpslMode": enum("Full", "Partial", req=True),
                "positionIdx": enum("0", req=True, json_type="number"),
                "takeProfit": dec(extras=("0",)), "stopLoss": dec(extras=("0",)),
                "trailingStop": dec(extras=("0",)), "activePrice": dec(),
                "tpTriggerBy": enum(*TRIGGER_BY), "slTriggerBy": enum(*TRIGGER_BY),
                "tpSize": dec(), "slSize": dec(), "tpLimitPrice": dec(), "slLimitPrice": dec(),
                "tpOrderType": enum("Market", "Limit"), "slOrderType": enum("Market", "Limit"),
            },
            rules=[
                rule([PRESENT("stopLoss"), NOT_IN("stopLoss", "0")],
                     [IN("slTriggerBy", "MarkPrice")],
                     "4.6: stopLoss requires slTriggerBy=MarkPrice (\"0\" is a cancel)"),
            ],
            protect_forms=[{"form": "VALID_STOP", "all": [
                IN("tpslMode", "Full"), PRESENT("stopLoss"), NOT_IN("stopLoss", "0"),
                IN("slTriggerBy", "MarkPrice"), NOT_IN("slOrderType", "Limit")],
                "why": "4.5 VALID_STOP Bybit (b): trading-stop with tpslMode Full and slTriggerBy "
                       "MarkPrice; trailingStop never counts as cover"}],
            why="4.6 Bybit POST /v5/position/trading-stop",
        ),
        row(
            "BY-SWITCH-MODE", "WRITE", "POST", BY, "/v5/position/switch-mode",
            families=BY_FAMILIES, weight=1, weight_source="per-UID settings limit",
            params={"category": category, "symbol": pat(SYM_BY), "coin": enum("USDT"),
                    "mode": enum("0", req=True, json_type="number")},
            rules=[
                rule([PRESENT("symbol")], [ABSENT("coin")], "DOC: symbol or coin, not both"),
                rule([ABSENT("symbol")], [PRESENT("coin")], "DOC: symbol or coin is required"),
            ],
            why="4.6 Bybit POST /v5/position/switch-mode (mode 0, one-way; only while flat)",
        ),
        row(
            "BY-SET-MARGIN-MODE", "WRITE", "POST", BY, "/v5/account/set-margin-mode",
            families=BY_FAMILIES, weight=1, weight_source="per-UID settings limit",
            params={"setMarginMode": enum("ISOLATED_MARGIN", req=True)},
            why="4.6 Bybit POST /v5/account/set-margin-mode (ISOLATED_MARGIN; only while flat)",
        ),
        read("BY-R-QUERY-API", BY, "/v5/user/query-api", 1,
             "4.6: the one /v5/user read (key permissions)", families=BY_FAMILIES),
    ]


def bybit() -> dict[str, object]:
    hosts = ["api.bybit.com", "api.bytick.com"]
    return {
        "format": 1,
        "venue": "BYBIT",
        "why": "si-design 4.6 Bybit; MV17, MV18, MV22 (P5 AMENDMENT 5 section 3)",
        "domains": ["bybit.com", "bytick.com"],
        "write_encoding": "JSON",
        "max_read_weight": 1,
        "segments": {
            "BYBIT_LINEAR": {"hosts": hosts, "families": BY_FAMILIES, "slot": "MAIN"},
            "BYBIT_LINEAR_USDC": {"hosts": [], "families": ["CRYPTO_PERPETUAL"], "slot": "MAIN"},
            "BYBIT_LINEAR_DATED": {"hosts": [], "families": ["DATED_LINEAR"], "slot": "MAIN"},
            "BYBIT_INVERSE": {"hosts": [], "families": ["INVERSE_PERPETUAL", "DATED_INVERSE"],
                              "slot": "MAIN"},
            "BYBIT_SPOT": {"hosts": [], "families": ["SPOT", "SPOT_TOKENIZED", "MARGIN"],
                           "slot": "MAIN"},
            "BYBIT_OPTION": {"hosts": [], "families": ["OPTION", "OPTION_TRADFI"], "slot": "SUB"},
            "BYBIT_SPREAD": {"hosts": [], "families": ["EXCHANGE_SPREAD"], "slot": "MAIN"},
            "BYBIT_CONVERT": {"hosts": [], "families": ["CONVERT"], "slot": "MAIN"},
        },
        "row_hosts": {},
        "read_prefixes": [
            {"host": host, "prefix": prefix, "segments": BY, "pool": "IP"}
            for host in hosts
            for prefix in ("/v5/order/", "/v5/position/", "/v5/execution/", "/v5/account/",
                           "/v5/market/")
        ],
        "rows": bybit_rows(),
        "deny": [
            *tokens(("addmargin", "4.6: add-margin and set-auto-add-margin")),
            deny_prefix("/v5/user/", "4.6: Bybit /v5/user/* writes (update-api can change key "
                        "permissions)", methods=WRITE_METHODS),
            deny_prefix("/v5/strategy/", "C-FV14: venue execution services refused by name"),
            deny_prefix("/v5/asset/", "4.6: every path containing asset (Convert is an FV "
                        "product judged by its selector)", except_=["/v5/asset/exchange/"]),
            deny_path("/v5/account/upgrade-to-uta", "FV-L10: account upgrades are his act"),
            deny_path("/v5/spot-margin-trade/switch-mode", "FV-L10: the spot-margin quiz is his"),
            deny_path("/v5/account/borrow", "FV-L7: a standalone borrow is refused by name"),
            deny_param("positionIdx", allowed=["0"], why="4.6: positionIdx 0 (one-way) only"),
        ],
        "selectors": [
            selector("BYBIT_SPOT", when=[IN("category", "spot")], why="FV 5.3 Spot (not built)"),
            selector("BYBIT_OPTION", when=[IN("category", "option")],
                     why="FV 5.3 Options, SUB slot (not built)"),
            selector("BYBIT_INVERSE", when=[IN("category", "inverse")],
                     why="FV 5.3 inverse (not built)"),
            selector("BYBIT_LINEAR_USDC", when=[IN("category", "linear"),
                                                MATCHES("symbol", r"^[A-Z0-9]+PERP$")],
                     why="FV 5.3 USDC perpetuals (not built; MV7 excluded)"),
            selector("BYBIT_LINEAR_DATED",
                     when=[IN("category", "linear"),
                           MATCHES("symbol", r"^[A-Z0-9]+-[0-9]{2}[A-Z]{3}[0-9]{2}$")],
                     why="FV 5.3 USDT dated futures (not built)"),
            selector("BYBIT_LINEAR", when=[IN("category", "linear")],
                     why="the designed USDT perpetuals"),
            selector("BYBIT_SPREAD", prefix="/v5/spread/", why="FV 5.3 spread trading (not built)"),
            selector("BYBIT_CONVERT", prefix="/v5/asset/exchange/",
                     why="FV 5.3 Convert (not built)"),
            selector("BYBIT_SPOT", prefix="/v5/spot-margin-trade/",
                     why="FV 5.3 spot margin (not built)"),
        ],
        "replace": [],
        "constants": {},
    }


# --- OKX --------------------------------------------------------------------------------------

OK = ["OKX_SWAP"]
OK_FAMILIES = ["CRYPTO_PERPETUAL"]
INST = r"^[A-Z0-9]{1,20}-USDT-SWAP$"


def okx_rows() -> list[dict[str, object]]:
    inst = pat(INST, req=True)
    td = enum("isolated", req=True)
    tag = pat(r"^[A-Za-z0-9]{1,16}$")
    exp_time = {"expTime": integer(1, 253402300799000)}
    return [
        row(
            "OK-ORDER", "WRITE", "POST", OK, "/api/v5/trade/order", families=OK_FAMILIES,
            weight=1, weight_source="per-endpoint limit",
            params={
                "instId": inst, "tdMode": td, "side": enum("buy", "sell", req=True),
                "ordType": enum("limit", "post_only", "ioc", "fok", "market", "optimal_limit_ioc",
                                req=True),
                "sz": dec(req=True), "px": dec(), "reduceOnly": boolean(), "clOrdId": cid(),
                "stpMode": enum("cancel_maker", "cancel_taker", "cancel_both", req=True),
                "posSide": enum("net"), "tag": tag,
            },
            headers=exp_time,
            rules=[
                rule([IN("ordType", "market", "optimal_limit_ioc")],
                     [IN("reduceOnly", "true"), ABSENT("px")],
                     "4.6: market and optimal_limit_ioc only with reduceOnly"),
                rule([IN("ordType", "limit", "post_only", "ioc", "fok")], [PRESENT("px")],
                     "4.6: limit, post_only, ioc or fok for risk-increasing orders (with a price)"),
            ],
            why="4.6 OKX POST /api/v5/trade/order (instId *-USDT-SWAP, tdMode isolated, "
                "attachAlgoOrds refused by the closed schema; MV18 expTime header)",
        ),
        row(
            "OK-AMEND", "WRITE", "POST", OK, "/api/v5/trade/amend-order", families=OK_FAMILIES,
            weight=1, weight_source="per-endpoint limit",
            params={"instId": inst, "clOrdId": cid(), "newSz": dec(), "newPx": dec(),
                    "cxlOnFail": boolean(), "reqId": pat(r"^[A-Za-z0-9]{1,32}$")},
            headers=exp_time,
            rules=[rule([ABSENT("newSz")], [PRESENT("newPx")], "DOC: newSz or newPx")],
            why="4.6 OKX POST /api/v5/trade/amend-order (attachAlgoOrds, and so newSl*, stays "
                "refused with the closed schema of the order row)",
        ),
        row(
            "OK-CANCEL", "WRITE", "POST", OK, "/api/v5/trade/cancel-order", families=OK_FAMILIES,
            weight=1, weight_source="per-endpoint limit",
            params={"instId": inst, "clOrdId": cid()}, headers=exp_time,
            why="4.6 OKX POST /api/v5/trade/cancel-order",
        ),
        row(
            "OK-ALGO", "WRITE", "POST", OK, "/api/v5/trade/order-algo", families=OK_FAMILIES,
            weight=1, weight_source="per-endpoint limit",
            params={
                "instId": inst, "tdMode": td, "side": enum("buy", "sell", req=True),
                "ordType": enum("conditional", "oco", "move_order_stop", req=True),
                "sz": dec(), "closeFraction": enum("1"),
                "reduceOnly": enum("true", req=True, json_type="bool"),
                "algoClOrdId": cid(),
                "slTriggerPx": dec(), "slOrdPx": dec(extras=("-1",)),
                "slTriggerPxType": enum("last", "index", "mark"),
                "tpTriggerPx": dec(), "tpOrdPx": dec(extras=("-1",)),
                "tpTriggerPxType": enum("last", "index", "mark"),
                "callbackRatio": dec(), "callbackSpread": dec(), "activePx": dec(),
                "posSide": enum("net"), "tag": tag, "cxlOnClosePos": boolean(),
            },
            rules=[
                rule([PRESENT("slTriggerPx")], [IN("slTriggerPxType", "mark"), PRESENT("slOrdPx")],
                     "4.6: conditional and oco require slTriggerPxType=mark (an omission is "
                     "refused: the venue default is last)"),
                rule([PRESENT("tpTriggerPx")], [PRESENT("tpOrdPx")],
                     "DOC: a TP trigger has a price"),
                rule([IN("ordType", "conditional", "oco")],
                     [ABSENT("callbackRatio"), ABSENT("callbackSpread"), ABSENT("activePx")],
                     "DOC: trailing fields only on move_order_stop"),
                rule([IN("ordType", "conditional"), ABSENT("slTriggerPx")],
                     [PRESENT("tpTriggerPx")],
                     "DOC: a conditional order has a stop-loss or a take-profit"),
                rule([IN("ordType", "oco")], [PRESENT("slTriggerPx"), PRESENT("tpTriggerPx")],
                     "DOC: an oco has both legs"),
                rule([IN("ordType", "move_order_stop")], [ABSENT("slTriggerPx"),
                                                          ABSENT("tpTriggerPx")],
                     "4.6: move_order_stop is allowed but never counts as cover"),
                rule([IN("ordType", "move_order_stop"), ABSENT("callbackRatio")],
                     [PRESENT("callbackSpread")], "DOC: callbackRatio or callbackSpread"),
                rule([PRESENT("closeFraction")], [ABSENT("sz")], "DOC: sz or closeFraction"),
                rule([ABSENT("closeFraction")], [PRESENT("sz")], "DOC: sz or closeFraction"),
            ],
            protect_forms=[{"form": "VALID_STOP", "all": [
                IN("ordType", "conditional", "oco"), PRESENT("slTriggerPx"), IN("slOrdPx", "-1"),
                IN("slTriggerPxType", "mark"), IN("reduceOnly", "true")],
                "why": "4.5 VALID_STOP OKX: order-algo conditional, or the SL leg of an oco, with "
                       "slOrdPx -1, slTriggerPxType mark and reduceOnly true"}],
            why="4.6 OKX POST /api/v5/trade/order-algo (conditional, oco or move_order_stop, "
                "reduceOnly ONLY)",
        ),
        row(
            "OK-CANCEL-ALGOS", "WRITE", "POST", OK, "/api/v5/trade/cancel-algos",
            families=OK_FAMILIES, weight=1, weight_source="per-endpoint limit",
            params={"instId": inst, "algoClOrdId": cid()}, body="JSON_ARRAY_ONE",
            why="4.6 OKX POST /api/v5/trade/cancel-algos (one own algo per request: the array "
                "form of the DOC with exactly one element; a batch is refused by name)",
        ),
        row(
            "OK-SET-LEVERAGE", "WRITE", "POST", OK, "/api/v5/account/set-leverage",
            families=OK_FAMILIES, weight=1, weight_source="per-endpoint limit",
            params={"instId": inst, "lever": integer(1, 50, req=True),
                    "mgnMode": enum("isolated", req=True)},
            why="4.6 OKX POST /api/v5/account/set-leverage (mgnMode isolated, at most 50; "
                "SETTING, flat-only, G15)",
        ),
        row(
            "OK-SET-POSITION-MODE", "WRITE", "POST", OK, "/api/v5/account/set-position-mode",
            families=OK_FAMILIES, weight=1, weight_source="per-endpoint limit",
            params={"posMode": enum("net_mode", req=True)},
            why="4.6 OKX POST /api/v5/account/set-position-mode (net_mode, only while flat)",
        ),
        row(
            "OK-SET-ISOLATED-MODE", "WRITE", "POST", OK, "/api/v5/account/set-isolated-mode",
            families=OK_FAMILIES, weight=1, weight_source="per-endpoint limit",
            params={"isoMode": enum("automatic", req=True), "type": enum("CONTRACTS", req=True)},
            why="4.6 OKX POST /api/v5/account/set-isolated-mode (only while flat; never "
                "auto_transfers_ccy, FV-L12)",
        ),
    ]


def okx() -> dict[str, object]:
    hosts = ["www.okx.com", "openapi.okx.com"]
    spot_pair = r"^[A-Z0-9]+-[A-Z0-9]+$"
    return {
        "format": 1,
        "venue": "OKX",
        "why": "si-design 4.6 OKX; MV18, MV22 (P5 AMENDMENT 5 section 3)",
        "domains": ["okx.com"],
        "write_encoding": "JSON",
        "max_read_weight": 1,
        "segments": {
            "OKX_SWAP": {"hosts": hosts, "families": OK_FAMILIES, "slot": "MAIN"},
            "OKX_SWAP_INVERSE": {"hosts": [], "families": ["INVERSE_PERPETUAL"], "slot": "MAIN"},
            "OKX_FUTURES": {"hosts": [], "families": ["DATED_LINEAR", "DATED_INVERSE", "XPERP"],
                            "slot": "MAIN"},
            "OKX_SPOT": {"hosts": [], "families": ["SPOT", "SPOT_TOKENIZED"], "slot": "MAIN"},
            "OKX_MARGIN": {"hosts": [], "families": ["MARGIN"], "slot": "MAIN"},
            "OKX_OPTION": {"hosts": [], "families": ["OPTION", "OPTION_TRADFI"], "slot": "MAIN"},
            "OKX_EVENTS": {"hosts": [], "families": ["EVENT"], "slot": "MAIN"},
            "OKX_SPRD": {"hosts": [], "families": ["EXCHANGE_SPREAD"], "slot": "MAIN"},
            "OKX_CONVERT": {"hosts": [], "families": ["CONVERT"], "slot": "MAIN"},
        },
        "row_hosts": {},
        "read_prefixes": [
            {"host": host, "prefix": prefix, "segments": OK, "pool": "IP"}
            for host in hosts
            for prefix in ("/api/v5/account/", "/api/v5/trade/", "/api/v5/public/",
                           "/api/v5/market/")
        ],
        "rows": okx_rows(),
        "deny": [
            *tokens(("closeposition", "4.6: OKX close-position")),
            deny_prefix("/api/v5/users/", "4.6: OKX /api/v5/users/*"),
            deny_prefix("/api/v5/finance/", "4.6: OKX /api/v5/finance/*"),
            deny_prefix("/api/v5/asset/", "4.6: OKX /api/v5/asset/* (Convert is an FV product "
                        "judged by its selector)", except_=["/api/v5/asset/convert/"]),
            deny_path("/api/v5/account/position/margin-balance",
                      "4.6: add or reduce margin is refused (the X_pos upper bound, QR2-03)"),
            deny_path("/api/v5/account/set-account-level", "4.6 / FV-L10"),
            deny_path("/api/v5/account/move-positions", "4.6: only the exact WRITE rows of "
                      "/api/v5/account are writable"),
            deny_path("/api/v5/account/activate-option", "FV-L10"),
            deny_path("/api/v5/account/set-auto-loan", "FV-L7 / FV-L10"),
            deny_path("/api/v5/account/set-settle-currency", "FV-L10"),
            deny_path("/api/v5/account/set-collateral-assets", "FV-L10"),
            deny_prefix("/api/v5/rfq/", "FV 5.4: RFQ block trading is not reachable (catalogue)"),
            deny_param("posSide", allowed=["net"], why="4.6: net mode only"),
            deny_param("ordType", refused=["twap", "iceberg", "chase", "smart_iceberg", "trigger"],
                       path="/api/v5/trade/order-algo",
                       why="C-FV14: venue execution services refused by name (conditional and oco "
                           "stay for stops)"),
        ],
        "selectors": [
            selector("OKX_SPOT", when=[IN("instType", "SPOT")], why="FV 5.4 Spot (not built)"),
            selector("OKX_MARGIN", when=[IN("instType", "MARGIN")], why="FV 5.4 Margin"),
            selector("OKX_OPTION", when=[IN("instType", "OPTION")], why="FV 5.4 Options"),
            selector("OKX_FUTURES", when=[IN("instType", "FUTURES")], why="FV 5.4 dated futures"),
            selector("OKX_EVENTS", when=[IN("instType", "EVENTS")], why="FV 5.4 event contracts"),
            selector("OKX_SPOT", when=[IN("tdMode", "cash")], why="FV 5.4 Spot (tdMode cash)"),
            selector("OKX_OPTION",
                     when=[MATCHES("instId", r"^[A-Z0-9]+-[A-Z0-9_]+-[0-9]{6}-[0-9.]+-[CP]$")],
                     why="FV 5.4 Options"),
            selector("OKX_FUTURES", when=[MATCHES("instId", r"^[A-Z0-9]+-[A-Z0-9_]+-[0-9]{6}$")],
                     why="FV 5.4 dated futures"),
            selector("OKX_SWAP_INVERSE", when=[MATCHES("instId", r"^[A-Z0-9]+-USD-SWAP$")],
                     why="FV 5.4 inverse swaps"),
            selector("OKX_MARGIN", when=[MATCHES("instId", spot_pair),
                                         IN("tdMode", "isolated", "cross")],
                     why="FV 5.4 isolated or cross margin on a spot pair"),
            selector("OKX_SPOT", when=[MATCHES("instId", spot_pair)], why="FV 5.4 Spot pair"),
            selector("OKX_SWAP", when=[MATCHES("instId", r"^[A-Z0-9]+-USDT-SWAP$")],
                     why="the designed USDT swaps"),
            selector("OKX_SWAP", when=[IN("instType", "SWAP")], why="the swap instrument type"),
            selector("OKX_SPRD", prefix="/api/v5/sprd/", why="FV 5.4 Nitro spreads (not built)"),
            selector("OKX_CONVERT", prefix="/api/v5/asset/convert/", why="FV 5.4 Convert"),
            selector("OKX_CONVERT", prefix="/api/v5/trade/easy-convert",
                     why="FV 5.4 easy convert"),
        ],
        "replace": [],
        "constants": {},
    }


# --- Kraken -----------------------------------------------------------------------------------

KR = ["KRAKEN_PF"]
KR_FAMILIES = ["CRYPTO_PERPETUAL"]
SYM_KR = r"^PF_[A-Z0-9]{1,30}USD$"
KR_ID = r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$"
PROCESS_BEFORE = r"^[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(?:\.[0-9]{1,6})?Z$"
ENTRY_TYPES = ("lmt", "post", "ioc", "fok")
STOP_KR = ("stp", "take_profit", "trailing_stop")


def one_of_ids() -> list[dict[str, object]]:
    return [
        rule([PRESENT("cliOrdId")], [ABSENT("orderId")], "6.D: cliOrdId or orderId, not both"),
        rule([ABSENT("cliOrdId")], [PRESENT("orderId")], "6.D: cliOrdId or orderId"),
    ]


def kraken_rows() -> list[dict[str, object]]:
    symbol = pat(SYM_KR, req=True)
    ids = {"cliOrdId": cid(req=False), "orderId": pat(KR_ID)}
    sendorder_rules = [
        rule([IN("orderType", *ENTRY_TYPES)], [PRESENT("limitPrice")],
             "6.D KR-W1: RISK_INCREASING only as lmt, post, ioc or fok WITH limitPrice"),
        rule([IN("orderType", *STOP_KR)], [IN("reduceOnly", "true"), IN("triggerSignal", "mark")],
             "6.D KR-W1: stp, take_profit and trailing_stop ONLY with reduceOnly=true and "
             "triggerSignal=mark (an omission is refused, si G1)"),
        rule([IN("orderType", "stp", "take_profit")], [PRESENT("stopPrice")],
             "6.D KR-W1: stp and take_profit need stopPrice"),
        rule([IN("orderType", *ENTRY_TYPES, "mkt")],
             [ABSENT("stopPrice"), ABSENT("triggerSignal")],
             "DOC: stopPrice and triggerSignal belong to the trigger types"),
        rule([IN("orderType", "trailing_stop")], [ABSENT("stopPrice")],
             "DOC: a trailing_stop moves by its deviation, not by a stopPrice"),
        rule([IN("orderType", "stp", "mkt", "trailing_stop")], [ABSENT("limitPrice")],
             "6.D KR-W1: limitPrice REFUSED on stp (market on trigger); only a reduce-only "
             "take_profit may carry a limit"),
        rule([PRESENT("limitPriceOffsetValue")], [IN("orderType", "take_profit")],
             "6.D KR-W1: limitPriceOffset* only on a reduce-only take_profit"),
        rule([PRESENT("limitPriceOffsetUnit")], [IN("orderType", "take_profit")],
             "6.D KR-W1: limitPriceOffset* only on a reduce-only take_profit"),
        rule([IN("orderType", "trailing_stop")],
             [PRESENT("trailingStopMaxDeviation"), PRESENT("trailingStopDeviationUnit")],
             "6.D KR-W1: the trailing fields are required on a trailing_stop"),
        rule([PRESENT("trailingStopMaxDeviation")], [IN("orderType", "trailing_stop")],
             "6.D KR-W1: the trailing fields only on a trailing_stop"),
        rule([PRESENT("trailingStopDeviationUnit")], [IN("orderType", "trailing_stop")],
             "6.D KR-W1: the trailing fields only on a trailing_stop"),
        rule([IN("orderType", "mkt")],
             [IN("reduceOnly", "true"), ROLE_IN("cliOrdId", "gps", "gfl", "gfd")],
             "6.D KR-W1: mkt is refused from core; only a guard role with reduceOnly=true (B2's "
             "last resort while sbox holds no instruments table: that state is the guard's, SI6)"),
    ]
    return [
        row(
            "KR-W1", "WRITE", "POST", KR, "/derivatives/api/v3/sendorder", families=KR_FAMILIES,
            weight=10, weight_source="kr-design :553 cost 10", pool="DERIVATIVES",
            enabled=False,
            params={
                "orderType": enum("lmt", "post", "ioc", "fok", "mkt", "stp", "take_profit",
                                  "trailing_stop", req=True),
                "symbol": symbol, "side": enum("buy", "sell", req=True), "size": dec(req=True),
                "cliOrdId": cid(), "limitPrice": dec(), "stopPrice": dec(),
                "triggerSignal": enum("mark"), "reduceOnly": boolean(),
                "limitPriceOffsetValue": dec(),
                "limitPriceOffsetUnit": enum("QUOTE_CURRENCY", "PERCENT"),
                "trailingStopMaxDeviation": dec(), "trailingStopDeviationUnit": enum("PERCENT"),
                "processBefore": pat(PROCESS_BEFORE),
            },
            rules=sendorder_rules,
            protect_forms=[{"form": "VALID_STOP", "all": [
                IN("orderType", "stp"), IN("reduceOnly", "true"), IN("triggerSignal", "mark"),
                ABSENT("limitPrice"), ABSENT("limitPriceOffsetValue"),
                ABSENT("limitPriceOffsetUnit")],
                "why": "4.5 VALID_STOP Kraken / 6.D: sendorder stp, reduceOnly, triggerSignal mark, "
                       "no limitPrice or limitPriceOffset*"}],
            why="6.D KR-W1 POST sendorder (enabled=false until KR15 builds and pins the rows; "
                "the RACE-PRONE admitted-set and step tests and processBefore's timing are the "
                "guard's, SI6)",
        ),
        row(
            "KR-W2", "WRITE", "POST", KR, "/derivatives/api/v3/editorder", families=KR_FAMILIES,
            weight=10, weight_source="kr-design :553 cost 10", pool="DERIVATIVES", enabled=False,
            params={**ids, "size": dec(), "limitPrice": dec(),
                    "trailingStopMaxDeviation": dec(),
                    "trailingStopDeviationUnit": enum("PERCENT")},
            rules=[
                *one_of_ids(),
                rule([PRESENT("limitPrice")], [ABSENT("trailingStopMaxDeviation"),
                                               ABSENT("trailingStopDeviationUnit")],
                     "6.D KR-W2: limitPrice on a trailing_stop is refused"),
            ],
            why="6.D KR-W2 POST editorder (lmt or post re-checked as risk-increasing, or a "
                "trailing_stop's deviation; stopPrice is not in the schema: an edit of an stp or "
                "take_profit is REFUSED, protection moves by gate.replace_stop; qtyMode absent)",
        ),
        row(
            "KR-W3", "WRITE", "POST", KR, "/derivatives/api/v3/cancelorder", families=KR_FAMILIES,
            weight=10, weight_source="kr-design :553 cost 10", pool="DERIVATIVES", enabled=False,
            params=dict(ids), rules=one_of_ids(),
            why="6.D KR-W3 POST cancelorder (by cliOrdId or orderId of an OWN order, G14)",
        ),
        row(
            "KR-W4", "WRITE", "PUT", KR, "/derivatives/api/v3/leveragepreferences",
            families=KR_FAMILIES, weight=10, weight_source="kr-design :553 PUT cost 10",
            pool="DERIVATIVES", enabled=False,
            params={"symbol": symbol, "maxLeverage": integer(1, 50, req=True)},
            why="6.D KR-W4 PUT leveragepreferences (maxLeverage REQUIRED: absence would set "
                "CROSS; SETTING, flat-only, G15)",
        ),
        row(
            "KR-W5", "WRITE", "PUT", KR, "/derivatives/api/v3/pnlpreferences",
            families=KR_FAMILIES, weight=10, weight_source="kr-design :168 PUT cost 10",
            pool="DERIVATIVES", enabled=False,
            params={"symbol": symbol, "pnlPreference": enum("USD", req=True)},
            why="6.D KR-W5 PUT pnlpreferences (symbol REQUIRED, USD only; SETTING, flat-only)",
        ),
        row(
            "KR-R-ORDERS-STATUS", "READ", "POST", KR, "/derivatives/api/v3/orders/status",
            families=KR_FAMILIES, weight=1, weight_source="kr-design :553 cost 1",
            pool="DERIVATIVES", params=dict(ids), rules=one_of_ids(),
            why="4.6 / 6.D: the exact READ row POST orders/status (cliOrdId or orderId, closed "
                "schema)",
        ),
        read("KR-R-ACCOUNTS", KR, "/derivatives/api/v3/accounts", 2, "kr-design :553",
             families=KR_FAMILIES, pool="DERIVATIVES"),
        read("KR-R-OPEN-POSITIONS", KR, "/derivatives/api/v3/openpositions", 2, "kr-design :553",
             families=KR_FAMILIES, pool="DERIVATIVES"),
        read("KR-R-OPEN-ORDERS", KR, "/derivatives/api/v3/openorders", 2, "kr-design :553",
             families=KR_FAMILIES, pool="DERIVATIVES"),
        read("KR-R-FILLS", KR, "/derivatives/api/v3/fills", 2,
             "kr-design :553 (2 without lastFillTime, 25 with it, never used)",
             families=KR_FAMILIES, pool="DERIVATIVES"),
        read("KR-R-LEVERAGE-PREFERENCES", KR, "/derivatives/api/v3/leveragepreferences", 2,
             "kr-design :553 GET cost 2", families=KR_FAMILIES, pool="DERIVATIVES"),
        read("KR-R-PNL-PREFERENCES", KR, "/derivatives/api/v3/pnlpreferences", 2,
             "kr-design :168 GET cost 2", families=KR_FAMILIES, pool="DERIVATIVES"),
        read("KR-R-EXECUTIONS", KR, "/api/history/v3/executions", 1, "kr-design :553 history 1",
             families=KR_FAMILIES, pool="HISTORY"),
        read("KR-R-TRIGGERS", KR, "/api/history/v3/triggers", 1, "kr-design :553 history 1",
             families=KR_FAMILIES, pool="HISTORY"),
        read("KR-R-ACCOUNT-LOG", KR, "/api/history/v3/account-log", 1,
             "kr-design :553: 1 for count 1-25 (2, 3, 6, 10 above; the guard reads count=25)",
             families=KR_FAMILIES, pool="HISTORY"),
        read("KR-R-API-KEYS-CHECK", KR, "/api/auth/v1/api-keys/v3/check", None,
             "4.6 / QR2-11: the exact GET row; cost not documented: costed at the venue maximum",
             families=KR_FAMILIES, pool="AUTH"),
    ]


def kraken() -> dict[str, object]:
    return {
        "format": 1,
        "venue": "KRAKEN",
        "why": "si-design 6.D KRAKEN ROWS (6.D wins on Kraken); 4.6 Kraken Derivatives",
        "domains": ["kraken.com"],
        "write_encoding": "FORM",
        "max_read_weight": 25,
        "segments": {
            "KRAKEN_PF": {"hosts": ["futures.kraken.com"], "families": KR_FAMILIES,
                          "slot": "MAIN"},
            "KRAKEN_FF": {"hosts": [], "families": ["DATED_LINEAR"], "slot": "MAIN"},
            "KRAKEN_SPOT": {"hosts": [], "families": ["SPOT", "SPOT_TOKENIZED", "MARGIN"],
                            "slot": "SPOT_API"},
            "KRAKEN_OPTIONS": {"hosts": [], "families": ["OPTION"], "slot": "SUB"},
            "KRAKEN_INVERSE_DELISTED": {"hosts": [], "families": ["INVERSE_PERPETUAL"],
                                        "slot": "MAIN"},
        },
        "row_hosts": {},
        "read_prefixes": [
            {"host": "futures.kraken.com", "prefix": "/derivatives/api/v3/", "segments": KR,
             "pool": "DERIVATIVES"},
            {"host": "futures.kraken.com", "prefix": "/api/history/v3/", "segments": KR,
             "pool": "HISTORY"},
        ],
        "rows": kraken_rows(),
        "deny": [
            *tokens(),
            deny_path("/derivatives/api/v3/unwindqueue", "6.D refused list"),
            deny_prefix("/derivatives/api/v3/assignmentprogram", "6.D refused list"),
            deny_prefix("/derivatives/api/v3/rfq-assignment", "6.D refused list"),
            deny_prefix("/derivatives/api/v3/options-mm", "6.D refused list (options-mm-*)"),
            deny_prefix("/derivatives/api/v3/portfolio-margining", "6.D refused list"),
            deny_path("/derivatives/api/v3/self-trade-strategy", "6.D: PUT self-trade-strategy",
                      ["PUT"]),
            deny_path("/derivatives/api/v3/pnlpreferences", "6.D: DELETE pnlpreferences",
                      ["DELETE"]),
            deny_prefix("/derivatives/api/v4/", "6.D: every /derivatives/api/v4 write",
                        methods=WRITE_METHODS),
            deny_prefix("/api/auth/v1/", "6.D / QR2-11: every /api/auth/v1 path except GET "
                        "api-keys/v3/check (v3/create included)",
                        except_=["/api/auth/v1/api-keys/v3/check"]),
            deny_path("/api/auth/v1/api-keys/v3/check", "QR2-11: v3/check is GET only",
                      WRITE_METHODS),
            deny_host("demo-futures.kraken.com", "6.D: refused by name"),
        ],
        "selectors": [
            selector("KRAKEN_SPOT", host="api.kraken.com",
                     why="KR AMENDMENT FV law 4: api.kraken.com is the SPOT_API slot, refused "
                         "while every Kraken spot family is OFF (not built)"),
            selector("KRAKEN_OPTIONS", prefix="/derivatives/api/v3/rfqs",
                     why="KR AMENDMENT FV: rfqs become FV21 rows on the SUB slot (not built)"),
            selector("KRAKEN_FF", when=[MATCHES("symbol", r"^FF_")],
                     why="KR AMENDMENT FV: FF_ admitted only through FV8's rows (not built)"),
            selector("KRAKEN_OPTIONS", when=[MATCHES("symbol", r"^OF_")],
                     why="FV 5.5: OF_ options only on the SUB slot (not built)"),
            selector("KRAKEN_INVERSE_DELISTED", when=[MATCHES("symbol", r"^(?:PI|FI)_")],
                     why="KR AMENDMENT FV: PI_ and FI_ stay refused (delisted)"),
            selector("KRAKEN_PF", host="futures.kraken.com", why="the derivatives host"),
        ],
        "replace": [{
            "id": "RS-KR", "enabled": False, "place": "KR-W1", "verify": "KR-R-ORDERS-STATUS",
            "cancel": "KR-W3", "new_stop_form": "VALID_STOP", "cancel_first": False,
            "why": "6.D RS-KR gate.replace_stop {KRAKEN, cancel_client_id, new_stop}: place KR-W1 "
                   "stp, verify (sendStatus or POST orders/status), only then KR-W3; the "
                   "cancel-first branch is OFF until KR24 D4 (U-KR-30)",
        }],
        "constants": {
            "FIXED_IP": "84.8.101.215",
            "KRAKEN_PLATFORM": "payward_digital_solutions",
            "NONCE_HWM_FLUSH_S": 10,
            "USDT_USD_BASIS_B": "0.02",
            "F_V": "0.0010",
            "A": "0.002",
            "COLLAR_MARGIN": "0.02",
            "KRAKEN_CLOCK_MAX_UNCERTAINTY_MS": 500,
            "KRAKEN_CLOCK_MAX_AGE_S": 180,
            "KRAKEN_AUTH_PATH_FORM": "FULL",
            "KRAKEN_HISTORY_PATH_FORM": "FULL",
            "PERMISSION_FRESH_S": 1800,
            "MARGIN_VIEW_MAX_AGE_S": 30,
            "INSTRUMENTS_MAX_AGE_S": 3600,
            "POST_BODY_FORM": "FORM",
        },
    }


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    for name, document in (("binance", binance()), ("bybit", bybit()), ("okx", okx()),
                           ("kraken", kraken())):
        text = json.dumps(document, indent=1, ensure_ascii=True) + "\n"
        (OUT / f"{name}.json").write_bytes(text.encode("utf-8"))
        rows = document["rows"]
        assert isinstance(rows, list)
        print(name, len(text), "bytes", len(rows), "rows")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
