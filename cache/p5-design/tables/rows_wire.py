"""FakeBinance wire_facts rows (P5 PLAN E6, line 'wire_facts.py' and 'test_fake_fidelity.py').

Each row: (BX id, request, state, expected answer), as P5 PLAN section 16 P2 asks, plus the plan
line and the official DOC source that support it. Loaded by build_tables.py; h is its helper set.
"""

from __future__ import annotations

VER, LIVE, UNV = "VERIFIED", "VERIFIED_LIVE", "UNVERIFIED"
UM_SYM, CM_SYM = "BTCUSDT", "BTCUSD_PERP"
# P5 PLAN C-04: writes carry exec.recv_window_write_ms = 3000; signed reads keep exec.recv_window_ms = 5000
RECV_WINDOW = {"GET": "5000", "POST": "3000", "PUT": "3000", "DELETE": "3000"}

# ---------------------------------------------------------------------------------------------
# plan section 5.6 as written (cross-reference only: tells E1 which class the plan gives a code)
# ---------------------------------------------------------------------------------------------
_P56_STATE = {-2011, -2013, -4116, -4117, -4046, -4059, -5026, -5027, -5043}
_P56_RETRY = {-1008, -1001}
_P56_RATE = {-1003, -1015}
_P56_AUTH = {-1021, -1022, -2014, -2015, -1002}
_P56_INDET = {-1006, -1007, -5028, -1016}
_P56_REJ = (
    {-2010, -2018, -2019, -2020, -2021, -2022, -4118, -4120, -4164, -4400, -4401}
    | {-4105, -4106, -4107, -4189, -5021, -5022}
    | {-4087, -4088, -4109, -4131, -4135, -4137, -4138, -4140, -4141, -4142, -4161, -4183, -4184}
    | {-4192, -4210, -4211, -4402, -4403, -5040, -5047, -2023}
)
_P56_RANGES = ((-1130, -1100), (-2028, -2024), (-4061, -4003))


def plan_5_6_class(http: int | None, code: int | None, msg: str | None = None) -> str | None:
    """P5 PLAN 5.6 (code outranks HTTP; exact codes before the REJECTED ranges; unknown code -> INDETERMINATE)."""
    if code is not None and code != 200:
        if code in _P56_STATE:
            return "STATE_CONFLICT"
        if code in _P56_RETRY:
            return "RETRYABLE_FAILURE"
        if code in _P56_RATE:
            return "RATE_LIMITED"
        if code in _P56_AUTH:
            return "AUTH_OR_CLOCK"
        if code in _P56_INDET:
            return "INDETERMINATE"
        if code in _P56_REJ or any(lo <= code <= hi for lo, hi in _P56_RANGES):
            return "REJECTED"
        return "INDETERMINATE (unknown code)"
    if http is None:
        return None
    if http == 200:
        return "ACCEPTED"
    if http in (429, 418):
        return "RATE_LIMITED"
    if http == 503 and msg and msg.strip().lower().startswith("service unavailable"):
        return "RETRYABLE_FAILURE"
    if http == 408 or http >= 500:
        return "INDETERMINATE"
    return None


def build(h) -> dict:
    P, C, S, BX, ERR = h.P, h.C, h.S, h.BX, h.ERR
    rows: list[dict] = []

    def req(method: str, path: str, **params: str) -> dict:
        signed = not path.endswith("listenKey") and not path.endswith("/time")
        out = {"method": method, "path": path, "params": dict(params)}
        if signed:
            out["params"].update({"timestamp": "$NOW_MS", "recvWindow": RECV_WINDOW[method], "signature": "$SIG"})
        return out

    def half(why: str, **extra) -> dict:
        """The /dapi half of a FAPI row that the fake also serves on /dapi without a COIN-M source."""
        return {"status": UNV, "why": why, **extra}

    def row(rid: str, group: str, venue: str, title: str, *, bx=(), request=None, state=None, expect=None,
            plan=(), doc=(), err=None, status=VER, why=None, verify_by=None, switch=None, faults=None,
            kills=(), cases=None, note=None, basis="EXCHANGE", dapi_half=None) -> None:
        expect = dict(expect or {})
        doc = list(doc)
        if err is not None:
            for key, code in err:
                e = ERR(key, code)
                if e is None:
                    page = "COIN-M" if key == "cm-err" else "USD-M"
                    note = (note + " " if note else "") + f"Code {code} is absent from the {page} error page capture."
                    if status != UNV:
                        raise h.CiteError(f"{rid}: code {code} absent from {key} but status {status}")
                    continue
                doc.append({k: e[k] for k in ("src", "file", "line", "anchor")})
                expect.setdefault("code_doc", {})[str(code)] = {"name": e["name"], "msgs": e["msgs"]}
        code = expect.get("code")
        http = expect.get("http")
        p56 = plan_5_6_class(http, code if isinstance(code, int) else None, expect.get("msg"))
        r = {
            "id": rid,
            "group": group,
            "venue": venue,
            "basis": basis,
            "dapi_half": dapi_half,
            "title": title,
            "bx": [BX(b) for b in bx],
            "request": request,
            "state": state,
            "expect": expect,
            "cases": cases,
            "switch": switch,
            "faults": faults,
            "fact_status": status,
            "unverified": why,
            "verify_by": verify_by,
            "kills": list(kills),
            "plan": list(plan),
            "doc": doc,
            "plan_5_6_class": p56,
            "note": note,
        }
        rows.append(r)

    # =========================================================================================
    # ORD: placement on /fapi/v1/order and /dapi/v1/order
    # =========================================================================================
    row("WF-ORD-01", "ORD", "FAPI", "A resting LIMIT order is accepted with an ACK body that has no avgPrice or cumQuote",
        bx=("BX-ORD-01", "BX-ORD-02", "BX-ORD-05", "BX-RL-04"),
        request=req("POST", "/fapi/v1/order", symbol=UM_SYM, side="BUY", type="LIMIT", timeInForce="GTD",
                    goodTillDate="$NOW_MS+900000", quantity="$QTY", price="$PRICE_REST",
                    newClientOrderId="$CID_A", selfTradePreventionMode="EXPIRE_TAKER", newOrderRespType="ACK"),
        state={"position_amt": "0", "open_orders": [], "mark": "$MARK"},
        expect={"http": 200, "code": None,
                "body": {"clientOrderId": "$CID_A", "status": "NEW", "executedQty": "0", "cumQty": "0",
                         "type": "LIMIT", "origType": "LIMIT", "timeInForce": "GTD",
                         "selfTradePreventionMode": "EXPIRE_TAKER", "reduceOnly": False, "closePosition": False,
                         "priceMatch": "NONE"},
                "body_keys": ["orderId", "clientOrderId", "symbol", "side", "positionSide", "type", "origType",
                              "status", "timeInForce", "price", "origQty", "executedQty", "cumQty", "reduceOnly",
                              "closePosition", "stopPrice", "workingType", "priceProtect", "priceMatch",
                              "selfTradePreventionMode", "goodTillDate", "updateTime"],
                "body_absent": ["avgPrice", "cumQuote"],
                "events": [{"e": "ORDER_TRADE_UPDATE", "o": {"c": "$CID_A", "x": "NEW", "X": "NEW"}}],
                "headers": {"X-MBX-ORDER-COUNT-10S": "+1", "X-MBX-ORDER-COUNT-1M": "+1", "X-MBX-USED-WEIGHT-1M": "+0"},
                "log": {"executed": True, "phase": "DONE"}},
        plan=(P("POST /fapi/v1/order (LIMIT, MARKET; ORDER count 1, IP 0)"),
              P("STP; fills by script; ACK and RESULT; no avgPrice in place, cancel and modify bodies"),
              P("a GTC resting entry on USD-M is sent as GTD")),
        doc=(S("S11", "BX-ORD-01"), S("S9", "BX-ORD-05"), C("notes", "Response no longer avgPrice/cumQuote")))

    row("WF-ORD-02", "ORD", "FAPI", "MARKET with newOrderRespType RESULT returns the final FILLED state; fill price is not in the body",
        bx=("BX-ORD-04", "BX-ORD-05", "BX-LIF-03"),
        request=req("POST", "/fapi/v1/order", symbol=UM_SYM, side="SELL", type="MARKET", quantity="$QTY",
                    reduceOnly="true", newClientOrderId="$CID_CLOSE", selfTradePreventionMode="EXPIRE_MAKER",
                    newOrderRespType="RESULT"),
        state={"position_amt": "$QTY", "book": "depth >= $QTY inside mark x (1 - marketTakeBound)",
               "fill_schedule": "immediate"},
        expect={"http": 200, "body": {"status": "FILLED", "executedQty": "$QTY"}, "body_absent": ["avgPrice", "cumQuote"],
                "events": [{"e": "ORDER_TRADE_UPDATE", "o": {"x": "TRADE", "X": "FILLED", "z": "$QTY",
                                                             "keys": ["l", "L", "z", "ap", "n", "N", "t", "T", "rp"]}},
                           {"e": "ACCOUNT_UPDATE", "a": {"m": "ORDER"}}],
                "log": {"executed": True}},
        plan=(P("newOrderRespType RESULT for MARKET/IOC/FOK (exec.resp_type.market_ioc_fok)."),
              P("Fill data from order queries or userTrades, never from the place response (DOC CM-UM C.1).")),
        doc=(S("S11", "BX-ORD-04"), S("S9", "BX-ORD-05"), C("um-def", "- RESULT")))

    row("WF-ORD-03", "ORD", "FAPI", "With the default ACK the body only confirms acceptance (status NEW), never the fill",
        bx=("BX-ORD-04",),
        request=req("POST", "/fapi/v1/order", symbol=UM_SYM, side="BUY", type="LIMIT", timeInForce="IOC",
                    quantity="$QTY", price="$PRICE_CROSS", newClientOrderId="$CID_A",
                    selfTradePreventionMode="EXPIRE_TAKER"),
        state={"position_amt": "0", "fill_schedule": "fills after the reply"},
        expect={"http": 200, "body": {"status": "NEW", "executedQty": "0"},
                "events": [{"e": "ORDER_TRADE_UPDATE", "o": {"x": "TRADE"}}], "log": {"executed": True}},
        plan=(P("STP; fills by script; ACK and RESULT"), P("O4 | SENT | R 200 status NEW")),
        doc=(S("S11", "BX-ORD-04"), C("um-def", "- ACK")))

    row("WF-ORD-04", "ORD", "FAPI", "Every conditional type on /fapi/v1/order is refused with -4120 and never executed",
        bx=("BX-ORD-01", "BX-ALG-01"),
        request=req("POST", "/fapi/v1/order", symbol=UM_SYM, side="SELL", type="$CONDITIONAL_TYPE", quantity="$QTY",
                    stopPrice="$TRIGGER", newClientOrderId="$CID_STOP_A"),
        cases=[{"type": t} for t in ("STOP", "STOP_MARKET", "TAKE_PROFIT", "TAKE_PROFIT_MARKET", "TRAILING_STOP_MARKET")],
        state={"position_amt": "$QTY"},
        expect={"http": 400, "code": -4120, "log": {"executed": False}},
        err=(("um-err", -4120),),
        kills=("F-06",),
        plan=(P("-4120 for conditional types on /order"), P("F-06: a conditional type is accepted on /order;")),
        doc=(C("chg", "`-4120` STOP_ORDER_SWITCH_ALGO will be encountered."),))

    row("WF-ORD-05", "ORD", "DAPI", "Conditional types on /dapi/v1/order follow COINM_CONDITIONAL_ROUTE (ALGO: -4120; ORDER: accepted)",
        request=req("POST", "/dapi/v1/order", symbol=CM_SYM, side="SELL", type="STOP_MARKET", quantity="$CONTRACTS",
                    stopPrice="$TRIGGER", newClientOrderId="$CID_STOP_A"),
        switch=[{"name": "COINM_CONDITIONAL_ROUTE", "value": "ALGO"}, {"name": "COINM_CONDITIONAL_ROUTE", "value": "ORDER"}],
        state={"position_amt": "$CONTRACTS"},
        expect={"by_switch": {"ALGO": {"http": 400, "code": -4120, "log": {"executed": False}},
                              "ORDER": {"http": 200, "body": {"status": "NEW", "type": "STOP_MARKET"}}}},
        err=(("cm-err", -4120),),
        status=UNV, why="the effective date of the COIN-M rejection is 'announced separately' (CM-UM notice C.6; U-BN-10)",
        verify_by="P5-P1 (COIN-M algoOrder parameters and the -4120 date); H-FV6",
        kills=("F-06",),
        plan=(P("on /dapi/v1/order behind the COINM_CONDITIONAL_ROUTE switch, default ALGO"),
              P("- H-FV6 (P5 owner): Binance COIN-M stop types move to POST /dapi/v1/algoOrder")),
        doc=(S("S9"), C("notes", "C.6 -4120 on CM stop types")))

    row("WF-ORD-06", "ORD", "BOTH", "A LIMIT order without timeInForce is refused as a malformed request",
        bx=("BX-ORD-01",),
        request=req("POST", "/fapi/v1/order", symbol=UM_SYM, side="BUY", type="LIMIT", quantity="$QTY",
                    price="$PRICE_REST", newClientOrderId="$CID_A"),
        state={},
        expect={"http": 400, "code": -1102, "log": {"executed": False}},
        err=(("um-err", -1102), ("cm-err", -1102)),
        status=UNV, why="the per-endpoint code for a missing mandatory parameter is not stated; -1102 is the generic page code",
        plan=(P("request shapes per venue and family;"),),
        doc=(S("S11", "BX-ORD-01"),))

    row("WF-ORD-07", "ORD", "FAPI", "What a REST order answer with status REJECTED looks like follows REST_REJECTED_STATUS (NEVER: a refusal is an error answer; BODY_REJECTED: HTTP 200 with status REJECTED)",
        bx=("BX-LIF-01",),
        request=req("POST", "/fapi/v1/order", symbol=UM_SYM, side="BUY", type="LIMIT", timeInForce="IOC", quantity="$QTY",
                    price="$PRICE_CROSS", newClientOrderId="$CID_A", selfTradePreventionMode="EXPIRE_TAKER",
                    newOrderRespType="RESULT"),
        switch=[{"name": "REST_REJECTED_STATUS", "value": "NEVER"}, {"name": "REST_REJECTED_STATUS", "value": "BODY_REJECTED"}],
        state={"scripted": "the fake is told to reject this order (what makes Binance answer a REST REJECTED is not documented)"},
        expect={"by_switch": {"NEVER": {"http": 400, "code": -2010, "log": {"executed": False}},
                              "BODY_REJECTED": {"http": 200, "body": {"clientOrderId": "$CID_A", "status": "REJECTED", "executedQty": "0"},
                                                "events": [], "log": {"executed": False},
                                                "later_reads": {"GET /fapi/v1/order": {"status": "REJECTED"}}}}},
        err=(("um-err", -2010),),
        status=UNV, why="BX-LIF-01: REJECTED is in the REST status enum, but what a REST REJECTED order looks like (versus an error answer) is undocumented; the stream X list has no REJECTED",
        verify_by="none runnable (RC-A01 'REST REJECTED (BX-LIF-01)'; no demo account, RD-Q-29)",
        plan=(P("| O15 | any non-terminal | S/Q | unknown enum value"), P("Terminal states: FILLED, CANCELED, EXPIRED, REJECTED, ABSENT."),
              P("Switches for every RV or UNVERIFIED behaviour")),
        doc=(C("um-def", "**Order status (status):**"), C("um-def", "- REJECTED", 42)),
        note="Plan 5.1 has no row for an HTTP 200 answer whose status is REJECTED (O4 covers 200 NEW; O8 an error outcome). Owner E1/E3: classify it as a definitive no-fill REJECTED, or as UNKNOWN by O15 and read by id.")

    # =========================================================================================
    # ID: client order ids
    # =========================================================================================
    row("WF-ID-01", "ID", "FAPI", "A newClientOrderId equal to that of an OPEN order is refused with -4116",
        bx=("BX-ORD-03",),
        request=req("POST", "/fapi/v1/order", symbol=UM_SYM, side="BUY", type="LIMIT", timeInForce="GTD",
                    goodTillDate="$NOW_MS+900000", quantity="$QTY", price="$PRICE_REST", newClientOrderId="$CID_A",
                    selfTradePreventionMode="EXPIRE_TAKER"),
        state={"open_orders": [{"clientOrderId": "$CID_A", "status": "NEW"}]},
        expect={"http": 400, "code": -4116, "log": {"executed": False}},
        err=(("um-err", -4116),),
        kills=("F-01",),
        plan=(P("-4116 among OPEN orders"), P("F-01: a reused open cid is accepted;"),
              P("DOC: newClientOrderId is \"unique among OPEN orders\"")),
        doc=(S("S17", "BX-ORD-03"),))

    row("WF-ID-02", "ID", "DAPI", "A duplicate OPEN cid on /dapi/v1/order is refused (the fake uses -4116)",
        request=req("POST", "/dapi/v1/order", symbol=CM_SYM, side="BUY", type="LIMIT", timeInForce="GTC",
                    quantity="$CONTRACTS", price="$PRICE_REST", newClientOrderId="$CID_A"),
        state={"open_orders": [{"clientOrderId": "$CID_A", "status": "NEW"}]},
        expect={"http": 400, "code": -4116, "log": {"executed": False}},
        err=(("cm-err", -4116),),
        status=UNV, why="the COIN-M error page has no -4116; the duplicate-id answer of dapi is not documented",
        verify_by="lead re-read of the COIN-M New Order page (P5-P1 list)",
        kills=("F-01",),
        plan=(P("-4116 among OPEN orders"), P("POST, DELETE and PUT /dapi/v1/order")),
        doc=(C("cm-err", "### -4015 INVALID_CL_ORD_ID_LEN"),),
        note="COIN-M GTC entries are refused by the client (C-12); GTC is used here only to have an OPEN order in the fake.")

    row("WF-ID-03", "ID", "FAPI", "A cid whose order is terminal (FILLED, CANCELED, EXPIRED) follows CLIENT_ID_REUSE_AFTER_TERMINAL (ACCEPTED: a new order; REFUSED: -4116)",
        bx=("BX-ORD-03",),
        request=req("POST", "/fapi/v1/order", symbol=UM_SYM, side="BUY", type="LIMIT", timeInForce="IOC",
                    quantity="$QTY", price="$PRICE_CROSS", newClientOrderId="$CID_A"),
        switch=[{"name": "CLIENT_ID_REUSE_AFTER_TERMINAL", "value": "ACCEPTED"},
                {"name": "CLIENT_ID_REUSE_AFTER_TERMINAL", "value": "REFUSED"}],
        state={"orders": [{"clientOrderId": "$CID_A", "status": "FILLED"}]},
        expect={"by_switch": {"ACCEPTED": {"http": 200, "body": {"clientOrderId": "$CID_A"}, "log": {"executed": True},
                                           "later_reads": {"GET /fapi/v1/order?origClientOrderId=$CID_A": "the newer order (fake choice; BX-PROBE-02 asks)"}},
                              "REFUSED": {"http": 400, "code": -4116, "log": {"executed": False}}}},
        err=(("um-err", -4116),),
        status=UNV, why="BX-ORD-03 RV: how long a closed order's id stays reserved, and what a query by a reused id returns, is not documented",
        verify_by="BX-PROBE-02 (not runnable: no demo account, RD-Q-29); the client never resends (N2)",
        plan=(P("Hence rule N2: an id is sent at most once, and a retry is always attempt+1."), P("Switches for every RV or UNVERIFIED behaviour")),
        doc=(S("S17", "BX-ORD-03"),),
        dapi_half=half("no COIN-M source states the id-reuse rule; the fake applies the same switch on /dapi/v1/order"),
        note="This row is why N2 exists. Under ACCEPTED a resend bug shows as a second order and is caught by RC-U01 on the request log; under REFUSED the client meets the -4116 STATE_CONFLICT path (O9).")

    row("WF-ID-04", "ID", "BOTH", "A client id longer than 36 characters is refused with -4015",
        bx=("BX-ORD-03",),
        request=req("POST", "/fapi/v1/order", symbol=UM_SYM, side="BUY", type="LIMIT", timeInForce="IOC",
                    quantity="$QTY", price="$PRICE_REST", newClientOrderId="$CID_LONG37"),
        state={},
        expect={"http": 400, "code": -4015, "log": {"executed": False}},
        err=(("um-err", -4015), ("cm-err", -4015)),
        plan=(P("client_id never exceeds 36 characters and always matches the DOC regex."),),
        doc=(S("S4", "BX-ORD-03"),))

    row("WF-ID-05", "ID", "BOTH", "An empty newClientOrderId is refused with -1118",
        bx=("BX-ORD-03",),
        request=req("POST", "/fapi/v1/order", symbol=UM_SYM, side="BUY", type="LIMIT", timeInForce="IOC",
                    quantity="$QTY", price="$PRICE_REST", newClientOrderId=""),
        state={},
        expect={"http": 400, "code": -1118, "log": {"executed": False}},
        err=(("um-err", -1118), ("cm-err", -1118)),
        plan=(P("That is 33 characters, inside the DOC regex"),),
        doc=(S("S2", "BX-ORD-03"),))

    row("WF-ID-06", "ID", "FAPI", "An order sent without newClientOrderId gets an exchange-generated id (FOREIGN by our regex)",
        bx=("BX-ORD-03", "BX-STR-08"),
        request=req("POST", "/fapi/v1/order", symbol=UM_SYM, side="BUY", type="LIMIT", timeInForce="GTC",
                    quantity="$QTY", price="$PRICE_REST"),
        state={},
        expect={"http": 200, "body": {"clientOrderId": "$GENERATED_ID"}, "log": {"executed": True}},
        plan=(P("- Anything else is FOREIGN."),),
        doc=(S("S11", "BX-ORD-03"),),
        dapi_half=half("the COIN-M New Order page was not captured; the fake generates an id on /dapi/v1/order the same way"),
        note="The fake uses this to create FOREIGN orders (fault FOREIGN_ORDER); the product never omits the id.")

    row("WF-ID-07", "ID", "FAPI", "The AMENDMENT 4 own-id form (32 characters, no dash) satisfies the DOC id regex",
        bx=("BX-ORD-03",),
        request=req("POST", "/fapi/v1/order", symbol=UM_SYM, side="BUY", type="LIMIT", timeInForce="IOC",
                    quantity="$QTY", price="$PRICE_REST", newClientOrderId="$CID_A"),
        state={},
        expect={"http": 200, "body": {"clientOrderId": "$CID_A"}, "regex": "^[\\.A-Z\\:/a-z0-9_-]{1,36}$"},
        plan=(P("cid = role3 + book + attempt2 + 26 Crockford base32, 32 characters with no dash"),
              P("That is 33 characters, inside the DOC regex")),
        doc=(S("S4", "BX-ORD-03"),),
        dapi_half=half("the COIN-M New Order page was not captured: CM-ERR -4015 bounds the length at 36 but states no character set",
                       doc=[C("cm-err", "- Client order id length should not be more than 36 chars")]),
        note="Section C-01 (33 characters with a dash) is superseded by AMENDMENT 4 (32, no dash); both fit the regex.")

    # =========================================================================================
    # FLT: exchangeInfo filters (values from the captured exchangeInfo rows)
    # =========================================================================================
    def filt(rid: str, venue: str, title: str, code: int, state: dict, *, keys=(), bxs=("BX-FLT-02", "BX-FLT-03"),
             extra_doc=(), status=VER, why=None, cases=None, note=None, plan_anchor="filters from the captured exchangeInfo rows"):
        err = tuple((k, code) for k in keys)
        path = "/fapi/v1/order" if venue != "DAPI" else "/dapi/v1/order"
        sym = UM_SYM if venue != "DAPI" else CM_SYM
        row(rid, "FLT", venue, title, bx=bxs,
            request=req("POST", path, symbol=sym, side="BUY", type="LIMIT", timeInForce="IOC", quantity="$QTY",
                        price="$PRICE_REST", newClientOrderId="$CID_A"),
            state=state, expect={"http": 400, "code": code, "log": {"executed": False}}, err=err,
            plan=(P(plan_anchor),), doc=tuple(extra_doc) or (C("um-def", "### LOT_SIZE"),), status=status, why=why,
            cases=cases, note=note)

    filt("WF-FLT-01", "BOTH", "Quantity below minQty is refused with -4004", -4004, {"quantity": "minQty - stepSize"},
         keys=("um-err", "cm-err"), extra_doc=(C("um-def", "### LOT_SIZE"),))
    filt("WF-FLT-02", "BOTH", "Quantity above maxQty (LOT_SIZE for LIMIT, MARKET_LOT_SIZE for MARKET) is refused with -4005", -4005,
         {"quantity": "maxQty + stepSize"}, keys=("um-err", "cm-err"),
         extra_doc=(C("um-def", "### LOT_SIZE"), C("um-def", "### MARKET_LOT_SIZE")),
         note="That a MARKET_LOT_SIZE breach answers -4005 is inferred from the code name; the filter itself is DOC.")
    filt("WF-FLT-03", "BOTH", "Quantity not on stepSize is refused with -4023", -4023, {"quantity": "minQty + stepSize/2"},
         keys=("um-err", "cm-err"))
    filt("WF-FLT-04", "BOTH", "Price not on tickSize is refused with -4014", -4014, {"price": "$PRICE_REST + tickSize/2"},
         keys=("um-err", "cm-err"), extra_doc=(C("um-def", "### PRICE_FILTER"),))
    filt("WF-FLT-05", "BOTH", "Price below minPrice is refused with -4013", -4013, {"price": "minPrice - tickSize"},
         keys=("um-err", "cm-err"), extra_doc=(C("um-def", "### PRICE_FILTER"),))
    filt("WF-FLT-06", "BOTH", "A LIMIT price outside PERCENT_PRICE is refused (-4016 above the cap, -4024 below the floor)", -4016,
         {"mark": "$MARK", "price": "BUY above mark x multiplierUp"}, keys=("um-err", "cm-err"),
         extra_doc=(C("um-def", "- BUY: `price` <= `markPrice` \\* `multiplierUp`"),),
         cases=[{"side": "BUY", "price": "mark x multiplierUp + tickSize", "code": -4016},
                {"side": "SELL", "price": "mark x multiplierDown - tickSize", "code": -4024}])
    row("WF-FLT-07", "FLT", "FAPI", "A MARKET order whose best counterparty price breaks PERCENT_PRICE is refused with -4131",
        bx=("BX-FLT-03",),
        request=req("POST", "/fapi/v1/order", symbol=UM_SYM, side="BUY", type="MARKET", quantity="$QTY",
                    newClientOrderId="$CID_A"),
        state={"book": "best ask > mark x multiplierUp"},
        expect={"http": 400, "code": -4131, "log": {"executed": False}}, err=(("um-err", -4131),),
        plan=(P("reject when the best price breaks PERCENT_PRICE (-4131 equivalent)"),),
        doc=(S("S2", "BX-FLT-03"),))
    row("WF-FLT-08", "FLT", "DAPI", "The COIN-M twin of -4131 is -4113 MARKET_ORDER_REJECT",
        request=req("POST", "/dapi/v1/order", symbol=CM_SYM, side="BUY", type="MARKET", quantity="$CONTRACTS",
                    newClientOrderId="$CID_A"),
        state={"book": "best ask > mark x multiplierUp"},
        expect={"http": 400, "code": -4113, "log": {"executed": False}}, err=(("cm-err", -4113),),
        plan=(P("reject when the best price breaks PERCENT_PRICE (-4131 equivalent)"),),
        note="Plan 5.6 lists only the USD-M code -4131; -4113 falls to 'unknown code' (INDETERMINATE) there.")
    row("WF-FLT-09", "FLT", "FAPI", "A non-reduce-only order below MIN_NOTIONAL is refused with -4164 (MARKET uses the mark price)",
        bx=("BX-ORD-07", "BX-FLT-02"),
        request=req("POST", "/fapi/v1/order", symbol=UM_SYM, side="BUY", type="LIMIT", timeInForce="IOC",
                    quantity="minQty", price="$PRICE_REST", newClientOrderId="$CID_A"),
        state={"notional": "price x quantity < MIN_NOTIONAL.notional"},
        expect={"http": 400, "code": -4164, "log": {"executed": False}}, err=(("um-err", -4164),),
        plan=(P("MIN_NOTIONAL (waived for reduce-only; absent on COIN-M)"),),
        doc=(C("um-def", "### MIN_NOTIONAL"),))
    row("WF-FLT-10", "FLT", "FAPI", "A reduce-only order below MIN_NOTIONAL is accepted",
        bx=("BX-ORD-07",),
        request=req("POST", "/fapi/v1/order", symbol=UM_SYM, side="SELL", type="MARKET", quantity="minQty",
                    reduceOnly="true", newClientOrderId="$CID_CLOSE", newOrderRespType="RESULT"),
        state={"position_amt": "minQty", "notional": "< MIN_NOTIONAL.notional"},
        expect={"http": 200, "body": {"status": "FILLED"}, "log": {"executed": True}},
        plan=(P("MIN_NOTIONAL (waived for reduce-only; absent on COIN-M)"),
              P("reduce-only MARKET close (exempt from -1008 and min notional, DOC)")),
        doc=(S("S2", "BX-ORD-07"),))
    row("WF-FLT-11", "FLT", "DAPI", "COIN-M symbols carry no MIN_NOTIONAL filter, so a one-contract order is not refused for notional",
        request=req("POST", "/dapi/v1/order", symbol=CM_SYM, side="BUY", type="LIMIT", timeInForce="IOC", quantity="1",
                    price="$PRICE_CROSS", newClientOrderId="$CID_A"),
        state={"filters": "captured dapi exchangeInfo row (no MIN_NOTIONAL)"},
        expect={"http": 200, "log": {"executed": True}},
        status=LIVE, plan=(P("MIN_NOTIONAL (waived for reduce-only; absent on COIN-M)"),),
        doc=(C("notes", "filters incl MAX_NUM_ALGO_ORDERS 20, no MIN_NOTIONAL"), C("cm-err", "### -4178 MIN_NOTIONAL")),
        note="The COIN-M error page still lists -4178 MIN_NOTIONAL; the LIVE dapi exchangeInfo has no such filter.")
    filt("WF-FLT-12", "BOTH", "A quantity or price with more decimals than allowed is refused with -1111", -1111,
         {"quantity": "$QTY with one decimal more than stepSize"}, keys=("um-err", "cm-err"), bxs=("BX-FLT-03",))
    row("WF-FLT-13", "FLT", "FAPI", "MAX_NUM_ORDERS (200 per symbol) counts algo and normal orders together; the next one gets -2025",
        bx=("BX-ALG-13", "BX-FLT-02"),
        request=req("POST", "/fapi/v1/order", symbol=UM_SYM, side="BUY", type="LIMIT", timeInForce="GTD",
                    goodTillDate="$NOW_MS+900000", quantity="$QTY", price="$PRICE_REST", newClientOrderId="$CID_A"),
        state={"open_orders_plus_open_algos_on_symbol": 200},
        expect={"http": 400, "code": -2025, "log": {"executed": False}}, err=(("um-err", -2025),),
        plan=(P("filters from the captured exchangeInfo rows"),),
        doc=(C("um-def", "Note that both \"algo\" orders and normal orders are counted for this filter."),
             C("notes", "MAX_NUM_ORDERS(200)")))
    row("WF-FLT-14", "FLT", "FAPI", "USD-M conditional orders are limited to 200 across all symbols; the next algo gets -4045",
        bx=("BX-ALG-13",),
        request=req("POST", "/fapi/v1/algoOrder", algoType="CONDITIONAL", symbol=UM_SYM, side="SELL", type="STOP_MARKET",
                    triggerPrice="$TRIGGER", closePosition="true", workingType="MARK_PRICE", priceProtect="false",
                    clientAlgoId="$CID_STOP_A"),
        state={"open_algos_account_wide": 200},
        expect={"http": 400, "code": -4045, "log": {"executed": False}}, err=(("um-err", -4045),),
        status=UNV, why="BX-ALG-13: the change log says 200 across all symbols, the definitions page still shows MAX_NUM_ALGO_ORDERS 100 per symbol",
        plan=(P("conditional-order slots used of 200 account-wide on USD-M (DOC 2025-12-29);"),),
        doc=(C("chg", "The condtional order limits is 200 across all symbols."), C("um-def", "### MAX_NUM_ALGO_ORDERS")))
    row("WF-FLT-15", "FLT", "DAPI", "COIN-M MAX_NUM_ALGO_ORDERS is 20 per symbol; the 21st algo gets -4045",
        request=req("POST", "/dapi/v1/algoOrder", algoType="CONDITIONAL", symbol=CM_SYM, side="SELL", type="STOP_MARKET",
                    triggerPrice="$TRIGGER", closePosition="true", workingType="MARK_PRICE", priceProtect="false",
                    clientAlgoId="$CID_STOP_A"),
        state={"open_algos_on_symbol": 20},
        expect={"http": 400, "code": -4045, "log": {"executed": False}}, err=(("cm-err", -4045),),
        status=UNV, why="LIVE 2026-10-15 value, marked 'possibly stale' by the plan; the dapi algo service parameters are UNVERIFIED (C-11)",
        plan=(P("MAX_NUM_ALGO_ORDERS 20 per symbol on dapi (LIVE; possibly stale);"),),
        doc=(C("notes", "filters incl MAX_NUM_ALGO_ORDERS 20, no MIN_NOTIONAL"),))

    # =========================================================================================
    # TIF: time in force and execution types
    # =========================================================================================
    row("WF-TIF-01", "TIF", "FAPI", "GTD with goodTillDate earlier than now + 600 s is refused with -5040",
        bx=("BX-ORD-02",),
        request=req("POST", "/fapi/v1/order", symbol=UM_SYM, side="BUY", type="LIMIT", timeInForce="GTD",
                    goodTillDate="$NOW_MS+599000", quantity="$QTY", price="$PRICE_REST", newClientOrderId="$CID_A"),
        state={}, expect={"http": 400, "code": -5040, "log": {"executed": False}}, err=(("um-err", -5040),),
        plan=(P("goodTillDate = now + exec.entry.gtd_s, at least 600 s later per DOC"),),
        doc=(S("S11", "BX-ORD-02"),))
    row("WF-TIF-02", "TIF", "FAPI", "A resting GTD order is expired by the exchange at goodTillDate (EXPIRED; er value undocumented)",
        bx=("BX-ORD-02",),
        request=req("POST", "/fapi/v1/order", symbol=UM_SYM, side="BUY", type="LIMIT", timeInForce="GTD",
                    goodTillDate="$NOW_MS+900000", quantity="$QTY", price="$PRICE_REST", newClientOrderId="$CID_A"),
        state={"clock": "advance past goodTillDate with no fill"},
        expect={"http": 200, "events": [{"e": "ORDER_TRADE_UPDATE", "o": {"c": "$CID_A", "x": "EXPIRED", "X": "EXPIRED"}}],
                "later_reads": {"GET /fapi/v1/order": {"status": "EXPIRED"}}},
        status=UNV, why="the expiry reason er of a GTD end is not in the er list (0-9); DOC says auto-cancel may be delayed",
        plan=(P("6 (GTE), 7 (delisted), or GTD end"), P("GTD auto-cancel at goodTillDate.")),
        doc=(S("S11", "BX-ORD-02"), C("um-def", "- GTD - Good Till Date")))
    row("WF-TIF-03", "TIF", "DAPI", "COIN-M has no GTD time in force; a GTD order on /dapi/v1/order is refused",
        request=req("POST", "/dapi/v1/order", symbol=CM_SYM, side="BUY", type="LIMIT", timeInForce="GTD",
                    goodTillDate="$NOW_MS+900000", quantity="$CONTRACTS", price="$PRICE_REST", newClientOrderId="$CID_A"),
        state={}, expect={"http": 400, "code": -1115, "log": {"executed": False}}, err=(("cm-err", -1115),),
        status=UNV, why="the absence of GTD is LIVE (dapi exchangeInfo timeInForce list); the refusal code is the fake's choice",
        plan=(P("LIVE: dapi timeInForce is GTC, IOC, FOK, GTX, with NO GTD."),),
        doc=(C("notes", "TIF GTC IOC FOK GTX (no GTD)"),))
    row("WF-TIF-04", "TIF", "FAPI", "A GTX (post-only) order that would take is refused with -5022 and never fills",
        bx=("BX-ORD-02",),
        request=req("POST", "/fapi/v1/order", symbol=UM_SYM, side="BUY", type="LIMIT", timeInForce="GTX",
                    quantity="$QTY", price="$PRICE_CROSS", newClientOrderId="$CID_A"),
        state={"book": "best ask <= price"}, expect={"http": 400, "code": -5022, "log": {"executed": False}},
        err=(("um-err", -5022),),
        plan=(P("A GTX that would cross is rejected (-5022)."), P("GTX: a would-take reject (-5022) is a terminal no-fill")),
        doc=(C("um-def", "- GTX - Good Till Crossing (Post Only)"),))
    row("WF-TIF-05", "TIF", "DAPI", "A crossing GTX on COIN-M follows CM_FOK_GTX_FORM (error -5022, or EXPIRED with er 11)",
        request=req("POST", "/dapi/v1/order", symbol=CM_SYM, side="BUY", type="LIMIT", timeInForce="GTX",
                    quantity="$CONTRACTS", price="$PRICE_CROSS", newClientOrderId="$CID_A"),
        switch=[{"name": "CM_FOK_GTX_FORM", "value": "EXPIRED_EVENT"}, {"name": "CM_FOK_GTX_FORM", "value": "ERROR_CODE"}],
        state={"book": "best ask <= price"},
        expect={"by_switch": {"ERROR_CODE": {"http": 400, "code": -5022},
                              "EXPIRED_EVENT": {"http": 200, "events": [{"e": "ORDER_TRADE_UPDATE", "o": {"X": "EXPIRED", "er": 11}}]}}},
        status=UNV, why="the COIN-M error page has no -5022; its er list adds 11 'failed Post-only check'",
        plan=(P("GTC and GTX entries on COIN-M are refused"),),
        doc=(C("cm-uds", "- `11`: Order has been canceled, as it's failed Post-only check."),),
        note="The client never sends GTX on COIN-M (C-12); the row keeps the fake honest for the safe-box loopback suites.")
    row("WF-TIF-06", "TIF", "FAPI", "A FOK order that cannot fill completely is refused with -5021 and fills nothing",
        request=req("POST", "/fapi/v1/order", symbol=UM_SYM, side="BUY", type="LIMIT", timeInForce="FOK",
                    quantity="$QTY", price="$PRICE_CROSS", newClientOrderId="$CID_A"),
        state={"book": "depth at or better than price < quantity"},
        expect={"http": 400, "code": -5021, "log": {"executed": False}}, err=(("um-err", -5021),),
        plan=(P("FOK is all or nothing (-5021)."),), doc=(C("um-def", "- FOK - Fill or Kill"),))
    row("WF-TIF-07", "TIF", "DAPI", "A FOK no-fill on COIN-M follows CM_FOK_GTX_FORM (error -5021, or EXPIRED with er 10)",
        request=req("POST", "/dapi/v1/order", symbol=CM_SYM, side="BUY", type="LIMIT", timeInForce="FOK",
                    quantity="$CONTRACTS", price="$PRICE_CROSS", newClientOrderId="$CID_A"),
        switch=[{"name": "CM_FOK_GTX_FORM", "value": "EXPIRED_EVENT"}, {"name": "CM_FOK_GTX_FORM", "value": "ERROR_CODE"}],
        state={"book": "depth at or better than price < quantity"},
        expect={"by_switch": {"ERROR_CODE": {"http": 400, "code": -5021},
                              "EXPIRED_EVENT": {"http": 200, "events": [{"e": "ORDER_TRADE_UPDATE", "o": {"X": "EXPIRED", "er": 10}}]}}},
        status=UNV, why="the COIN-M error page has no -5021; its er list adds 10 'FOK order could not be filled completely'",
        plan=(P("COIN-M entries are MARKET (capped IOC), IOC or FOK only."),),
        doc=(C("cm-uds", "- `10`: FOK order could not be filled completely, the order is canceled"),))
    row("WF-TIF-08", "TIF", "BOTH", "An IOC that fills partly ends EXPIRED with executedQty kept and er = 2 (terminal partial)",
        bx=("BX-LIF-05", "BX-LIF-06", "BX-ORD-04"),
        request=req("POST", "/fapi/v1/order", symbol=UM_SYM, side="BUY", type="LIMIT", timeInForce="IOC",
                    quantity="$QTY", price="$PRICE_CROSS", newClientOrderId="$CID_A", newOrderRespType="RESULT"),
        state={"book": "depth at or better than price = 0.4 x quantity"},
        expect={"http": 200, "body": {"status": "EXPIRED", "executedQty": "0.4 x $QTY"},
                "events": [{"e": "ORDER_TRADE_UPDATE", "o": {"x": "TRADE", "X": "PARTIALLY_FILLED"}},
                           {"e": "ORDER_TRADE_UPDATE", "o": {"x": "EXPIRED", "X": "EXPIRED", "er": 2, "z": "0.4 x $QTY"}}]},
        plan=(P("IOC: the remainder is EXPIRED and the partial fill kept."),
              P("O7 | SENT, ACKED, PARTIALLY_FILLED | R RESULT EXPIRED")),
        doc=(C("um-uds", "- `2`: IOC order could not be filled completely, remaining quantity is canceled"),
             C("cm-uds", "- `2`: IOC order could not be filled completely, remaining quantity is canceled")))
    row("WF-TIF-09", "TIF", "BOTH", "A MARKET order that cannot fill completely cancels the remainder (er = 9); its final REST status follows PARTIAL_MARKET_FINAL_STATUS",
        bx=("BX-LIF-05", "BX-LIF-06"),
        request=req("POST", "/fapi/v1/order", symbol=UM_SYM, side="SELL", type="MARKET", quantity="$QTY",
                    reduceOnly="true", newClientOrderId="$CID_CLOSE", newOrderRespType="RESULT"),
        switch=[{"name": "PARTIAL_MARKET_FINAL_STATUS", "value": "EXPIRED"}, {"name": "PARTIAL_MARKET_FINAL_STATUS", "value": "CANCELED"}],
        state={"position_amt": "$QTY", "book": "depth inside mark x (1 - marketTakeBound) = 0.6 x quantity"},
        expect={"http": 200, "body": {"status": "$SWITCH", "executedQty": "0.6 x $QTY"},
                "events": [{"e": "ORDER_TRADE_UPDATE", "o": {"X": "$SWITCH", "er": 9}}]},
        status=UNV, why="BX-LIF-05: the REST status a partly filled MARKET order ends in is not stated",
        verify_by="BX-PROBE-11 (not runnable without a demo account)",
        plan=(P("the remainder EXPIRES with er = 9."), P("PARTIAL_MARKET_FINAL_STATUS")),
        doc=(C("um-uds", "- `9`: Market order could not be filled completely, remaining quantity is canceled"),
             C("cm-uds", "- `9`: Market order could not be filled completely, remaining quantity is canceled")))

    # =========================================================================================
    # RO: reduce-only
    # =========================================================================================
    row("WF-RO-01", "RO", "BOTH", "A reduce-only order that would increase |position| (flat, or same side) is refused and never fills",
        bx=("BX-ORD-06",),
        request=req("POST", "/fapi/v1/order", symbol=UM_SYM, side="BUY", type="MARKET", quantity="$QTY",
                    reduceOnly="true", newClientOrderId="$CID_CLOSE"),
        cases=[{"position_amt": "0"}, {"position_amt": "+$QTY (long, BUY would add)"}],
        state={"position_amt": "see cases"},
        expect={"http": 400, "code": -2022, "log": {"executed": False}, "invariant": "|position| never grows from a reduceOnly order"},
        err=(("um-err", -2022), ("cm-err", -2022)),
        status=UNV, why="the code for a reduce-only order that would increase the position is not documented; -2022 names 'conflicts with existing open orders'",
        kills=("F-02",),
        plan=(P("reduceOnly never increases |position|;"), P("F-02: a reduceOnly order increases the position;")),
        doc=(S("S11", "BX-ORD-06"),))
    row("WF-RO-02", "RO", "BOTH", "A reduce-only order larger than |position| reduces at most to flat (REDUCE_ONLY_EXCESS)",
        bx=("BX-ORD-06", "BX-LIF-06"),
        request=req("POST", "/fapi/v1/order", symbol=UM_SYM, side="SELL", type="MARKET", quantity="2 x $QTY",
                    reduceOnly="true", newClientOrderId="$CID_CLOSE", newOrderRespType="RESULT"),
        switch=[{"name": "REDUCE_ONLY_EXCESS", "value": "CLIP_EXPIRE"}, {"name": "REDUCE_ONLY_EXCESS", "value": "REJECT"}],
        state={"position_amt": "$QTY"},
        expect={"by_switch": {"CLIP_EXPIRE": {"http": 200, "body": {"executedQty": "$QTY"},
                                              "events": [{"e": "ORDER_TRADE_UPDATE", "o": {"X": "EXPIRED", "er": 4}}]},
                              "REJECT": {"http": 400, "code": -2022}},
                "invariant": "position ends at 0, never short"},
        status=UNV, why="whether Binance clips or refuses an oversize reduce-only order is not documented",
        kills=("F-02",),
        plan=(P("reduceOnly never increases |position|;"),),
        doc=(C("um-uds", "- `4`: Order has been canceled, as it's knocked out by another higher priority RO (market) order or"),
             C("cm-uds", "- `4`: Order has been canceled, as it's knocked out by another higher priority RO (market) order or")))
    row("WF-RO-03", "RO", "FAPI", "On a one-way account an order with positionSide LONG or SHORT is refused with -4061",
        bx=("BX-ORD-12", "BX-ACC-01"),
        request=req("POST", "/fapi/v1/order", symbol=UM_SYM, side="BUY", type="LIMIT", timeInForce="IOC",
                    positionSide="LONG", quantity="$QTY", price="$PRICE_REST", newClientOrderId="$CID_A"),
        state={"dualSidePosition": False}, expect={"http": 400, "code": -4061, "log": {"executed": False}},
        err=(("um-err", -4061),),
        plan=(P("D8 | dualSidePosition or multiAssetsMargin true"),), doc=(S("S12", "BX-ORD-12"),))
    row("WF-RO-04", "RO", "BOTH", "-1008 never hits reduce-only, closePosition or cancel requests: they execute while the throttle refuses entries",
        bx=("BX-RL-05", "BX-ERR-04"),
        request=req("POST", "/fapi/v1/order", symbol=UM_SYM, side="SELL", type="MARKET", quantity="$QTY",
                    reduceOnly="true", newClientOrderId="$CID_CLOSE", newOrderRespType="RESULT"),
        faults=["REFUSE_NOT_EXECUTED"],
        state={"position_amt": "$QTY", "fault": "REFUSE_NOT_EXECUTED(kind=-1008) active for the symbol"},
        expect={"http": 200, "body": {"status": "FILLED"}, "log": {"executed": True},
                "same_fault_on_entry": {"http": 503, "code": -1008, "log": {"executed": False}}},
        plan=(P("-1008 (reduce-only, closePosition and cancels are exempt)"),),
        doc=(C("um-gi", "reduce-only, and cancel orders are exempt and will not receive this error."),
             C("cm-gi", "#### C. “Request throttled by system-level protection.")),
        note="Consequence for RC-FT04: a -1008 on a reduce-only close is not a documented answer; the campaign must not script it.")
    row("WF-RO-05", "RO", "FAPI", "A reduce-only order whose margin check fails is refused with -4118",
        bx=("BX-ORD-06",),
        request=req("POST", "/fapi/v1/order", symbol=UM_SYM, side="SELL", type="LIMIT", timeInForce="GTC", quantity="$QTY",
                    price="$PRICE_REST", reduceOnly="true", newClientOrderId="$CID_TP"),
        state={"scripted": "same-side open order exists and the reduce-only order would open an opposite position lacking margin"},
        expect={"http": 400, "code": -4118, "log": {"executed": False}}, err=(("um-err", -4118),),
        plan=(P("REJECTED_REDUCE_ONLY: -2022, -4118;"),), doc=(S("S2", "BX-ORD-06"),))
    row("WF-RO-06", "RO", "DAPI", "The COIN-M twin of -4118 is -4112 REDUCE_ONLY_MARGIN_CHECK_FAILED",
        request=req("POST", "/dapi/v1/order", symbol=CM_SYM, side="SELL", type="LIMIT", timeInForce="IOC",
                    quantity="$CONTRACTS", price="$PRICE_REST", reduceOnly="true", newClientOrderId="$CID_TP"),
        state={"scripted": "as WF-RO-05"},
        expect={"http": 400, "code": -4112, "log": {"executed": False}}, err=(("cm-err", -4112),),
        plan=(P("REJECTED_REDUCE_ONLY: -2022, -4118;"),),
        note="Plan 5.6 names only -4118; -4112 is 'unknown code' (INDETERMINATE) there.")

    # =========================================================================================
    # STP
    # =========================================================================================
    row("WF-STP-01", "STP", "FAPI", "New Order applies EXPIRE_MAKER when selfTradePreventionMode is omitted",
        bx=("BX-ORD-08",),
        request=req("POST", "/fapi/v1/order", symbol=UM_SYM, side="BUY", type="LIMIT", timeInForce="IOC",
                    quantity="$QTY", price="$PRICE_REST", newClientOrderId="$CID_A"),
        state={}, expect={"http": 200, "body": {"selfTradePreventionMode": "EXPIRE_MAKER"}},
        plan=(P("Documented defaults conflict: EXPIRE_MAKER on New Order, NONE on Algo and Batch."),),
        doc=(S("S11", "BX-ORD-08"), C("um-def", "**STP MODE (selfTradePreventionMode):**")),
        note="The client always sends the mode explicitly (C-21); the default matters only for a request bug.")
    row("WF-STP-02", "STP", "FAPI", "New Algo Order applies NONE when selfTradePreventionMode is omitted",
        bx=("BX-ORD-08", "BX-ALG-03"),
        request=req("POST", "/fapi/v1/algoOrder", algoType="CONDITIONAL", symbol=UM_SYM, side="SELL", type="STOP_MARKET",
                    triggerPrice="$TRIGGER", quantity="$QTY", reduceOnly="true", workingType="MARK_PRICE",
                    priceProtect="false", clientAlgoId="$CID_STOP_A"),
        state={"position_amt": "$QTY"}, expect={"http": 200, "body_algo_or_event": {"V": "NONE"}},
        plan=(P("Documented defaults conflict: EXPIRE_MAKER on New Order, NONE on Algo and Batch."),),
        doc=(S("S14", "BX-ALG-03"),))
    row("WF-STP-03", "STP", "BOTH", "EXPIRE_TAKER on our entry: the crossing own maker order stays, our taker remainder expires (EXPIRED_IN_MATCH)",
        bx=("BX-ORD-08",),
        request=req("POST", "/fapi/v1/order", symbol=UM_SYM, side="SELL", type="LIMIT", timeInForce="IOC",
                    quantity="$QTY", price="$PRICE_CROSS", newClientOrderId="$CID_A", selfTradePreventionMode="EXPIRE_TAKER",
                    newOrderRespType="RESULT"),
        state={"open_orders": [{"clientOrderId": "$CID_FOREIGN", "side": "BUY", "price": "$PRICE_CROSS", "owner": "same account"}]},
        expect={"http": 200, "body": {"status": "EXPIRED_IN_MATCH"}, "maker_after": {"$CID_FOREIGN": "NEW (unchanged)"},
                "events": [{"e": "ORDER_TRADE_UPDATE", "o": {"c": "$CID_A", "X": "EXPIRED_IN_MATCH", "er": 3}}]},
        plan=(P("Entries: EXPIRE_TAKER. Our entry dies rather than the user's own resting order."),),
        doc=(C("stp", "**Result**: The orders already on the book will remain, while the taker order will expire."),
             C("um-uds", "- `3`: IOC order could not be filled completely to prevent users from inadvertently trading against"),
             C("cm-uds", "- `3`: IOC order could not be filled completely to prevent users from inadvertently trading against"),
             C("notes", "- STP: UM setting applies.")))
    row("WF-STP-04", "STP", "BOTH", "EXPIRE_MAKER on our close: the crossing own resting order expires, our close proceeds",
        bx=("BX-ORD-08",),
        request=req("POST", "/fapi/v1/order", symbol=UM_SYM, side="SELL", type="MARKET", quantity="$QTY",
                    reduceOnly="true", newClientOrderId="$CID_CLOSE", selfTradePreventionMode="EXPIRE_MAKER",
                    newOrderRespType="RESULT"),
        state={"position_amt": "$QTY", "open_orders": [{"clientOrderId": "$CID_FOREIGN", "side": "BUY", "owner": "same account, best bid"}]},
        expect={"http": 200, "body": {"status": "FILLED"},
                "events": [{"e": "ORDER_TRADE_UPDATE", "o": {"c": "$CID_FOREIGN", "X": "EXPIRED_IN_MATCH", "er": 1}}]},
        plan=(P("Reduce-only, protective and emergency orders: EXPIRE_MAKER, so the close proceeds"),),
        doc=(C("stp", "**Result**: The orders that were on the book will expire due to STP"),
             C("um-uds", "- `1`: Order has expired to prevent users from inadvertently trading against themselves"),
             C("cm-uds", "- `1`: Order has expired to prevent users from inadvertently trading against themselves"),
             C("notes", "- STP: UM setting applies.")))
    stp_half = half("the STP FAQ is a USD-M page; the CM-UM notice says only that the UM STP setting applies to COIN-M",
                    doc=[C("notes", "- STP: UM setting applies.")])
    row("WF-STP-05", "STP", "FAPI", "STP has no effect for FOK and GTX, and the TAKER's mode decides",
        bx=("BX-ORD-08",),
        request=req("POST", "/fapi/v1/order", symbol=UM_SYM, side="SELL", type="LIMIT", timeInForce="FOK",
                    quantity="$QTY", price="$PRICE_CROSS", newClientOrderId="$CID_A", selfTradePreventionMode="EXPIRE_TAKER"),
        state={"open_orders": [{"clientOrderId": "$CID_FOREIGN", "side": "BUY", "owner": "same account"}]},
        expect={"http": 200, "self_trade": "allowed (STP ignored for FOK)",
                "rule": "STP mode of the maker order is ignored; only the taker's mode applies"},
        plan=(P("C-21 Self-trade prevention mode"),),
        doc=(C("stp", "supports STP when Time in force(timeInForce) set to"),
             C("stp", "The STP event will occur depending on the STP mode of the **taker order**.")),
        dapi_half=stp_half)
    row("WF-STP-06", "STP", "FAPI", "An amend resets the order's STP mode to NONE",
        request=req("PUT", "/fapi/v1/order", symbol=UM_SYM, side="BUY", origClientOrderId="$CID_A", quantity="$QTY",
                    price="$PRICE_REST_2", modifyId="1"),
        state={"open_orders": [{"clientOrderId": "$CID_A", "type": "LIMIT", "selfTradePreventionMode": "EXPIRE_TAKER"}]},
        expect={"http": 200, "body": {"selfTradePreventionMode": "NONE"}},
        plan=(P("Amend resets STP to NONE (DOC STP FAQ), so a protective or reduce-only order is never amended; it is replaced."),),
        doc=(C("stp", "No. Modify order that has reset"),), dapi_half=stp_half)
    row("WF-STP-07", "STP", "FAPI", "Whether STP acts on the engine order of a triggered algo follows STP_ON_TRIGGERED_ALGO",
        request=req("POST", "/fapi/v1/algoOrder", algoType="CONDITIONAL", symbol=UM_SYM, side="SELL", type="STOP_MARKET",
                    triggerPrice="$TRIGGER", quantity="$QTY", reduceOnly="true", workingType="MARK_PRICE",
                    priceProtect="false", selfTradePreventionMode="EXPIRE_MAKER", clientAlgoId="$CID_STOP_A"),
        switch=[{"name": "STP_ON_TRIGGERED_ALGO", "value": "APPLIES"}, {"name": "STP_ON_TRIGGERED_ALGO", "value": "IGNORED"}],
        state={"position_amt": "$QTY", "open_orders": [{"clientOrderId": "$CID_FOREIGN", "side": "BUY", "owner": "same account"}],
               "mark": "crosses the trigger"},
        expect={"by_switch": {"APPLIES": {"foreign_maker": "EXPIRED_IN_MATCH"}, "IGNORED": {"foreign_maker": "may trade"}}},
        status=UNV, why="P5 PLAN C-21 and section 17: whether STP acts on a triggered algo order is UNVERIFIED",
        plan=(P("Whether STP acts on a triggered algo order is UNVERIFIED."),),
        doc=(C("stp", "supports STP when Time in force(timeInForce) set to"),))

    # =========================================================================================
    # CXL: cancel by id
    # =========================================================================================
    row("WF-CXL-01", "CXL", "FAPI", "Cancel by origClientOrderId answers CANCELED, keeps executedQty, has no avgPrice/cumQuote, costs IP weight 1",
        bx=("BX-CXL-01",),
        request=req("DELETE", "/fapi/v1/order", symbol=UM_SYM, origClientOrderId="$CID_A"),
        state={"open_orders": [{"clientOrderId": "$CID_A", "status": "PARTIALLY_FILLED", "executedQty": "0.4 x $QTY"}]},
        expect={"http": 200, "body": {"status": "CANCELED", "executedQty": "0.4 x $QTY"}, "body_absent": ["avgPrice", "cumQuote"],
                "events": [{"e": "ORDER_TRADE_UPDATE", "o": {"x": "CANCELED", "X": "CANCELED", "z": "0.4 x $QTY"}}],
                "headers": {"X-MBX-USED-WEIGHT-1M": "+1"}},
        plan=(P("DELETE /fapi/v1/order (by origClientOrderId);"), P("O11 | pending_op=CANCEL | R 200 CANCELED (executedQty kept)")),
        doc=(S("S17", "BX-CXL-01"), S("S9", "BX-CXL-01")),
        note="The COIN-M twin is WF-CXL-05 (its answer drops cumBase, not cumQuote).")
    row("WF-CXL-02", "CXL", "BOTH", "Cancel of an order that is no longer open (FILLED, CANCELED, EXPIRED) answers -2011",
        bx=("BX-ERR-08", "BX-CXL-01"),
        request=req("DELETE", "/fapi/v1/order", symbol=UM_SYM, origClientOrderId="$CID_A"),
        cases=[{"status": s} for s in ("FILLED", "CANCELED", "EXPIRED")],
        state={"orders": [{"clientOrderId": "$CID_A", "status": "see cases"}]},
        expect={"http": 400, "code": -2011, "log": {"executed": False}}, err=(("um-err", -2011), ("cm-err", -2011)),
        plan=(P("cancel -2011 / -2013;"), P("O13 | pending_op=CANCEL | R -2011 or -2013, or a timeout")),
        doc=(S("S2", "BX-ERR-08"),),
        note="-2011 says only 'not open now'; GET by id decides (O13). Which of -2011/-2013 Binance gives per case is not documented.")
    row("WF-CXL-03", "CXL", "BOTH", "Cancel of an id the exchange never saw answers -2013 in the fake (-2011 is also possible at Binance)",
        bx=("BX-ERR-07", "BX-ERR-08"),
        request=req("DELETE", "/fapi/v1/order", symbol=UM_SYM, origClientOrderId="$CID_B"),
        state={"orders": []}, expect={"http": 400, "code": -2013, "log": {"executed": False}},
        err=(("um-err", -2013), ("cm-err", -2013)),
        status=UNV, why="the docs do not say whether a never-seen id gets -2011 or -2013; the client treats both alike (O13)",
        plan=(P("cancel -2011 / -2013;"),), doc=(S("S2", "BX-ERR-07"),))
    row("WF-CXL-04", "CXL", "BOTH", "A fill that wins the race against our cancel: the cancel answers -2011 and the order reads FILLED",
        bx=("BX-ERR-08",),
        request=req("DELETE", "/fapi/v1/order", symbol=UM_SYM, origClientOrderId="$CID_A"),
        state={"open_orders": [{"clientOrderId": "$CID_A", "status": "NEW"}], "fill_schedule": "fills completely before the cancel is processed"},
        expect={"http": 400, "code": -2011, "later_reads": {"GET /fapi/v1/order": {"status": "FILLED"}}},
        err=(("um-err", -2011), ("cm-err", -2011)),
        plan=(P("O12 | pending_op=CANCEL | S/Q fill | the fill won the race"),), doc=(S("S2", "BX-ERR-08"),))
    row("WF-CXL-05", "CXL", "DAPI", "Cancel by origClientOrderId on /dapi/v1/order answers CANCELED with no avgPrice and no cumBase",
        request=req("DELETE", "/dapi/v1/order", symbol=CM_SYM, origClientOrderId="$CID_A"),
        state={"open_orders": [{"clientOrderId": "$CID_A", "status": "NEW"}]},
        expect={"http": 200, "body": {"clientOrderId": "$CID_A", "status": "CANCELED"}, "body_absent": ["avgPrice", "cumBase"],
                "events": [{"e": "ORDER_TRADE_UPDATE", "o": {"c": "$CID_A", "x": "CANCELED", "X": "CANCELED"}}]},
        plan=(P("POST, DELETE and PUT /dapi/v1/order"), P("O11 | pending_op=CANCEL | R 200 CANCELED (executedQty kept)")),
        doc=(S("S9"), C("notes", "- Order place/modify/cancel responses drop avgPrice, cumQuote/cumBase."),
             C("cm-uds", "**Execution Type**"), C("cm-uds", "**Order Status**")),
        note="The COIN-M Cancel Order page was not captured: its weight, and that a partly filled order keeps executedQty in the answer (the USD-M fact of WF-CXL-01), are not asserted here.")

    # =========================================================================================
    # AMD: amend (PUT order)
    # =========================================================================================
    row("WF-AMD-01", "AMD", "FAPI", "PUT order with price, quantity and modifyId re-queues the order, echoes modifyId and pushes x=AMENDMENT with M",
        bx=("BX-CXL-04", "BX-CXL-05"),
        request=req("PUT", "/fapi/v1/order", symbol=UM_SYM, side="BUY", origClientOrderId="$CID_A", quantity="$QTY",
                    price="$PRICE_REST_2", modifyId="7"),
        state={"open_orders": [{"clientOrderId": "$CID_A", "type": "LIMIT", "status": "NEW"}]},
        expect={"http": 200, "body": {"modifyId": 7, "price": "$PRICE_REST_2"}, "body_absent": ["avgPrice", "cumQuote"],
                "queue": "the order loses its queue position",
                "events": [{"e": "ORDER_TRADE_UPDATE", "o": {"x": "AMENDMENT", "M": "7"}}],
                "headers": {"X-MBX-ORDER-COUNT-10S": "+1", "X-MBX-ORDER-COUNT-1M": "+1", "X-MBX-USED-WEIGHT-1M": "+0"}},
        plan=(P("PUT /fapi/v1/order (amend, LIMIT only, with modifyId);"),),
        doc=(C("chg", "New field `M` (STRING): the `modifyId` from the corresponding modify request; only pushed when a", 312),
             S("S11", "BX-CXL-04")))

    def amend(rid, title, code, state, plan_anchor, *, venue="FAPI", key="um-err", note=None, body=None):
        path = "/fapi/v1/order" if venue == "FAPI" else "/dapi/v1/order"
        sym = UM_SYM if venue == "FAPI" else CM_SYM
        row(rid, "AMD", venue, title, bx=("BX-CXL-04", "BX-CXL-05"),
            request=req("PUT", path, symbol=sym, side="BUY", origClientOrderId="$CID_A", quantity="$QTY",
                        price="$PRICE_REST_2", modifyId="8"),
            state=state, expect=body or {"http": 400, "code": code, "log": {"executed": False}},
            err=((key, code),) if code is not None else None, plan=(P(plan_anchor),), doc=(S("S4", "BX-CXL-05"),), note=note)

    amend("WF-AMD-02", "PUT on an order that is not LIMIT is refused with -5025", -5025,
          {"open_orders": [{"clientOrderId": "$CID_A", "type": "STOP"}]}, "PUT /fapi/v1/order (amend, LIMIT only, with modifyId);",
          note="Plan 5.6 does not list -5025; it is 'unknown code' (INDETERMINATE) there.")
    amend("WF-AMD-03", "PUT with the same price and quantity answers -5027 (no need to modify)", -5027,
          {"open_orders": [{"clientOrderId": "$CID_A", "type": "LIMIT", "price": "$PRICE_REST_2", "origQty": "$QTY"}]},
          "-5027 \"no need\" counts as success.")
    amend("WF-AMD-04", "PUT while another modification is pending answers -5043", -5043,
          {"open_orders": [{"clientOrderId": "$CID_A", "type": "LIMIT", "pending_modification": True}]},
          "-5043 (a pending modification): read again.")
    amend("WF-AMD-05", "The 10000th modification of one order answers -5026", -5026,
          {"open_orders": [{"clientOrderId": "$CID_A", "type": "LIMIT", "modifications": 9999}]},
          "-5026 (limit exceeded): cancel, then a new attempt")
    amend("WF-AMD-06", "PUT with quantity at or below executedQty cancels the partly filled order", None,
          {"open_orders": [{"clientOrderId": "$CID_A", "type": "LIMIT", "status": "PARTIALLY_FILLED", "executedQty": "$QTY"}]},
          "A quantity at or below executedQty cancels the order (DOC).",
          body={"http": 200, "after": {"status": "CANCELED", "executedQty": "$QTY"}})
    amend("WF-AMD-07", "PUT of a GTX order to a price that would take cancels the order", None,
          {"open_orders": [{"clientOrderId": "$CID_A", "type": "LIMIT", "timeInForce": "GTX"}], "price": "crosses the book"},
          "A GTX amend that would cross cancels it (DOC).", body={"http": 200, "after": {"status": "CANCELED"}})
    row("WF-AMD-08", "AMD", "FAPI", "PUT with reduceOnly=true on an order that was not reduce-only answers -5047",
        bx=("BX-ORD-07",),
        request=req("PUT", "/fapi/v1/order", symbol=UM_SYM, side="BUY", origClientOrderId="$CID_A", quantity="$QTY",
                    price="$PRICE_REST_2", reduceOnly="true", modifyId="9"),
        state={"open_orders": [{"clientOrderId": "$CID_A", "type": "LIMIT", "reduceOnly": False}]},
        expect={"http": 400, "code": -5047, "log": {"executed": False}}, err=(("um-err", -5047),),
        plan=(P("-4402, -4403, -5040, -5047 and -2023"),),
        doc=(C("chg", "`-5047` \"The original order is not a reduce-only order\"."),))
    amend("WF-AMD-09", "PUT on a symbol that is not TRADING answers -5024", -5024,
          {"symbol_status": "TRADING_HALT", "open_orders": [{"clientOrderId": "$CID_A", "type": "LIMIT"}]},
          "PUT /fapi/v1/order (amend, LIMIT only, with modifyId);",
          note="Plan 5.6 does not list -5024; it is 'unknown code' (INDETERMINATE) there.")
    row("WF-AMD-10", "AMD", "DAPI", "PUT /dapi/v1/order without both price and quantity answers -1102",
        request=req("PUT", "/dapi/v1/order", symbol=CM_SYM, side="BUY", origClientOrderId="$CID_A", price="$PRICE_REST_2"),
        state={"open_orders": [{"clientOrderId": "$CID_A", "type": "LIMIT"}]},
        expect={"http": 400, "code": -1102, "log": {"executed": False}}, err=(("cm-err", -1102),),
        plan=(P("POST, DELETE and PUT /dapi/v1/order (PUT needs price and quantity, DOC CM-UM C.2);"),),
        doc=(S("S9"), C("notes", "PUT /dapi/v1/order requires price and quantity (-1102).")))
    row("WF-AMD-11", "AMD", "DAPI", "COIN-M amend refusals use their own codes: -4196 LIMIT only, -4197 same order, -4198 modify limit, -4199 symbol not trading",
        request=req("PUT", "/dapi/v1/order", symbol=CM_SYM, side="BUY", origClientOrderId="$CID_A", quantity="$CONTRACTS",
                    price="$PRICE_REST_2"),
        cases=[{"state": "order type STOP", "code": -4196}, {"state": "same price and quantity", "code": -4197},
               {"state": "modification count exhausted", "code": -4198}, {"state": "symbol not TRADING", "code": -4199}],
        state={"see": "cases"}, expect={"http": 400, "code": "per case", "log": {"executed": False}},
        err=(("cm-err", -4196), ("cm-err", -4197), ("cm-err", -4198), ("cm-err", -4199)),
        plan=(P("-5027 \"no need\" counts as success."), P("POST, DELETE and PUT /dapi/v1/order")),
        note="Plan 5.3 and 5.6 name only the USD-M codes (-5025, -5027, -5026, -5024); the COIN-M codes are 'unknown code' (INDETERMINATE) there, so -4197 is not counted as success.")
    row("WF-AMD-12", "AMD", "FAPI", "GET /fapi/v1/orderAmendment lists the amendments with their modifyId",
        bx=("BX-CXL-05",),
        request=req("GET", "/fapi/v1/orderAmendment", symbol=UM_SYM, origClientOrderId="$CID_A"),
        state={"amendments": [{"modifyId": 7}]}, expect={"http": 200, "body_rows": [{"modifyId": 7}], "weight": 1},
        plan=(P("Timeout: read the order and GET orderAmendment for the modifyId."), P("GET /fapi/v1/orderAmendment (1);")),
        doc=(C("chg", "The response now includes `modifyId` for each modification that was submitted with one.", 310),))

    # =========================================================================================
    # ALG: conditional orders (Algo Service)
    # =========================================================================================
    algo_stop = dict(algoType="CONDITIONAL", symbol=UM_SYM, side="SELL", type="STOP_MARKET", triggerPrice="$TRIGGER",
                     workingType="MARK_PRICE", priceProtect="false", selfTradePreventionMode="EXPIRE_MAKER",
                     clientAlgoId="$CID_STOP_A")
    row("WF-ALG-01", "ALG", "FAPI", "A reduce-only quantity STOP_MARKET algo is accepted as algoStatus NEW with ALGO_UPDATE X=NEW",
        bx=("BX-ALG-03", "BX-ALG-07", "BX-ALG-08", "BX-ALG-14"),
        request=req("POST", "/fapi/v1/algoOrder", quantity="$QTY", reduceOnly="true", **algo_stop),
        state={"position_amt": "$QTY", "mark": "> $TRIGGER"},
        expect={"http": 200, "body": {"algoId": "$INT", "clientAlgoId": "$CID_STOP_A", "algoType": "CONDITIONAL",
                                      "orderType": "STOP_MARKET", "algoStatus": "NEW", "workingType": "MARK_PRICE",
                                      "priceProtect": False, "reduceOnly": True},
                "events": [{"e": "ALGO_UPDATE", "o": {"caid": "$CID_STOP_A", "X": "NEW", "wt": "MARK_PRICE"}}],
                "headers": {"X-MBX-USED-WEIGHT-1M": "+0", "X-MBX-ORDER-COUNT-10S": "+1", "X-MBX-ORDER-COUNT-1M": "+1"}},
        status=UNV, why="the parameter list is DOC, but which of triggerPrice, quantity, price each type requires is RV (BX-ALG-03)",
        verify_by="BX-PROBE-08 (not runnable); P5 section 17",
        plan=(P("POST /fapi/v1/algoOrder (algoType CONDITIONAL);"), P("QUANTITY cover (reduceOnly=true, quantity = confirmed fill")),
        doc=(S("S11", "BX-ALG-03"), C("um-uds", "- `NEW`: The conditional order was successfully placed but has not yet been triggered.")))
    row("WF-ALG-02", "ALG", "FAPI", "closePosition=true without quantity or reduceOnly follows CLOSEPOSITION_RULE (PAGES: accepted; ERRORS: -4138)",
        bx=("BX-ALG-06",),
        request=req("POST", "/fapi/v1/algoOrder", closePosition="true", **algo_stop),
        switch=[{"name": "CLOSEPOSITION_RULE", "value": "PAGES"}, {"name": "CLOSEPOSITION_RULE", "value": "ERRORS"}],
        state={"position_amt": "$QTY"},
        expect={"by_switch": {"PAGES": {"http": 200, "body": {"algoStatus": "NEW", "closePosition": True}},
                              "ERRORS": {"http": 400, "code": -4138, "log": {"executed": False}}}},
        err=(("um-err", -4138),),
        status=UNV, why="BX-ALG-06: the algo pages and the error list contradict each other",
        verify_by="BX-PROBE-07 (not runnable); P5 section 17 GO LIVE package",
        plan=(P("closePosition rules behind a switch;"), P("C-22 Stop cover")),
        doc=(S("S14", "BX-ALG-06"),))
    row("WF-ALG-03", "ALG", "FAPI", "closePosition=true together with a quantity is refused with -4137 under both rules",
        bx=("BX-ALG-06",),
        request=req("POST", "/fapi/v1/algoOrder", closePosition="true", quantity="$QTY", **algo_stop),
        state={"position_amt": "$QTY"}, expect={"http": 400, "code": -4137, "log": {"executed": False}},
        err=(("um-err", -4137),),
        plan=(P("On a definitive -4137 or -4138"),),
        doc=(S("S14", "BX-ALG-06"),),
        note="Both DOC texts agree here: the pages say no quantity with closePosition; -4137 says the quantity must be zero.")
    row("WF-ALG-04", "ALG", "FAPI", "closePosition=true with reduceOnly=true follows CLOSEPOSITION_RULE (PAGES: refused; ERRORS: accepted)",
        bx=("BX-ALG-06",),
        request=req("POST", "/fapi/v1/algoOrder", closePosition="true", reduceOnly="true", **algo_stop),
        switch=[{"name": "CLOSEPOSITION_RULE", "value": "PAGES"}, {"name": "CLOSEPOSITION_RULE", "value": "ERRORS"}],
        state={"position_amt": "$QTY"},
        expect={"by_switch": {"PAGES": {"http": 400, "code": -1106, "log": {"executed": False}},
                              "ERRORS": {"http": 200, "body": {"algoStatus": "NEW"}}}},
        err=(("um-err", -1106),),
        status=UNV, why="BX-ALG-06; the PAGES refusal code is the fake's choice (-1106 PARAM_NOT_REQUIRED)",
        plan=(P("closePosition rules behind a switch;"),), doc=(S("S14", "BX-ALG-06"),))
    row("WF-ALG-05", "ALG", "FAPI", "A stop or take-profit that would trigger at once is refused (-2021; -4142 also documented)",
        bx=("BX-ALG-04",),
        request=req("POST", "/fapi/v1/algoOrder", quantity="$QTY", reduceOnly="true",
                    **{**algo_stop, "triggerPrice": "$MARK + tickSize"}),
        cases=[{"type": "STOP_MARKET", "side": "SELL", "trigger": ">= mark", "code": -2021},
               {"type": "TAKE_PROFIT_MARKET", "side": "SELL", "trigger": "<= mark", "code": -2021},
               {"variant": "ALGO_FAULT(kind=IMMEDIATE_TRIGGER_4142)", "code": -4142}],
        state={"position_amt": "$QTY", "mark": "$MARK"},
        expect={"http": 400, "code": -2021, "log": {"executed": False}}, err=(("um-err", -2021), ("um-err", -4142)),
        status=UNV, why="which of -2021 and -4142 Binance returns for which type is not stated",
        faults=["ALGO_FAULT"],
        plan=(P("trigger rules; -2021 and -4142;"), P("A9 | SENT | R -2021 or -4142 (would trigger at once)")),
        doc=(S("S14", "BX-ALG-04"),))
    row("WF-ALG-06", "ALG", "FAPI", "Trigger rule: STOP SELL fires at price <= trigger, BUY at >= trigger; TAKE_PROFIT the opposite; MARK_PRICE uses the mark",
        bx=("BX-ALG-04", "BX-ALG-08"),
        request=req("POST", "/fapi/v1/algoOrder", quantity="$QTY", reduceOnly="true", **algo_stop),
        state={"position_amt": "$QTY", "mark_path": ["> $TRIGGER", "$TRIGGER", "< $TRIGGER"]},
        expect={"events": [{"e": "ALGO_UPDATE", "o": {"X": "TRIGGERING"}},
                           {"e": "ALGO_UPDATE", "o": {"X": "TRIGGERED", "ai": "$ENGINE_ORDER_ID"}}],
                "trigger_at": "first mark <= $TRIGGER (SELL STOP_MARKET); never on contract price when workingType=MARK_PRICE"},
        plan=(P("trigger rules; -2021 and -4142; the algo lifecycle;"),),
        doc=(S("S14", "BX-ALG-04"), C("um-uds", "- `TRIGGERING`: The order has met the triggering condition and has been forwarded to the matching")))
    row("WF-ALG-07", "ALG", "FAPI", "After a trigger the engine order shows on ORDER_TRADE_UPDATE under actualOrderId; its cid follows ALGO_TRIGGER_CLIENT_ID_FORM; FINISHED after the fill",
        bx=("BX-ALG-07", "BX-ALG-10"),
        request=None,
        switch=[{"name": "ALGO_TRIGGER_CLIENT_ID_FORM", "value": "EXCHANGE_GENERATED"},
                {"name": "ALGO_TRIGGER_CLIENT_ID_FORM", "value": "CLIENT_ALGO_ID"},
                {"name": "ALGO_TRIGGER_EVENT_ORDER", "value": "ORDER_FIRST"},
                {"name": "ALGO_TRIGGER_EVENT_ORDER", "value": "ALGO_FIRST"}],
        state={"algo": "$CID_STOP_A triggered (WF-ALG-06)", "book": "fills the engine order"},
        expect={"events": [{"e": "ORDER_TRADE_UPDATE", "o": {"i": "$ENGINE_ORDER_ID", "c": "$SWITCH_FORM", "X": "FILLED"}},
                           {"e": "ALGO_UPDATE", "o": {"X": "FINISHED", "ai": "$ENGINE_ORDER_ID", "aq": "$QTY"}}],
                "by_switch_ALGO_TRIGGER_EVENT_ORDER": {
                    "ORDER_FIRST": "the engine order's first ORDER_TRADE_UPDATE (X NEW or TRADE) arrives before the ALGO_UPDATE X=TRIGGERED that carries ai",
                    "ALGO_FIRST": "the ALGO_UPDATE X=TRIGGERED carrying ai arrives before any ORDER_TRADE_UPDATE of the engine order"},
                "later_reads": {"GET /fapi/v1/algoOrder": {"actualOrderId": "$ENGINE_ORDER_ID", "actualQty": "$QTY"},
                                "GET /fapi/v1/order?orderId=$ENGINE_ORDER_ID": {"status": "FILLED"}}},
        status=UNV, why="BX-ALG-10: the engine order's client id and the event order are not documented",
        verify_by="BX-PROBE-10 (not runnable); P5 section 17",
        plan=(P("ALGO_TRIGGER_CLIENT_ID_FORM"), P("A3 | ACKED | S X=TRIGGERING or TRIGGERED (ai = engine orderId)"),
              P("A4 | TRIGGERED | Q/S on the engine order")),
        doc=(S("S17", "BX-ALG-10"), C("um-uds", "- `FINISHED`: The triggered conditional order has been filled or canceled in the matching engine.")))
    row("WF-ALG-08", "ALG", "FAPI", "A TRAILING_STOP_MARKET pushes ALGO_UPDATE NEW twice: ia=false, then ia=true once activated",
        bx=("BX-ALG-09",),
        request=req("POST", "/fapi/v1/algoOrder", **{**algo_stop, "type": "TRAILING_STOP_MARKET", "triggerPrice": None},
                    activatePrice="$ACTIVATE", callbackRate="1.0", quantity="$QTY", reduceOnly="true"),
        state={"position_amt": "$QTY", "mark_path": ["below activatePrice", "reaches activatePrice"]},
        expect={"http": 200, "events": [{"e": "ALGO_UPDATE", "o": {"X": "NEW", "ia": False}},
                                        {"e": "ALGO_UPDATE", "o": {"X": "NEW", "ia": True}}]},
        plan=(P("Trailing: TRAILING_STOP_MARKET (activatePrice, callbackRate 0.1-10, DOC algo page; sent explicitly)."),),
        doc=(C("chg", "`ia:false`, followed by another with `ia:true` once the order is activated.", 146),),
        note="triggerPrice is not sent for a trailing stop (shown as None in the request).")
    row("WF-ALG-09", "ALG", "FAPI", "Trailing parameters out of range are refused: callbackRate outside [0.1, 10]; invalid activatePrice -4135",
        bx=("BX-ALG-03", "BX-ALG-04"),
        request=req("POST", "/fapi/v1/algoOrder", **{**algo_stop, "type": "TRAILING_STOP_MARKET", "triggerPrice": None},
                    activatePrice="$ACTIVATE", callbackRate="$RATE", quantity="$QTY", reduceOnly="true"),
        cases=[{"callbackRate": "0.09", "code": "UNVERIFIED (fake: -1130)"}, {"callbackRate": "10.1", "code": "UNVERIFIED (fake: -1130)"},
               {"activatePrice": "on the wrong side of the mark", "code": -4135}],
        state={"position_amt": "$QTY"}, expect={"http": 400, "log": {"executed": False}},
        err=(("um-err", -4135), ("um-err", -1130)),
        status=UNV, why="the refusal code for a callbackRate out of range is not documented",
        plan=(P("Trailing: TRAILING_STOP_MARKET (activatePrice, callbackRate 0.1-10, DOC algo page; sent explicitly)."),),
        doc=(S("S11", "BX-ALG-03"),))
    row("WF-ALG-10", "ALG", "FAPI", "ALGO_FAULT REJECT_AT_TRIGGER: the triggered algo ends REJECTED with a reason rm and no engine fill",
        bx=("BX-ALG-02", "BX-ALG-08", "BX-ALG-09"),
        request=None, faults=["ALGO_FAULT"],
        state={"algo": "$CID_STOP_A NEW", "fault": "ALGO_FAULT(kind=REJECT_AT_TRIGGER)", "mark": "crosses the trigger"},
        expect={"events": [{"e": "ALGO_UPDATE", "o": {"X": "TRIGGERING"}}, {"e": "ALGO_UPDATE", "o": {"X": "REJECTED", "rm": "$REASON"}}],
                "position_after": "unchanged (unprotected)"},
        plan=(P("A5 | ACKED, TRIGGERED | S X=REJECTED (rm = reason)"),),
        doc=(C("chg", "No margin check before the conditional order gets triggered."),
             C("um-uds", "- `REJECTED`: The conditional order has been denied by the matching engine, such as in scenarios of")))
    row("WF-ALG-11", "ALG", "FAPI", "ALGO_FAULT STALL_TRIGGERING: X=TRIGGERING with no TRIGGERED for longer than protect.trigger_stall_ms",
        bx=("BX-ALG-08",),
        request=None, faults=["ALGO_FAULT"],
        state={"algo": "$CID_STOP_A NEW", "fault": "ALGO_FAULT(kind=STALL_TRIGGERING, hold_ms=10000)"},
        expect={"events": [{"e": "ALGO_UPDATE", "o": {"X": "TRIGGERING"}}], "no_event_for_ms": 10000,
                "later_reads": {"GET /fapi/v1/algoOrder": {"algoStatus": "TRIGGERING"}}},
        status=UNV, why="an injected failure mode: the stall itself is not documented; TRIGGERING is a DOC status",
        plan=(P("A13 | ACKED, TRIGGERED | Q | stalled TRIGGERING longer than protect.trigger_stall_ms"),),
        doc=(C("um-uds", "- `TRIGGERING`: The order has met the triggering condition and has been forwarded to the matching"),))
    row("WF-ALG-12", "ALG", "FAPI", "ALGO_FAULT SILENT_REMOVE: the algo disappears from openAlgoOrders with no ALGO_UPDATE",
        bx=("BX-ALG-11",),
        request=None, faults=["ALGO_FAULT"],
        state={"algo": "$CID_STOP_A NEW", "fault": "ALGO_FAULT(kind=SILENT_REMOVE)"},
        expect={"events": [], "later_reads": {"GET /fapi/v1/openAlgoOrders": {"absent": "$CID_STOP_A"},
                                              "GET /fapi/v1/algoOrder": {"algoStatus": "CANCELED"}}},
        status=UNV, why="an injected failure mode (RC-FT08): Binance documents no silent removal; protection must not depend on an event (BX-DC-07)",
        plan=(P("A7 | ACKED | S X=EXPIRED | position open"),),
        doc=(S("S17", "BX-ALG-11"),))
    row("WF-ALG-13", "ALG", "FAPI", "A GTE_GTC conditional order is EXPIRED by the system when the symbol's position goes flat (CLOSEPOSITION_STOP_EXPIRES_AT_FLAT)",
        bx=("BX-ALG-08", "BX-ALG-15"),
        request=None,
        switch=[{"name": "CLOSEPOSITION_STOP_EXPIRES_AT_FLAT", "value": "EXPIRES"},
                {"name": "CLOSEPOSITION_STOP_EXPIRES_AT_FLAT", "value": "STAYS"}],
        state={"algo": "$CID_STOP_A NEW closePosition", "position": "closed by another order"},
        expect={"by_switch": {"EXPIRES": {"events": [{"e": "ALGO_UPDATE", "o": {"X": "EXPIRED"}}]},
                              "STAYS": {"events": [], "later_reads": {"GET /fapi/v1/openAlgoOrders": {"present": "$CID_STOP_A"}}}}},
        status=UNV, why="BX-ALG-15: GTE_GTC appears only in prose; whether our closePosition stop behaves as GTE_GTC is not documented",
        plan=(P("A6 | ACKED | S X=EXPIRED | position flat"),),
        doc=(C("um-uds", "- `EXPIRED`: The conditional order has been canceled by the system. An example would be when a user"),))
    row("WF-ALG-14", "ALG", "FAPI", "Cancel algo by clientAlgoId answers {algoId, clientAlgoId, code 200, msg success} and pushes X=CANCELED",
        bx=("BX-ALG-12",),
        request=req("DELETE", "/fapi/v1/algoOrder", clientAlgoId="$CID_STOP_A"),
        state={"algo": "$CID_STOP_A NEW"},
        expect={"http": 200, "body": {"clientAlgoId": "$CID_STOP_A", "code": "200", "msg": "success"},
                "events": [{"e": "ALGO_UPDATE", "o": {"caid": "$CID_STOP_A", "X": "CANCELED"}}],
                "headers": {"X-MBX-USED-WEIGHT-1M": "+1"}},
        plan=(P("DELETE /fapi/v1/algoOrder (by clientAlgoId);"),),
        doc=(S("S11", "BX-ALG-12"),))
    row("WF-ALG-15", "ALG", "FAPI", "Cancel of an algo that is TRIGGERING answers -4117",
        bx=("BX-ALG-12",),
        request=req("DELETE", "/fapi/v1/algoOrder", clientAlgoId="$CID_STOP_A"),
        state={"algo": "$CID_STOP_A TRIGGERING"}, expect={"http": 400, "code": -4117, "log": {"executed": False}},
        err=(("um-err", -4117),),
        plan=(P("-4117 means read again after 500 ms, never resend"),), doc=(S("S2", "BX-ALG-12"),))
    row("WF-ALG-16", "ALG", "FAPI", "Cancel of an algo that is terminal or unknown is refused (the fake answers -2011)",
        bx=("BX-ALG-12",),
        request=req("DELETE", "/fapi/v1/algoOrder", clientAlgoId="$CID_STOP_A"),
        cases=[{"algo": "CANCELED"}, {"algo": "FINISHED"}, {"algo": "never placed"}],
        state={"see": "cases"}, expect={"http": 400, "code": -2011, "log": {"executed": False}},
        err=(("um-err", -2011),),
        status=UNV, why="the algo cancel error for a non-working algo is not documented",
        plan=(P("A8 | ACKED | L/R/S/Q | cancel journaled, then R/S/Q CANCELED"),), doc=(S("S11", "BX-ALG-12"),))
    row("WF-ALG-17", "ALG", "FAPI", "GET /fapi/v1/algoOrder by clientAlgoId returns the algo with actualOrderId empty until triggered",
        bx=("BX-ALG-07", "BX-ALG-08"),
        request=req("GET", "/fapi/v1/algoOrder", clientAlgoId="$CID_STOP_A"),
        state={"algo": "$CID_STOP_A NEW"},
        expect={"http": 200, "body": {"clientAlgoId": "$CID_STOP_A", "algoStatus": "NEW", "actualOrderId": "", "actualPrice": "0"},
                "body_keys": ["algoId", "clientAlgoId", "algoType", "orderType", "symbol", "side", "positionSide", "timeInForce",
                              "quantity", "algoStatus", "actualOrderId", "actualPrice", "actualType", "actualQty", "triggerPrice",
                              "price", "workingType", "priceMatch", "closePosition", "priceProtect", "reduceOnly", "createTime",
                              "updateTime", "triggerTime", "goodTillDate"], "weight": 1},
        status=UNV, why="BX-ALG-08: the REST algoStatus value set is not listed (examples NEW, CANCELED only)",
        verify_by="BX-PROBE-09 (not runnable)",
        plan=(P("GET /fapi/v1/algoOrder by clientAlgoId (1);"),), doc=(S("S11", "BX-ALG-07"),))
    row("WF-ALG-18", "ALG", "FAPI", "An algo that is CANCELED/EXPIRED without fill older than 3 days, or any older than 90 days, is not found",
        bx=("BX-ALG-07",),
        request=req("GET", "/fapi/v1/algoOrder", clientAlgoId="$CID_STOP_A"),
        state={"algo": "$CID_STOP_A CANCELED 4 days ago, no fill"},
        expect={"http": 400, "code": -2013}, err=(("um-err", -2013),),
        status=UNV, why="the retention rule is DOC; the not-found code of the algo query is not documented",
        plan=(P("GET order is not found for CANCELED/EXPIRED orders with no fill older than 3 days"),), doc=(S("S11", "BX-ALG-07"),))
    row("WF-ALG-19", "ALG", "FAPI", "Whether openOrders also lists untriggered algos follows OPENORDERS_INCLUDES_ALGO",
        bx=("BX-ALG-11",),
        request=req("GET", "/fapi/v1/openOrders", symbol=UM_SYM),
        switch=[{"name": "OPENORDERS_INCLUDES_ALGO", "value": "FALSE"}, {"name": "OPENORDERS_INCLUDES_ALGO", "value": "TRUE"}],
        state={"open_orders": [{"clientOrderId": "$CID_TP", "type": "LIMIT"}], "algo": "$CID_STOP_A NEW"},
        expect={"by_switch": {"FALSE": {"body_ids": ["$CID_TP"]}, "TRUE": {"body_ids": ["$CID_TP", "$CID_STOP_A"]}}},
        status=UNV, why="BX-ALG-11: openOrders is described without mention of algo orders",
        verify_by="BX-PROBE-04 (not runnable); P5 section 17",
        plan=(P("OPENORDERS_INCLUDES_ALGO"), P("Whether openOrders includes algo orders")), doc=(S("S17", "BX-ALG-11"),))
    row("WF-ALG-20", "ALG", "FAPI", "openAlgoOrders lists working algos (weight 1 with symbol, 40 without)",
        bx=("BX-ALG-11",),
        request=req("GET", "/fapi/v1/openAlgoOrders", symbol=UM_SYM),
        state={"algo": "$CID_STOP_A NEW", "foreign_algo": "$CID_FOREIGN_ALGO NEW"},
        expect={"http": 200, "body_ids": ["$CID_STOP_A", "$CID_FOREIGN_ALGO"], "weight": {"with_symbol": 1, "without": 40}},
        plan=(P("GET /fapi/v1/openAlgoOrders (1 with symbol, 40 without);"),), doc=(S("S17", "BX-ALG-11"),))
    row("WF-ALG-21", "ALG", "FAPI", "A second protective stop on the same side follows TWO_STOPS_COEXIST",
        request=req("POST", "/fapi/v1/algoOrder", closePosition="true", **{**algo_stop, "clientAlgoId": "$CID_STOP_B"}),
        switch=[{"name": "TWO_STOPS_COEXIST", "value": "TRUE"}, {"name": "TWO_STOPS_COEXIST", "value": "FALSE_CLOSEPOSITION"},
                {"name": "TWO_STOPS_COEXIST", "value": "FALSE_ALL"}],
        state={"position_amt": "$QTY", "algo": "$CID_STOP_A NEW closePosition"},
        expect={"by_switch": {"TRUE": {"http": 200, "body": {"algoStatus": "NEW"}},
                              "FALSE_CLOSEPOSITION": {"http": 400, "code": "$UNIQUENESS_CODE (default -4130)",
                                                      "quantity_form": "a reduceOnly quantity stop is still accepted"},
                              "FALSE_ALL": {"http": 400, "code": "$UNIQUENESS_CODE (default -4130)",
                                            "quantity_form": "also refused"}}},
        status=UNV, why="BX-PROBE-06 / si-design U8: coexistence and the error code are undocumented; -4130 comes from third-party sources and is NOT on the official error page",
        verify_by="U8 (SI6 against DOC and FakeBinance); MV29 D4 must pass with and without the switch",
        plan=(P("If two stops cannot coexist (UNVERIFIED BX-PROBE-06)"),
              P("a protective stop move on Binance that gets the U8 uniqueness error", 2198), P("TWO_STOPS_COEXIST")),
        doc=(S("S11", "BX-DC-08"),))
    row("WF-ALG-22", "ALG", "DAPI", "COIN-M algo orders: POST /dapi/v1/algoOrder accepted with the USD-M parameter set; no ALGO_UPDATE on dstream (COINM_ALGO_UPDATE_STREAM)",
        request=req("POST", "/dapi/v1/algoOrder", algoType="CONDITIONAL", symbol=CM_SYM, side="SELL", type="STOP_MARKET",
                    triggerPrice="$TRIGGER", quantity="$CONTRACTS", reduceOnly="true", workingType="MARK_PRICE",
                    priceProtect="false", clientAlgoId="$CID_STOP_A"),
        switch=[{"name": "COINM_ALGO_UPDATE_STREAM", "value": "NONE"}, {"name": "COINM_ALGO_UPDATE_STREAM", "value": "ALGO_UPDATE"}],
        state={"position_amt": "$CONTRACTS"},
        expect={"http": 200, "body": {"algoStatus": "NEW"},
                "by_switch": {"NONE": {"events": []}, "ALGO_UPDATE": {"events": [{"e": "ALGO_UPDATE", "o": {"X": "NEW"}}]}},
                "status_source": "GET /dapi/v1/openAlgoOrders + positionRisk + allOrders (poll every recon.poll_s.coinm_algo)"},
        status=UNV, why="C-11: the COIN-M algo parameter page did not render; where COIN-M algo updates arrive is a P5-P1 item",
        verify_by="P5-P1 (COIN-M algoOrder parameters; where COIN-M algo updates arrive)",
        plan=(P("COIN-M stops go through /dapi/v1/algoOrder in SIMULATION and PAPER."),
              P("There is no documented single-algo GET and no ALGO_UPDATE on dstream")),
        doc=(S("S9"), C("notes", "CM algo endpoints POST /dapi/v1/algoOrder"), C("cm-uds", "## Event: Order Update")),
        note="The COIN-M User Data Streams capture has no 'Algo Order Update' event section (it lists Margin Call, Balance and Position Update, Order Update, Account Configuration Update, Strategy Update, Grid Update, User Data Stream Expired).")
    row("WF-ALG-23", "ALG", "DAPI", "There is no single-algo GET on dapi: GET /dapi/v1/algoOrder is not routed in the fake (404)",
        request=req("GET", "/dapi/v1/algoOrder", clientAlgoId="$CID_STOP_A"),
        state={}, expect={"http": 404, "log": {"executed": False}},
        status=UNV, why="no single-algo GET is documented for COIN-M (C-11); its absence is not proven",
        verify_by="P5-P1",
        plan=(P("COIN-M: openAlgoOrders(symbol) + positionRisk + allOrders."),),
        doc=(S("S9"), C("notes", "CM algo endpoints POST /dapi/v1/algoOrder")))
    row("WF-ALG-24", "ALG", "FAPI", "Untriggered algo orders cannot be modified: there is no amend route for algos (404 in the fake)",
        bx=("BX-ALG-02",),
        request=req("PUT", "/fapi/v1/algoOrder", clientAlgoId="$CID_STOP_A", triggerPrice="$TRIGGER_2"),
        state={"algo": "$CID_STOP_A NEW"}, expect={"http": 404, "log": {"executed": False}},
        plan=(P("Untriggered algo orders cannot be modified (DOC). A stop moves by place-new, verify, cancel-old."),),
        doc=(C("chg", "Modification of untriggered conditional orders is not supported."),))
    row("WF-ALG-25", "ALG", "FAPI", "There is no margin check before a trigger: an algo is accepted with too little margin and may be REJECTED at trigger",
        bx=("BX-ALG-02",),
        request=req("POST", "/fapi/v1/algoOrder", quantity="$QTY", reduceOnly="true", **algo_stop),
        state={"available_balance": "0"},
        expect={"http": 200, "body": {"algoStatus": "NEW"}, "at_trigger": "REJECTED allowed (WF-ALG-10)"},
        plan=(P("Escalation on -2021/-4142, REJECTED, EXPIRED while open"),),
        doc=(C("chg", "No margin check before the conditional order gets triggered."),))

    # =========================================================================================
    # SET: leverage and margin type (settings writes; position/asset mode never written)
    # =========================================================================================
    row("WF-SET-01", "SET", "FAPI", "POST leverage changes the symbol leverage and pushes ACCOUNT_CONFIG_UPDATE ac{s,l}",
        bx=("BX-ACC-04",),
        request=req("POST", "/fapi/v1/leverage", symbol=UM_SYM, leverage="5"),
        state={"position_amt": "0", "open_orders": []},
        expect={"http": 200, "body": {"symbol": UM_SYM, "leverage": 5, "maxNotionalValue": "$FROM_BRACKET"},
                "events": [{"e": "ACCOUNT_CONFIG_UPDATE", "ac": {"s": UM_SYM, "l": 5}}], "weight": 1},
        status=UNV, why="BX-ACC-04: the leverage response fields were not read",
        plan=(P("POST /fapi/v1/leverage;"),), doc=(S("S17", "BX-ACC-04"), C("um-uds", "## Event: Account Configuration Update (previous Leverage Update)")),
        dapi_half=half("the COIN-M leverage answer was not captured (its fields need not match maxNotionalValue); only the ACCOUNT_CONFIG_UPDATE ac{s,l} event is COIN-M DOC",
                       path="/dapi/v1/leverage", doc=[C("cm-uds", "## Event: Account Configuration Update (Leverage Update)")]))
    row("WF-SET-02", "SET", "FAPI", "Leverage outside [1, initialLeverage of bracket 1] is refused with -4028",
        dapi_half=half("CM-ERR lists -4028 'Leverage %s is not valid', but the bracket-1 maximum is a USD-M change-log fact (POST /fapi/v1/leverage); the COIN-M maximum was not read",
                       path="/dapi/v1/leverage", doc=[C("cm-err", "### -4028 INVALID_LEVERAGE")]),
        bx=("BX-ACC-04", "BX-ACC-05"),
        request=req("POST", "/fapi/v1/leverage", symbol=UM_SYM, leverage="$BRACKET1_MAX+1"),
        cases=[{"leverage": "0"}, {"leverage": "bracket 1 initialLeverage + 1"}],
        state={}, expect={"http": 400, "code": -4028, "log": {"executed": False}},
        err=(("um-err", -4028), ("cm-err", -4028)),
        plan=(P("leverage -4028, -4161, -2027;"),),
        doc=(C("chg", "The maximum is symbol-specific and equals `initialLeverage` of bracket 1 from", 21),))
    row("WF-SET-03", "SET", "FAPI", "Lowering leverage of an ISOLATED symbol with an open position is refused with -4161",
        bx=("BX-ACC-04",),
        request=req("POST", "/fapi/v1/leverage", symbol=UM_SYM, leverage="3"),
        state={"marginType": "ISOLATED", "leverage": 5, "position_amt": "$QTY"},
        expect={"http": 400, "code": -4161, "log": {"executed": False}}, err=(("um-err", -4161),),
        plan=(P("never lower isolated leverage with a position open (-4161)"),), doc=(S("S2", "BX-ACC-04"),))
    row("WF-SET-04", "SET", "DAPI", "The COIN-M twin of -4161 is -4150 ISOLATED_LEVERAGE_REJECT_WITH_POSITION",
        request=req("POST", "/dapi/v1/leverage", symbol=CM_SYM, leverage="3"),
        state={"marginType": "ISOLATED", "leverage": 5, "position_amt": "$CONTRACTS"},
        expect={"http": 400, "code": -4150, "log": {"executed": False}}, err=(("cm-err", -4150),),
        plan=(P("never lower isolated leverage with a position open (-4161)"),),
        note="Plan 5.6 and D6 name only -4161; -4150 is 'unknown code' (INDETERMINATE) there.")
    row("WF-SET-05", "SET", "BOTH", "A leverage at which the open position exceeds the bracket cap is refused with -2027",
        bx=("BX-ACC-04",),
        request=req("POST", "/fapi/v1/leverage", symbol=UM_SYM, leverage="$HIGH"),
        state={"position_notional": "> notionalCap of the target leverage bracket"},
        expect={"http": 400, "code": -2027, "log": {"executed": False}}, err=(("um-err", -2027), ("cm-err", -2027)),
        plan=(P("leverage -4028, -4161, -2027;"),), doc=(S("S2", "BX-ACC-04"),))
    row("WF-SET-06", "SET", "BOTH", "POST marginType to the value already set answers -4046 (success only after the read-back)",
        bx=("BX-ACC-03",),
        request=req("POST", "/fapi/v1/marginType", symbol=UM_SYM, marginType="ISOLATED"),
        state={"marginType": "ISOLATED"}, expect={"http": 400, "code": -4046, "log": {"executed": False}},
        err=(("um-err", -4046), ("cm-err", -4046)),
        plan=(P("-4046 and -4059 count as success only after the read-back", 1463),), doc=(S("S2", "BX-ACC-03"),))
    row("WF-SET-07", "SET", "BOTH", "POST marginType with open orders answers -4047; whether algo orders count follows MARGINTYPE_COUNTS_ALGO",
        bx=("BX-ACC-03",),
        request=req("POST", "/fapi/v1/marginType", symbol=UM_SYM, marginType="ISOLATED"),
        switch=[{"name": "MARGINTYPE_COUNTS_ALGO", "value": "TRUE"}, {"name": "MARGINTYPE_COUNTS_ALGO", "value": "FALSE"}],
        cases=[{"open_orders": 1, "open_algos": 0, "code": -4047},
               {"open_orders": 0, "open_algos": 1, "code": "-4047 if TRUE, 200 if FALSE"}],
        state={"marginType": "CROSSED", "position_amt": "0"},
        expect={"http": 400, "code": -4047, "log": {"executed": False}}, err=(("um-err", -4047), ("cm-err", -4047)),
        status=UNV, why="BX-ACC-03: whether algo orders count as open orders for -4047 is not stated",
        plan=(P("whether algo orders count for -4047 is UNVERIFIED"),), doc=(S("S17", "BX-ACC-03"),))
    row("WF-SET-08", "SET", "BOTH", "POST marginType with an open position answers -4048",
        bx=("BX-ACC-03",),
        request=req("POST", "/fapi/v1/marginType", symbol=UM_SYM, marginType="ISOLATED"),
        state={"marginType": "CROSSED", "position_amt": "$QTY"}, expect={"http": 400, "code": -4048, "log": {"executed": False}},
        err=(("um-err", -4048), ("cm-err", -4048)),
        plan=(P("Position open: adopt, block entries on the symbol, alert (-4048)"),), doc=(S("S2", "BX-ACC-03"),))
    row("WF-SET-09", "SET", "FAPI", "The marginType parameter takes ISOLATED or CROSSED",
        bx=("BX-ACC-03",),
        request=req("POST", "/fapi/v1/marginType", symbol=UM_SYM, marginType="ISOLATED"),
        state={"marginType": "CROSSED", "position_amt": "0", "open_orders": []},
        expect={"http": 200, "body": {"code": 200, "msg": "success"}, "later_reads": {"GET /fapi/v1/symbolConfig": {"marginType": "ISOLATED"}}},
        status=UNV, why="BX-ACC-03: the parameter name and values were not read; the success body is assumed",
        plan=(P("POST /fapi/v1/marginType."),), doc=(S("S17", "BX-ACC-03"),),
        dapi_half=half("the COIN-M Change Margin Type page was not captured", path="/dapi/v1/marginType"))
    row("WF-SET-10", "SET", "FAPI", "GET symbolConfig returns marginType, isAutoAddMargin, leverage, maxNotionalValue (weight 5)",
        bx=("BX-ACC-03",),
        request=req("GET", "/fapi/v1/symbolConfig", symbol=UM_SYM),
        state={"marginType": "ISOLATED", "leverage": 5},
        expect={"http": 200, "body_rows": [{"symbol": UM_SYM, "marginType": "ISOLATED", "isAutoAddMargin": False,
                                            "leverage": 5, "maxNotionalValue": "$FROM_BRACKET"}], "weight": 5},
        plan=(P("read back through symbolConfig before the entry, else the entry is NOT_SENT"), P("GET /fapi/v1/symbolConfig (5);")),
        doc=(S("S17", "BX-ACC-03"),))

    # =========================================================================================
    # RD: signed reads used by Recon
    # =========================================================================================
    row("WF-RD-01", "RD", "FAPI", "GET order by origClientOrderId returns the order with avgPrice, cumQuote, executedQty, status (weight 1)",
        bx=("BX-LIF-04", "BX-ERR-07"),
        request=req("GET", "/fapi/v1/order", symbol=UM_SYM, origClientOrderId="$CID_A"),
        state={"orders": [{"clientOrderId": "$CID_A", "status": "FILLED"}]},
        expect={"http": 200, "body": {"clientOrderId": "$CID_A", "status": "FILLED"},
                "body_keys": ["avgPrice", "cumQuote", "executedQty", "origQty", "status", "updateTime", "time"], "weight": 1},
        plan=(P("GET /fapi/v1/order by origClientOrderId (1);"),), doc=(S("S11", "BX-LIF-04"),),
        note="The COIN-M twin is WF-RD-18 (cumBase, not cumQuote).")
    row("WF-RD-02", "RD", "BOTH", "GET order for an unknown id answers -2013",
        bx=("BX-ERR-07",),
        request=req("GET", "/fapi/v1/order", symbol=UM_SYM, origClientOrderId="$CID_B"),
        state={"orders": []}, expect={"http": 400, "code": -2013}, err=(("um-err", -2013), ("cm-err", -2013)),
        plan=(P("2 reads of GET by cid answer -2013 at least 1 s apart"),), doc=(S("S2", "BX-ERR-07"),))
    row("WF-RD-03", "RD", "FAPI", "Retention: an order CANCELED/EXPIRED without fill older than 3 days, or any order older than 90 days, answers -2013",
        bx=("BX-LIF-08",),
        request=req("GET", "/fapi/v1/order", symbol=UM_SYM, origClientOrderId="$CID_A"),
        cases=[{"order": "CANCELED, no fill, created 3 days + 1 s ago"}, {"order": "FILLED, created 90 days + 1 s ago"}],
        state={"see": "cases"}, expect={"http": 400, "code": -2013}, err=(("um-err", -2013),),
        plan=(P("GET order is not found for CANCELED/EXPIRED orders with no fill older than 3 days"),), doc=(S("S11", "BX-LIF-08"),),
        dapi_half=half("the COIN-M Query Order retention rule was not captured (CM-ERR lists -2013, but not when it applies)"))
    row("WF-RD-04", "RD", "FAPI", "openOrders returns own and foreign working orders (weight 1 with symbol, 40 without)",
        bx=("BX-STR-08",),
        request=req("GET", "/fapi/v1/openOrders", symbol=UM_SYM),
        state={"open_orders": [{"clientOrderId": "$CID_A"}, {"clientOrderId": "$CID_FOREIGN"}]},
        expect={"http": 200, "body_ids": ["$CID_A", "$CID_FOREIGN"], "weight": {"with_symbol": 1, "without": 40}},
        plan=(P("GET /fapi/v1/openOrders (1 with symbol, 40 without);"),), doc=(S("S17", "BX-ALG-11"),),
        dapi_half=half("the COIN-M Current All Open Orders page (its weights) was not captured; the CM-UM notice shows only that GET /dapi/v1/openOrders exists (WF-RD-05)"))
    row("WF-RD-05", "RD", "DAPI", "GET /dapi/v1/openOrders with an invalid symbol answers -1121",
        request=req("GET", "/dapi/v1/openOrders", symbol="NOSUCH_PERP"),
        state={}, expect={"http": 400, "code": -1121}, err=(("cm-err", -1121),),
        plan=(P("order, openOrders, openAlgoOrders, allOrders (limit 100)"),),
        doc=(S("S9"), C("notes", "GET /dapi/v1/openOrders invalid symbol -> -1121.")))
    row("WF-RD-06", "RD", "FAPI", "allOrders: a window under 7 days, at most 1000 rows, symbol optional since 2026-08-25; a 7-day window is refused",
        dapi_half=half("COIN-M allOrders: only the plan's limit 100 (4.5) is stated; the window rule, the symbol-optional change and the refusal code are USD-M pages",
                       limit_max=100),
        bx=("BX-LIF-08",),
        request=req("GET", "/fapi/v1/allOrders", symbol=UM_SYM, startTime="$T0", endTime="$T0+7d"),
        state={}, expect={"http": 400, "code": -1127, "ok_variant": {"window": "< 7 d", "http": 200, "limit_max": {"FAPI": 1000, "DAPI": 100}}},
        err=(("um-err", -1127),),
        status=UNV, why="the window rule is DOC; the refusal code of a 7-day window is the fake's choice (-1127)",
        plan=(P("GET /fapi/v1/allOrders (5; window under 7 days; limit 1000);"), P("order, openOrders, openAlgoOrders, allOrders (limit 100)")),
        doc=(C("chg", "`GET /fapi/v1/allOrders` (All Orders): the `symbol` parameter changed from mandatory to optional."),
             S("S11", "BX-LIF-08")))
    row("WF-RD-07", "RD", "FAPI", "userTrades: symbol required, span at most 7 days, fromId not with time filters, last 3 months; commission is final here",
        dapi_half=half("the COIN-M Account Trade List page was not captured (its symbol or pair parameters and its span need not match)"),
        bx=("BX-LIF-04",),
        request=req("GET", "/fapi/v1/userTrades", symbol=UM_SYM, startTime="$T0", endTime="$T0+1h"),
        state={"fills": [{"orderId": "$ORDER_ID_A", "id": "$TRADE_ID"}]},
        expect={"http": 200, "body_keys": ["id", "orderId", "price", "qty", "quoteQty", "commission", "commissionAsset",
                                          "realizedPnl", "maker", "buyer", "side", "positionSide", "time"], "weight": 5},
        plan=(P("GET /fapi/v1/userTrades (5; 7-day span; 3 months back);"),
              P("stream commission is provisional, userTrades commission is final")),
        doc=(S("S11", "BX-LIF-04"),))
    row("WF-RD-08", "RD", "BOTH", "forceOrders, allOrders and userTrades of one segment may return both UM and CM rows (CROSS_SEGMENT_HISTORY)",
        request=req("GET", "/fapi/v1/allOrders", startTime="$T0", endTime="$T0+1h"),
        switch=[{"name": "CROSS_SEGMENT_HISTORY", "value": "BOTH"}, {"name": "CROSS_SEGMENT_HISTORY", "value": "SEGMENT_ONLY"}],
        state={"orders": [{"segment": "UM", "symbol": UM_SYM}, {"segment": "CM", "symbol": CM_SYM}]},
        expect={"by_switch": {"BOTH": {"body_symbols": [UM_SYM, CM_SYM]}, "SEGMENT_ONLY": {"body_symbols": [UM_SYM]}},
                "client_rule": "deduplicate by (venue, symbol, id)"},
        status=UNV, why="the change log states both are returned since 2026-08-05; the exact semantics are not given",
        plan=(P("Since 2026-08-05 forceOrders, allOrders and userTrades may return both UM and CM data"),),
        doc=(C("chg", "support returning both UM and CM futures data."),
             C("chg", "`/fapi/v1/*` UM and `/dapi/v1/*` CM) support returning both UM and CM futures data.", dapi=True)))
    row("WF-RD-09", "RD", "FAPI", "positionRisk v3 lists only symbols with a position or open orders and has no marginType or leverage (weight 5)",
        dapi_half=half("the COIN-M twin is GET /dapi/v1/positionRisk (plan 4.5); its page was not captured, so the v3 field list and the absence of marginType and leverage must not be assumed on /dapi",
                       path="/dapi/v1/positionRisk"),
        bx=("BX-ACC-06",),
        request=req("GET", "/fapi/v3/positionRisk", symbol=UM_SYM),
        state={"position_amt": "$QTY"},
        expect={"http": 200, "body_keys": ["symbol", "positionSide", "positionAmt", "entryPrice", "breakEvenPrice", "markPrice",
                                          "unRealizedProfit", "liquidationPrice", "isolatedMargin", "isolatedWallet", "notional",
                                          "marginAsset", "initialMargin", "maintMargin", "positionInitialMargin",
                                          "openOrderInitialMargin", "adl", "updateTime"],
                "body_absent": ["marginType", "leverage"], "weight": 5},
        plan=(P("GET /fapi/v3/positionRisk (5), /fapi/v3/balance (5) and /fapi/v3/account (5)."),), doc=(S("S17", "BX-ACC-06"),))
    row("WF-RD-10", "RD", "FAPI", "income is read by startTime/endTime windows; incomeType includes SPECIAL_FUNDING_FEE (TradFi dividend funding)",
        bx=("BX-ACC-11", "BX-FND-04"),
        request=req("GET", "/fapi/v1/income", startTime="$T0", endTime="$T0+1d"),
        state={"income": [{"incomeType": "FUNDING_FEE"}, {"incomeType": "SPECIAL_FUNDING_FEE", "symbol": "TSLAUSDT"}]},
        expect={"http": 200, "body_types": ["FUNDING_FEE", "SPECIAL_FUNDING_FEE"], "weight": 30},
        plan=(P("C-38 Income reads"), P("- H-FV1 (named owners): Binance TradFi perpetuals pay a dividend \"Special\" funding")),
        doc=(C("chg", "added a new `incomeType` enum value"), C("chg", "the `page` parameter is no longer supported.")))
    row("WF-RD-11", "RD", "FAPI", "From 2026-10-16 a `page` parameter on income is not supported (the fake refuses it)",
        request=req("GET", "/fapi/v1/income", startTime="$T0", endTime="$T0+1d", page="2"),
        state={}, expect={"http": 400, "code": -1103}, err=(("um-err", -1103),),
        status=UNV, why="the change log removes `page`; what Binance answers when it is sent is not stated (fake: -1103 UNKNOWN_PARAM)",
        plan=(P("DECISION: page by startTime/endTime windows everywhere"),),
        doc=(C("chg", "the `page` parameter is no longer supported."),))
    row("WF-RD-12", "RD", "FAPI", "forceOrders returns the account's own liquidation and ADL orders (weight 20 with symbol, 50 without; 90 days)",
        dapi_half=half("forceOrders is a COIN-M twin in plan 4.5, but its weights and retention were not captured", path="/dapi/v1/forceOrders"),
        bx=("BX-LIF-07",),
        request=req("GET", "/fapi/v1/forceOrders", symbol=UM_SYM),
        state={"liquidations": [{"clientOrderId": "autoclose-$N", "autoCloseType": "LIQUIDATION"}]},
        expect={"http": 200, "body_rows": [{"autoCloseType": "LIQUIDATION"}], "weight": {"with_symbol": 20, "without": 50}},
        plan=(P("GET /fapi/v1/forceOrders (20 with symbol, 50 without);"),),
        doc=(S("S17", "BX-LIF-07"), C("notes", "autoCloseType LIQUIDATION|ADL; 90 days.")))
    row("WF-RD-13", "RD", "FAPI", "apiTradingStatus returns indicators per symbol or ACCOUNT with isLocked and plannedRecoverTime",
        bx=("BX-ACC-10",),
        request=req("GET", "/fapi/v1/apiTradingStatus", symbol=UM_SYM),
        state={"indicators": {UM_SYM: [{"indicator": "UFR", "isLocked": True}]}},
        expect={"http": 200, "body_keys": ["indicators"], "indicator_keys": ["indicator", "value", "triggerValue",
                                                                             "plannedRecoverTime", "isLocked"],
                "weight": {"with_symbol": 1, "without": 10}},
        plan=(P("D12 | apiTradingStatus isLocked or reduce-only indicators"), P("GET /fapi/v1/apiTradingStatus (1 with symbol, 10 without);")),
        doc=(S("S12", "BX-ACC-10"),))
    row("WF-RD-14", "RD", "FAPI", "accountConfig returns canTrade, dualSidePosition, multiAssetsMargin, tradeGroupId (weight 5)",
        bx=("BX-ACC-10",),
        request=req("GET", "/fapi/v1/accountConfig"),
        state={"dualSidePosition": False, "multiAssetsMargin": False},
        expect={"http": 200, "body_keys": ["feeTier", "canTrade", "canDeposit", "canWithdraw", "dualSidePosition", "updateTime",
                                          "multiAssetsMargin", "tradeGroupId"], "weight": 5},
        plan=(P("GET /fapi/v1/accountConfig (5);"),), doc=(S("S12", "BX-ACC-10"),),
        note="canWithdraw is never proof about the key (BX-SEC-06).")
    row("WF-RD-15", "RD", "FAPI", "positionSide/dual and multiAssetsMargin GETs cost weight 30 each",
        bx=("BX-ACC-01", "BX-ACC-02"),
        request=req("GET", "/fapi/v1/positionSide/dual"),
        cases=[{"path": "/fapi/v1/positionSide/dual", "body": {"dualSidePosition": False}},
               {"path": "/fapi/v1/multiAssetsMargin", "body": {"multiAssetsMargin": False}}],
        state={}, expect={"http": 200, "weight": 30},
        plan=(P("GET /fapi/v1/positionSide/dual (30);"), P("GET /fapi/v1/multiAssetsMargin (30);")), doc=(S("S12", "BX-ACC-01"),))
    row("WF-RD-16", "RD", "FAPI", "GET time returns serverTime in milliseconds (weight 1); the fake's clock is the CLOCK_SKEW reference",
        dapi_half=half("the COIN-M Check Server Time page was not captured", path="/dapi/v1/time"),
        bx=("BX-TIME-03",),
        request=req("GET", "/fapi/v1/time"), state={"clock_offset_ms": "0 or CLOCK_SKEW"}, faults=["CLOCK_SKEW"],
        expect={"http": 200, "body_keys": ["serverTime"], "weight": 1},
        plan=(P("S2: a ClockOffsetEstimator round (8 probes)."),), doc=(S("S13", "BX-TIME-03"),))
    row("WF-RD-17", "RD", "SPOT", "GET /sapi/v1/account/apiRestrictions (spot host) returns the key flags; PERMISSION_FLIP sets enableWithdrawals true",
        bx=("BX-SEC-05",),
        request=req("GET", "/sapi/v1/account/apiRestrictions"), faults=["PERMISSION_FLIP"],
        state={"key": {"enableWithdrawals": False, "enableFutures": True}},
        expect={"http": 200, "body_keys": ["ipRestrict", "createTime", "enableReading", "enableWithdrawals",
                                          "enableInternalTransfer", "enableMargin", "enableFutures", "permitsUniversalTransfer",
                                          "enableVanillaOptions", "enableFixApiTrade", "enableFixReadOnly",
                                          "enableSpotAndMarginTrading", "enablePortfolioMarginTrading"],
                "after_fault": {"enableWithdrawals": True}, "weight": 1},
        status=UNV, why="BX-SEC-05: field semantics and whether a futures-only key may call it are RV",
        verify_by="BX-PROBE-15 (the user's own signed read)",
        plan=(P("Spot host: GET /sapi/v1/account/apiRestrictions (1)."),), doc=(S("S18", "BX-SEC-05"),))
    row("WF-RD-18", "RD", "DAPI", "GET /dapi/v1/order by origClientOrderId returns the order with avgPrice, cumBase (not cumQuote), executedQty and status",
        request=req("GET", "/dapi/v1/order", symbol=CM_SYM, origClientOrderId="$CID_A"),
        state={"orders": [{"clientOrderId": "$CID_A", "status": "FILLED"}]},
        expect={"http": 200, "body": {"clientOrderId": "$CID_A", "status": "FILLED"},
                "body_keys": ["avgPrice", "cumBase", "executedQty", "origQty", "status", "updateTime", "time"],
                "body_absent": ["cumQuote"]},
        status=UNV, why="the COIN-M Query Order page was not captured; that the query carries cumBase (not cumQuote) is read from the CM-UM notice C.1, which drops cumQuote/cumBase from the place, modify and cancel answers only",
        verify_by="P5-P1 (re-read of the COIN-M Query Order page)",
        plan=(P("order, openOrders, openAlgoOrders, allOrders (limit 100), userTrades, forceOrders, income, positionRisk, balance, account;"),
              P("Fill data from order queries or userTrades, never from the place response (DOC CM-UM C.1).")),
        doc=(S("S9"), C("notes", "- Order place/modify/cancel responses drop avgPrice, cumQuote/cumBase.")),
        note="The USD-M twin is WF-RD-01. The weight of the COIN-M query was not captured and is not asserted.")

    # =========================================================================================
    # RL: rate limits (one pool per account and IP across fapi and dapi)
    # =========================================================================================
    row("WF-RL-01", "RL", "BOTH", "One IP weight pool of 2400 per minute is shared by fapi and dapi; X-MBX-USED-WEIGHT-1M counts both",
        bx=("BX-RL-01", "BX-RL-02"),
        request=req("GET", "/dapi/v1/openOrders", symbol=CM_SYM),
        state={"weight_used_1m": "1000 from /fapi requests in this minute"},
        expect={"http": 200, "headers": {"X-MBX-USED-WEIGHT-1M": "1001"}},
        kills=("F-07",),
        plan=(P("one IP weight pool shared by fapi and dapi;"), P("F-07: dapi weight is counted in a separate pool.")),
        doc=(S("S9", "BX-RL-01"), C("notes", "Shared rate limits: IP 2400/min fapi+dapi"), C("um-gi", "### IP Limits")))
    row("WF-RL-02", "RL", "BOTH", "The 1200-per-minute order counter is per account and shared by fapi and dapi; the next order on either host gets 429 -1015",
        bx=("BX-RL-01", "BX-RL-02"),
        request=req("POST", "/dapi/v1/order", symbol=CM_SYM, side="BUY", type="LIMIT", timeInForce="IOC",
                    quantity="$CONTRACTS", price="$PRICE_REST", newClientOrderId="$CID_A"),
        cases=[{"order_count_1m": "1200 = 700 fapi + 500 dapi orders", "request": "POST /dapi/v1/order"},
               {"order_count_1m": "1200 = 700 fapi + 500 dapi orders", "request": "POST /fapi/v1/order"}],
        state={"order_count_1m": "1200 (fapi and dapi together)", "order_count_10s": "below 300 on both hosts"},
        expect={"http": 429, "code": -1015, "log": {"executed": False}}, err=(("um-err", -1015), ("cm-err", -1015)),
        kills=("F-07",),
        plan=(P("order counters for 10 s and 1 min; 429 then 418;"), P("one IP pool of 2400/min and order pools of 1200/min and 300/10 s for both venues")),
        doc=(S("S9", "BX-RL-01"), C("notes", "orders 1200/min + 300/10s shared."), C("notes", "ORDERS 1200/1m (no 10s entry)", dapi=True),
             C("um-gi", "### Order Rate Limits"), C("cm-gi", "- **The order rate limit is counted against each account**.")),
        note="The 10 s counter is WF-RL-08 (fapi orders, VERIFIED) and WF-RL-06 (whether dapi orders count in it: UNVERIFIED, the LIVE dapi exchangeInfo lists no 10 s ORDERS limit).")
    row("WF-RL-03", "RL", "BOTH", "Exceeding the IP weight answers 429 -1003; the request is not executed",
        bx=("BX-RL-03",), faults=["RATE_429"],
        request=req("GET", "/fapi/v1/openOrders"),
        state={"weight_used_1m": "2400"}, expect={"http": 429, "code": -1003, "log": {"executed": False}},
        err=(("um-err", -1003), ("cm-err", -1003)),
        plan=(P("on 429 only the PROTECT lane continues"), P("order counters for 10 s and 1 min; 429 then 418;")),
        doc=(C("um-gi", "HTTP `429` return code is used when breaking a request rate limit."),))
    row("WF-RL-04", "RL", "BOTH", "Requests sent after 429 lead to a 418 IP ban (2 minutes to 3 days); during the ban every request answers 418 unexecuted",
        bx=("BX-RL-03",), faults=["BAN_418"],
        request=req("POST", "/fapi/v1/order", symbol=UM_SYM, side="SELL", type="MARKET", quantity="$QTY", reduceOnly="true",
                    newClientOrderId="$CID_CLOSE"),
        state={"after": "requests sent while 429 was active", "ban_s": "120 on first ban"},
        expect={"http": 418, "log": {"executed": False}, "applies_to": "every request of the IP, reduce-only included",
                "retry_after": "UNVERIFIED header form"},
        plan=(P("on 418 everything stops until the ban ends."),),
        doc=(C("um-gi", "an automated IP ban (HTTP status 418).**"), C("um-gi", "**scale in duration** for repeat offenders, **from 2 minutes to 3 days**."),
             C("cm-gi", "an automated IP ban (HTTP status 418).**"), C("cm-gi", "**scale in duration** for repeat offenders, **from 2 minutes to 3 days**.")))
    row("WF-RL-05", "RL", "FAPI", "Endpoint weights used by the governor",
        dapi_half=half("the COIN-M endpoint weights were not captured; the weights of plan 4.5 are the USD-M pages"),
        bx=("BX-RL-04", "BX-ALG-14"),
        request=None,
        cases=[{"endpoint": "POST/PUT /fapi/v1/order", "ip": 0, "orders_10s": 1, "orders_1m": 1},
               {"endpoint": "POST /fapi/v1/algoOrder", "ip": 0, "orders_10s": 1, "orders_1m": 1},
               {"endpoint": "DELETE /fapi/v1/order", "ip": 1}, {"endpoint": "DELETE /fapi/v1/algoOrder", "ip": 1},
               {"endpoint": "GET /fapi/v1/order", "ip": 1}, {"endpoint": "GET /fapi/v1/algoOrder", "ip": 1},
               {"endpoint": "GET /fapi/v1/openOrders", "ip": "1 / 40"}, {"endpoint": "GET /fapi/v1/openAlgoOrders", "ip": "1 / 40"},
               {"endpoint": "GET /fapi/v1/allOrders", "ip": 5}, {"endpoint": "GET /fapi/v1/allAlgoOrders", "ip": 5},
               {"endpoint": "GET /fapi/v1/userTrades", "ip": 5}, {"endpoint": "GET /fapi/v3/positionRisk", "ip": 5},
               {"endpoint": "GET /fapi/v3/balance", "ip": 5}, {"endpoint": "GET /fapi/v3/account", "ip": 5},
               {"endpoint": "GET /fapi/v1/symbolConfig", "ip": 5}, {"endpoint": "GET /fapi/v1/accountConfig", "ip": 5},
               {"endpoint": "GET /fapi/v1/income", "ip": 30}, {"endpoint": "GET /fapi/v1/forceOrders", "ip": "20 / 50"},
               {"endpoint": "GET /fapi/v1/commissionRate", "ip": 20}, {"endpoint": "GET /fapi/v1/leverageBracket", "ip": 1},
               {"endpoint": "GET /fapi/v1/orderAmendment", "ip": 1}, {"endpoint": "POST /fapi/v1/leverage", "ip": 1},
               {"endpoint": "POST /fapi/v1/marginType", "ip": 1}, {"endpoint": "POST/PUT /fapi/v1/listenKey", "ip": 1},
               {"endpoint": "GET /fapi/v1/time", "ip": 1}],
        state={}, expect={"rule": "X-MBX-USED-WEIGHT-1M grows by the ip weight; order counters by the order weights"},
        plan=(P("4.5 New signed reads (BinanceReconReads; each needs U1; weights DOC)"), P("POST /fapi/v1/order (LIMIT, MARKET; ORDER count 1, IP 0)")),
        doc=(S("S11", "BX-RL-04"), C("chg", "Request Weight now follows the order rate limits: `1` on 10s order rate limit")))
    row("WF-RL-06", "RL", "DAPI", "dapi orders count in the shared 10 s order counter although the LIVE dapi exchangeInfo lists no 10 s ORDERS limit",
        request=req("POST", "/dapi/v1/order", symbol=CM_SYM, side="BUY", type="LIMIT", timeInForce="IOC",
                    quantity="$CONTRACTS", price="$PRICE_REST", newClientOrderId="$CID_A"),
        state={"order_count_10s": "299"},
        expect={"http": 200, "headers": {"X-MBX-ORDER-COUNT-10S": "300"}},
        status=UNV, why="S9 says one shared 300/10 s pool; LIVE dapi exchangeInfo (2026-10-15) lists ORDERS 1200/1m only",
        kills=("F-07",),
        plan=(P("DOC CM-UM notice A.3: one IP pool of 2400/min and order pools of 1200/min and 300/10 s for both venues;"),),
        doc=(S("S9"), C("notes", "ORDERS 1200/1m (no 10s entry)")))
    row("WF-RL-07", "RL", "BOTH", "A rejected order is not guaranteed to carry the X-MBX-ORDER-COUNT header",
        bx=("BX-RL-02",),
        request=req("POST", "/fapi/v1/order", symbol=UM_SYM, side="BUY", type="LIMIT", timeInForce="IOC", quantity="minQty - stepSize",
                    price="$PRICE_REST", newClientOrderId="$CID_A"),
        state={}, expect={"http": 400, "code": -4004, "headers_optional": ["X-MBX-ORDER-COUNT-10S", "X-MBX-ORDER-COUNT-1M"]},
        err=(("um-err", -4004), ("cm-err", -4004)),
        plan=(P("reads X-MBX-USED-WEIGHT-1M and the ORDER-COUNT headers;"),),
        doc=(C("um-gi", "- Rejected/unsuccessful orders are not guaranteed to have `X-MBX-ORDER-COUNT-**` headers in the"),
             C("cm-gi", "- Rejected/unsuccessful orders are not guaranteed to have `X-MBX-ORDER-COUNT-**` headers in the")))
    row("WF-RL-08", "RL", "FAPI", "The USD-M 10 s order counter (300) refuses the next fapi order with 429 -1015",
        bx=("BX-RL-01", "BX-RL-02"),
        request=req("POST", "/fapi/v1/order", symbol=UM_SYM, side="BUY", type="LIMIT", timeInForce="IOC", quantity="$QTY",
                    price="$PRICE_REST", newClientOrderId="$CID_A"),
        state={"order_count_10s": "300 fapi orders in the last 10 s", "order_count_1m": "below 1200"},
        expect={"http": 429, "code": -1015, "log": {"executed": False}}, err=(("um-err", -1015),),
        plan=(P("order counters for 10 s and 1 min; 429 then 418;"),),
        doc=(S("S9", "BX-RL-01"), C("notes", "fapi exchangeInfo rateLimits: REQUEST_WEIGHT 2400/1m; ORDERS 1200/1m; ORDERS 300/10s."),
             C("um-gi", "### Order Rate Limits")),
        note="Whether dapi orders also count in this 10 s counter is WF-RL-06 (UNVERIFIED).")

    # =========================================================================================
    # ERR: documented ambiguous answers and the transport fault plan
    # =========================================================================================
    entry = req("POST", "/fapi/v1/order", symbol=UM_SYM, side="BUY", type="LIMIT", timeInForce="IOC", quantity="$QTY",
                price="$PRICE_CROSS", newClientOrderId="$CID_A", selfTradePreventionMode="EXPIRE_TAKER", newOrderRespType="RESULT")
    row("WF-ERR-01", "ERR", "BOTH", "503 'Unknown error, please check your request or try again later.': the order WAS executed and the answer says nothing",
        bx=("BX-ERR-02",), faults=["DROP_RESPONSE"], request=entry,
        state={"fault": "DROP_RESPONSE(kind=503_UNKNOWN)"},
        expect={"http": 503, "msg": "Unknown error, please check your request or try again later.", "log": {"executed": True},
                "later_reads": {"GET /fapi/v1/order": {"clientOrderId": "$CID_A", "status": "FILLED or EXPIRED"}}},
        plan=(P("DROP_RESPONSE (READ fault, 503 Unknown, -1006, -1007, 408)"),),
        doc=(C("um-gi", "It is important to **NOT** treat this as a failure operation; the execution status is"),
             C("cm-gi", "#### A. “Unknown error, please check your request or try again later.” (Execution status **unknown**)")))
    row("WF-ERR-02", "ERR", "BOTH", "-1006 and -1007 (execution status unknown): the fake executes the order",
        bx=("BX-ERR-06",), faults=["DROP_RESPONSE"], request=entry,
        cases=[{"code": -1006}, {"code": -1007}], state={"fault": "DROP_RESPONSE(kind=-1006|-1007)"},
        expect={"http": 500, "code": "per case", "log": {"executed": True}},
        err=(("um-err", -1006), ("um-err", -1007), ("cm-err", -1006), ("cm-err", -1007)),
        status=UNV, why="the codes and their meaning (execution status unknown) are DOC; the HTTP status that carries them is not documented (the fake uses 500), and executing the order is the injected worst case",
        plan=(P("DROP_RESPONSE (READ fault, 503 Unknown, -1006, -1007, 408)"),), doc=(S("S2", "BX-ERR-06"),),
        note="Plan 5.6 classifies by the code before the HTTP status, so the 500 does not change the client's outcome.")
    row("WF-ERR-03", "ERR", "BOTH", "HTTP 408 (timeout waiting for the backend): the fake executes the order",
        bx=("BX-ERR-01",), faults=["DROP_RESPONSE"], request=entry, state={"fault": "DROP_RESPONSE(kind=408)"},
        expect={"http": 408, "log": {"executed": True}},
        plan=(P("DROP_RESPONSE (READ fault, 503 Unknown, -1006, -1007, 408)"),),
        doc=(C("um-gi", "- HTTP `408` return code is used when a timeout has occurred while waiting for a response from the"),
             C("cm-gi", "- HTTP `408` return code is used when a timeout has occurred while waiting for a response from the")))
    row("WF-ERR-04", "ERR", "BOTH", "READ fault (connection reset after the request was written): executed, no response",
        bx=("BX-ERR-02",), faults=["DROP_RESPONSE"], request=entry, state={"fault": "DROP_RESPONSE(kind=READ)"},
        expect={"http": None, "transport": "reset after the head was read or before any byte of the answer", "log": {"executed": True, "phase": "READ"}},
        plan=(P("DROP_RESPONSE (READ fault, 503 Unknown, -1006, -1007, 408)"), P("A reset after the head is read, a timeout or 503 Unknown gives INDETERMINATE.")),
        doc=(S("S1", "BX-ERR-02"),
             C("cm-gi", "#### A. “Unknown error, please check your request or try again later.” (Execution status **unknown**)")),
        basis="TRANSPORT_MODEL",
        note="A transport model, not an exchange fact: the worst case (executed) is what the fake does.")
    row("WF-ERR-05", "ERR", "BOTH", "503 'Service Unavailable.' is a 100% failure: never executed",
        bx=("BX-ERR-03",), faults=["REFUSE_NOT_EXECUTED"], request=entry, state={"fault": "REFUSE_NOT_EXECUTED(kind=503_UNAVAILABLE)"},
        expect={"http": 503, "msg": "Service Unavailable.", "log": {"executed": False}},
        kills=("F-04",),
        plan=(P("REFUSE_NOT_EXECUTED (503 Unavailable, -1008, -1001)"), P("F-04: a \"Service Unavailable\" request is executed;")),
        doc=(C("um-gi", "- **Meaning**: Service temporarily unavailable; **100% failure**."),
             C("cm-gi", "- **Meaning**: Service temporarily unavailable; **100% failure**.")))
    row("WF-ERR-06", "ERR", "BOTH", "-1008 on a non-reduce-only POST order is a 100% failure (HTTP 503), never executed",
        bx=("BX-ERR-04", "BX-RL-05"), faults=["REFUSE_NOT_EXECUTED"], request=entry,
        state={"fault": "REFUSE_NOT_EXECUTED(kind=-1008)"},
        expect={"http": 503, "code": -1008, "log": {"executed": False}}, err=(("um-err", -1008), ("cm-err", -1008)),
        kills=("F-04",),
        plan=(P("REFUSE_NOT_EXECUTED (503 Unavailable, -1008, -1001)"),),
        doc=(C("um-gi", "- **Meaning**: System overload; **100% failure**."),))
    row("WF-ERR-07", "ERR", "BOTH", "-1001 'Internal error; unable to process your request.' is a failure that may be resent: never executed",
        bx=("BX-ERR-05",), faults=["REFUSE_NOT_EXECUTED"], request=entry, state={"fault": "REFUSE_NOT_EXECUTED(kind=-1001)"},
        expect={"http": 503, "code": -1001, "log": {"executed": False}}, err=(("um-err", -1001), ("cm-err", -1001)),
        kills=("F-04",),
        plan=(P("REFUSE_NOT_EXECUTED (503 Unavailable, -1008, -1001)"),),
        doc=(C("um-gi", "again.\"** returned in the response, it means this is a failure API operation and you can resend"),))
    row("WF-ERR-08", "ERR", "BOTH", "CONNECT_FAIL: nothing reaches the fake; the log shows phase CONNECT, executed no",
        bx=("BX-ERR-01",), faults=["CONNECT_FAIL"], request=entry, state={"fault": "CONNECT_FAIL"},
        expect={"http": None, "log": {"executed": False, "phase": "CONNECT", "bytes_received": 0}},
        plan=(P("a CONNECT fault means NOT_SENT."), P("NOT_SENT: a transport fault in phase CONNECT")),
        doc=(S("S1", "BX-ERR-01"),), basis="TRANSPORT_MODEL",
        note="A transport model; whether httpx2/httpcore2 retry a POST is MEASURED in E7 (section 17).")
    row("WF-ERR-09", "ERR", "BOTH", "A 5XX 'Request occur unknown error.' leaves execution unknown: the fake executes",
        bx=("BX-ERR-05",), faults=["DROP_RESPONSE"], request=entry, state={"fault": "DROP_RESPONSE(kind=5XX_UNKNOWN)"},
        expect={"http": 500, "msg": "Request occur unknown error.", "log": {"executed": True}},
        status=UNV, why="BX-ERR-05: 'please retry later' with no statement whether execution is excluded",
        plan=(P("503 \"Unknown error...\", any other 503 text, 408, other 5XX;"),),
        doc=(C("um-gi", "1. If there is an error message **\"Request occur unknown error.\"**, please retry later."),
             C("cm-gi", "1. If there is an error message **\"Request occur unknown error.\"**, please retry later.")))
    ambiguous = [{"name": "AMBIGUOUS_CODE_EXECUTED", "value": "TRUE"}, {"name": "AMBIGUOUS_CODE_EXECUTED", "value": "FALSE"}]
    row("WF-ERR-10", "ERR", "BOTH", "-1016 (service shutting down / maintenance): executed or not per AMBIGUOUS_CODE_EXECUTED (default: executed)",
        request=entry, faults=["DROP_RESPONSE"], state={"fault": "DROP_RESPONSE(kind=-1016)"}, switch=ambiguous,
        expect={"http": 503, "code": -1016, "by_switch": {"TRUE": {"log": {"executed": True}}, "FALSE": {"log": {"executed": False}}}},
        err=(("um-err", -1016), ("cm-err", -1016)),
        status=UNV, why="whether -1016 excludes execution is not documented; CM maintenance also gave 239999 and -1109",
        plan=(P("-1016 (maintenance) is INDETERMINATE."),), doc=(C("notes", "maintenance errors -1016, 239999, -1109."),),
        note="Both values run in every campaign (RC-A01). The HTTP status that carries -1016 is not documented; the fake uses 503.")
    row("WF-ERR-11", "ERR", "FAPI", "-5028 (outside the matching-engine recvWindow): executed or not per AMBIGUOUS_CODE_EXECUTED (default: executed)",
        bx=("BX-TIME-02",), request=entry, faults=["CLOCK_SKEW"], state={"fault": "CLOCK_SKEW(me_window_breach)"}, switch=ambiguous,
        expect={"http": 400, "code": -5028, "by_switch": {"TRUE": {"log": {"executed": True}}, "FALSE": {"log": {"executed": False}}}},
        err=(("um-err", -5028),),
        status=UNV, why="BX-PROBE-16: whether -5028 guarantees that no order exists is unproven; its HTTP status is not documented (the fake uses 400)",
        plan=(P("-5028 is INDETERMINATE for writes, with a clock-resync flag."), P("BX-PROBE-16 cannot prove that it means no order.")),
        doc=(S("S2", "BX-TIME-02"),),
        note="The COIN-M page has no -5028; its twin is WF-ERR-14 (-4188 ME_INVALID_TIMESTAMP).")
    row("WF-ERR-12", "ERR", "BOTH", "QUERY_LAG: after an executed write, reads by id and list reads hide the order for lag_ms; the stream is unaffected",
        bx=("BX-ERR-07", "BX-STR-02"), faults=["QUERY_LAG"], request=entry,
        state={"fault": "QUERY_LAG(lag_ms=3000|12000|90000, positions=LAG|IMMEDIATE)"},
        expect={"log": {"executed": True},
                "during_lag": {"GET /fapi/v1/order": {"code": -2013}, "GET /fapi/v1/openOrders": "omits $CID_A",
                               "GET /fapi/v1/allOrders": "omits $CID_A", "GET /fapi/v1/userTrades": "omits its fills",
                               "GET /fapi/v3/positionRisk": {"positions=LAG (default)": "unchanged (the worst case for O17)",
                                                             "positions=IMMEDIATE": "shows the new position"}},
                "after_lag": {"GET /fapi/v1/order": {"clientOrderId": "$CID_A"}},
                "stream": "ORDER_TRADE_UPDATE delivered unless STREAM_DROP is also active"},
        status=UNV, why="an injected failure mode: the lag is DOC ('may experience query delays'), its bound is not (RC-A12), and whether positionRisk lags like the order queries is unknown (RC-A12)",
        kills=("F-03",),
        plan=(P("QUERY_LAG", 1259), P("F-03: QUERY_LAG is ignored;"), P("The REST query lag after an accept has no documented bound.")),
        doc=(C("um-uds", "- Considering that RESTful endpoints may experience query delays under volatile market conditions,"),
             C("cm-uds", "- Considering that RESTful endpoints may experience query delays under volatile market conditions,")),
        note="Campaign values: 3 s (FT05), 12 s and 90 s (FT30), positions=LAG unless a scenario names IMMEDIATE.")
    row("WF-ERR-13", "ERR", "BOTH", "The cumulative filled quantity z of an order never decreases in any event or read",
        bx=("BX-LIF-03",),
        request=None, faults=["STREAM_DUP", "STREAM_REORDER", "STREAM_DELAY"],
        state={"fills": "3 fills of one order"},
        expect={"invariant": "for each order the z values the fake emits, in emission order per event type, are non-decreasing; REST executedQty is non-decreasing over time",
                "faults_note": "STREAM_DUP/REORDER/DELAY change delivery, never the z carried by a given fill event"},
        kills=("F-05",),
        plan=(P("cum_qty (z) never decreases"), P("F-05: z decreases;")),
        doc=(S("S17", "BX-LIF-03"),), basis="FAKE_RULE",
        note="The fake's own invariant (E6 F-05) on both hosts; z is the cumulative filled quantity of ORDER_TRADE_UPDATE.")
    row("WF-ERR-14", "ERR", "DAPI", "-4188 ME_INVALID_TIMESTAMP (the COIN-M twin of -5028): executed or not per AMBIGUOUS_CODE_EXECUTED (default: executed)",
        request=req("POST", "/dapi/v1/order", symbol=CM_SYM, side="BUY", type="LIMIT", timeInForce="IOC", quantity="$CONTRACTS",
                    price="$PRICE_CROSS", newClientOrderId="$CID_A"),
        faults=["CLOCK_SKEW"], state={"fault": "CLOCK_SKEW(me_window_breach)"}, switch=ambiguous,
        expect={"http": 400, "code": -4188, "by_switch": {"TRUE": {"log": {"executed": True}}, "FALSE": {"log": {"executed": False}}}},
        err=(("cm-err", -4188),),
        status=UNV, why="as -5028 (BX-PROBE-16): whether -4188 guarantees that no order exists is unproven; its HTTP status is not documented (the fake uses 400)",
        plan=(P("-5028 is INDETERMINATE for writes, with a clock-resync flag."), P("POST, DELETE and PUT /dapi/v1/order")),
        note="Plan 5.6 lists -5028 only: -4188 falls to 'unknown code' (INDETERMINATE) there, without the clock-resync flag (README finding 1).")

    # =========================================================================================
    # TIME / SIGN
    # =========================================================================================
    row("WF-TIME-01", "TIME", "BOTH", "A timestamp 1000 ms or more ahead of serverTime is refused with -1021",
        bx=("BX-TIME-01", "BX-TIME-02"), faults=["CLOCK_SKEW"], request=entry,
        state={"clock_offset_ms": "+1500 (client ahead)"}, expect={"http": 400, "code": -1021, "log": {"executed": False}},
        err=(("um-err", -1021), ("cm-err", -1021)),
        plan=(P("DOC acceptance rule: timestamp < serverTime + 1000 and serverTime - timestamp <= recvWindow."),),
        doc=(C("um-gi", "if (timestamp < serverTime + 1000 && serverTime - timestamp <= recvWindow) {"),
             C("cm-gi", "if (timestamp < serverTime + 1000 && serverTime - timestamp <= recvWindow) {")))
    row("WF-TIME-02", "TIME", "BOTH", "A request older than recvWindow (serverTime - timestamp > recvWindow) is refused with -1021",
        bx=("BX-TIME-01",), request=entry, state={"arrival": "serverTime - timestamp = 3001 with recvWindow 3000"},
        expect={"http": 400, "code": -1021, "log": {"executed": False}}, err=(("um-err", -1021), ("cm-err", -1021)),
        plan=(P("C-04 recvWindow for writes"),), doc=(C("um-gi", "if (timestamp < serverTime + 1000 && serverTime - timestamp <= recvWindow) {"),
                                                      C("cm-gi", "if (timestamp < serverTime + 1000 && serverTime - timestamp <= recvWindow) {")))
    row("WF-TIME-03", "TIME", "BOTH", "recvWindow defaults to 5000 when not sent",
        bx=("BX-TIME-01",), request=None, state={"recvWindow": "absent", "arrival": "serverTime - timestamp = 4999"},
        expect={"accepted": True, "and": "5001 -> -1021"},
        plan=(P("Reads keep exec.recv_window_ms = 5000."),), doc=(C("um-gi", "`timestamp` the request is valid for. If `recvWindow` is not sent, **it defaults to 5000**."),
                                                               C("cm-gi", "`timestamp` the request is valid for. If `recvWindow` is not sent, **it defaults to 5000**.")))
    row("WF-TIME-04", "TIME", "BOTH", "HMAC SHA256 over totalParams (query string + body), signature last; a wrong signature answers -1022",
        bx=("BX-SEC-02",), request=entry, state={"signature": "flipped last hex digit"},
        expect={"http": 400, "code": -1022, "log": {"executed": False}}, err=(("um-err", -1022), ("cm-err", -1022)),
        plan=(P("signing checks;"), P("FakeBinance (and FakeBybit, FakeOKX, FakeKraken) also serve the safe box's loopback suites")),
        doc=(C("um-gi", "- `totalParams` is defined as the `query string` concatenated with the `request body`."),
             C("cm-gi", "- `totalParams` is defined as the `query string` concatenated with the `request body`.")))
    row("WF-TIME-05", "TIME", "BOTH", "Ed25519 (and RSA) signatures on REST: the fake verifies them; Binance's REST acceptance of Ed25519 is unproven",
        bx=("BX-SEC-03",), request=entry, state={"key_type": "Ed25519"},
        expect={"http": 200, "log": {"executed": True}},
        status=UNV, why="BX-SEC-03 / SC-RV-04: REST General Info documents HMAC and RSA only; Ed25519 is documented for WebSocket session.logon",
        verify_by="BX-PROBE-14 (the user's own signed read)",
        plan=(P("signing checks;"),), doc=(S("S1", "BX-SEC-03"), C("cm-gi", "### SIGNED Endpoint Examples for POST /dapi/v1/order - RSA Keys")),
        note="The COIN-M General Info page shows HMAC and RSA examples for POST /dapi/v1/order and no Ed25519 either.")
    row("WF-TIME-06", "TIME", "BOTH", "A key that lacks the permission for the endpoint answers -2015 'Invalid API-key, IP, or permissions for action.'",
        bx=("BX-SEC-07",), request=entry, state={"key": "reading only"},
        expect={"http": 401, "code": -2015, "log": {"executed": False}}, err=(("um-err", -2015), ("cm-err", -2015)),
        status=UNV, why="the HTTP status of -2015 on REST is not stated (the WebSocket API page shows 401)",
        plan=(P("AUTH_OR_CLOCK: -1021, -1022, -2014, -2015, -1002."),), doc=(S("S2", "BX-SEC-07"),))
    row("WF-TIME-07", "TIME", "BOTH", "listenKey endpoints need the API key only (USER_STREAM), no timestamp or signature",
        bx=("BX-SEC-01",), request=req("POST", "/fapi/v1/listenKey"), state={},
        expect={"http": 200, "signature_required": False},
        plan=(P("Stream session class: POST and PUT /fapi/v1/listenKey and /dapi/v1/listenKey."),),
        doc=(C("um-gi", "USER_STREAM", 185), C("cm-gi", "USER_STREAM", 159)))

    # =========================================================================================
    # STR: user-data streams
    # =========================================================================================
    row("WF-STR-01", "STR", "BOTH", "POST listenKey returns the account's active key if one exists and extends it by 60 minutes",
        bx=("BX-STR-01",), request=req("POST", "/fapi/v1/listenKey"),
        state={"active_listen_key": "$LK_1"}, expect={"http": 200, "body": {"listenKey": "$LK_1"}, "valid_until": "now + 60 min", "weight": 1},
        plan=(P("listenKey POST, PUT and -1125;"), P("Reason: DOC says POST returns \"the active key\" of the account")),
        doc=(C("um-uds", "- Doing a `POST` on an account with an active `listenKey` will return the currently active"),
             C("cm-uds", "- Doing a `POST` on an account with an active `listenKey` will return the currently active")))
    row("WF-STR-02", "STR", "BOTH", "PUT listenKey extends it by 60 minutes; an unknown or expired key answers -1125",
        bx=("BX-STR-01",), request=req("PUT", "/fapi/v1/listenKey"),
        cases=[{"key": "active", "http": 200}, {"key": "expired or unknown", "http": 400, "code": -1125}],
        state={"see": "cases"}, expect={"http": "per case", "code": -1125}, err=(("um-err", -1125), ("cm-err", -1125)),
        plan=(P("Keepalive PUT every stream.user.keepalive_s. -1125 means POST again."),),
        doc=(C("um-uds", "- Doing a `PUT` on a `listenKey` will extend its validity for 60 minutes, if response `-1125` error"),
             C("cm-uds", "- Doing a `PUT` on a `listenKey` will extend its validity for 60 minutes, if response `-1125` error")))
    row("WF-STR-03", "STR", "BOTH", "LISTENKEY_EXPIRE: without a PUT for 60 minutes the key expires, listenKeyExpired is pushed and no further event arrives",
        bx=("BX-STR-01", "BX-STR-07"), faults=["LISTENKEY_EXPIRE"], request=None,
        state={"last_put": "60 min ago"},
        expect={"events": [{"e": "listenKeyExpired"}], "after": "no user event until a new valid key is used",
                "socket": "may stay open (unrelated to disconnection)"},
        plan=(P("L-G | listenKeyExpired, or PUT -1125"),),
        doc=(C("um-uds", "- This event is not related to the websocket disconnection."),
             C("um-uds", "- No more user data event will be updated after this event received until a new valid `listenKey`"),
             C("cm-uds", "- No more user data event will be updated after this event received until a new valid `listenKey`")))
    row("WF-STR-04", "STR", "BOTH", "Whether one listenKey serves the account or each API key follows LISTENKEY_SCOPE",
        request=req("POST", "/fapi/v1/listenKey"),
        switch=[{"name": "LISTENKEY_SCOPE", "value": "PER_ACCOUNT"}, {"name": "LISTENKEY_SCOPE", "value": "PER_KEY"}],
        state={"keys": ["sbox key", "the user's other key"], "active_listen_key_of_other_key": "$LK_OTHER"},
        expect={"by_switch": {"PER_ACCOUNT": {"body": {"listenKey": "$LK_OTHER"}}, "PER_KEY": {"body": {"listenKey": "$LK_NEW"}}}},
        status=UNV, why="the DOC says 'an account with an active listenKey'; per account or per key is a P5-P1 item",
        verify_by="P5-P1 (one listenKey per account or per key)",
        plan=(P("whether there is one listenKey per account or per key."),),
        doc=(C("um-uds", "- Doing a `POST` on an account with an active `listenKey` will return the currently active"),
             C("cm-uds", "- Doing a `POST` on an account with an active `listenKey` will return the currently active")),
        note="C-14 (never DELETE) rests on the PER_ACCOUNT reading; the switch makes both readings testable.")
    row("WF-STR-05", "STR", "BOTH", "Private stream URLs: USD-M wss://fstream.binance.com/private/ws/<listenKey>; COIN-M wss://dstream.binance.com/ws/<listenKey>",
        bx=("BX-ENV-03",), request=None, state={},
        expect={"FAPI": "wss://fstream.binance.com/private/ws/$LK", "DAPI": "wss://dstream.binance.com/ws/$LK"},
        plan=(P("USD-M: POST /fapi/v1/listenKey, then wss://fstream.binance.com/private/ws/<listenKey>"),
              P("COIN-M: POST /dapi/v1/listenKey, then wss://dstream.binance.com/ws/<listenKey>")),
        doc=(C("um-uds", "  - Base Url: **wss://fstream.binance.com/private**"), C("cm-uds", "  - Base Url: **wss://dstream.binance.com**")))
    row("WF-STR-06", "STR", "BOTH", "DISCONNECT_24H: a user-data connection is closed at the 24-hour mark",
        bx=("BX-STR-02",), faults=["DISCONNECT_24H"], request=None, state={"connection_age": "24 h"},
        expect={"socket": "closed by the server", "events_lost": "none if the client rotated before (make-before-break)"},
        plan=(P("24 h disconnect;"), P("Make-before-break rotation at stream.rotate_after_h.")),
        doc=(C("um-uds", "- A single connection is only valid for 24 hours; expect to be disconnected at the 24 hour mark"),
             C("cm-uds", "- A single connection is only valid for 24 hours; expect to be disconnected at the 24 hour mark")))
    row("WF-STR-07", "STR", "FAPI", "The server pings every 3 minutes; silence is judged on ping/pong frames, not on data events",
        bx=("BX-RL-06",), request=None, state={"account": "no activity for 2 hours"},
        expect={"frames": "ping every 180 s", "data_events": 0},
        status=UNV, why="BX-RL-06 documents the 3-minute ping for market streams and the WebSocket API; the user-stream pages do not state it",
        plan=(P("A user stream can be silent for hours with no activity, so silence is judged on ping/pong frames"),),
        doc=(S("S15", "BX-RL-06"),),
        dapi_half=half("the COIN-M user-stream page states no ping cadence either; the fake pings dstream on the same cadence"))
    row("WF-STR-08", "STR", "BOTH", "Events of one type on one connection are strictly ordered by T and E; there is no sequence number and no replay",
        bx=("BX-STR-03", "BX-STR-04"), request=None, state={},
        expect={"within_type": "strictly increasing T and E", "across_types": "no ordering guarantee (use E)",
                "sequence_field": None, "replay_after_gap": None},
        plan=(P("the events with DOC field lists, ordered within a type only, with no sequence number;"),),
        doc=(C("um-uds", "  - For the same user on a single Websocket connection, messages of the **same event type** (e.g.,"),
             C("cm-uds", "  - For the same user on a single Websocket connection, messages of the **same event type** (e.g.,")),
        note="BX-STR-04: the models have no sequence field (V); the full schema pages did not render (RV).")
    row("WF-STR-09", "STR", "BOTH", "ORDER_TRADE_UPDATE execution types and order statuses",
        bx=("BX-LIF-01", "BX-LIF-02", "BX-LIF-03"), request=None, state={},
        expect={"x": ["NEW", "CANCELED", "CALCULATED", "EXPIRED", "TRADE", "AMENDMENT"],
                "X": ["NEW", "PARTIALLY_FILLED", "FILLED", "CANCELED", "EXPIRED", "EXPIRED_IN_MATCH"],
                "o_keys": ["s", "c", "S", "o", "f", "q", "p", "ap", "sp", "x", "X", "i", "l", "z", "L", "n", "N", "T", "t",
                           "b", "a", "m", "R", "wt", "ot", "ps", "cp", "rp", "pP", "V", "pm", "gtd", "er", "M"],
                "unknown_value_rule": "the fake can emit an unknown enum value on demand (RC-FT28)"},
        plan=(P("the events with DOC field lists"), P("The parsers tolerate unknown and new fields (st, ps, M, ia, S, er).")),
        doc=(C("um-uds", "**Execution Type**"), C("um-uds", "**Order Status**"),
             C("cm-uds", "**Execution Type**"), C("cm-uds", "**Order Status**")),
        note="The x and X lists are the same on both pages. The o_keys list is from BX-LIF-03 and the USD-M connector; keys beyond it may appear and must be tolerated, and the COIN-M order-type list differs (MARKET, LIMIT, STOP, TAKE_PROFIT, LIQUIDATION).")
    row("WF-STR-10", "STR", "BOTH", "Expiry reasons er: 0-9 on USD-M; COIN-M adds 10 (FOK) and 11 (post-only)",
        bx=("BX-LIF-06",), request=None, state={},
        expect={"FAPI": list(range(0, 10)), "DAPI": list(range(0, 12))},
        plan=(P("O14 | ACKED, PARTIALLY_FILLED | S X=EXPIRED er 1/3 (STP)"),),
        doc=(C("um-uds", "- `9`: Market order could not be filled completely, remaining quantity is canceled"),
             C("cm-uds", "- `11`: Order has been canceled, as it's failed Post-only check.")))
    row("WF-STR-11", "STR", "BOTH", "ACCOUNT_UPDATE reasons m; USD-M pushes only changed positions, COIN-M pushes all symbols",
        bx=("BX-SEC-08", "BX-STR-06"), request=None, state={},
        expect={"FAPI_m": ["DEPOSIT", "WITHDRAW", "ORDER", "FUNDING_FEE", "WITHDRAW_REJECT", "ADJUSTMENT", "INSURANCE_CLEAR",
                           "ADMIN_DEPOSIT", "ADMIN_WITHDRAW", "MARGIN_TRANSFER", "MARGIN_TYPE_CHANGE", "ASSET_TRANSFER",
                           "OPTIONS_PREMIUM_FEE", "OPTIONS_SETTLE_PROFIT", "AUTO_EXCHANGE", "COIN_SWAP_DEPOSIT", "COIN_SWAP_WITHDRAW"],
                "DAPI_m": ["DEPOSIT", "WITHDRAW", "ORDER", "FUNDING_FEE", "ADJUSTMENT", "INSURANCE_CLEAR", "ADMIN_DEPOSIT",
                           "ADMIN_WITHDRAW", "MARGIN_TRANSFER", "MARGIN_TYPE_CHANGE", "ASSET_TRANSFER", "COIN_SWAP_DEPOSIT",
                           "COIN_SWAP_WITHDRAW"],
                "positions": {"FAPI": "only changed positions", "DAPI": "all symbols"},
                "no_push_for": "unfilled or cancelled orders"},
        plan=(P("ACCOUNT_UPDATE m in {WITHDRAW, ADMIN_WITHDRAW, MARGIN_TYPE_CHANGE, ASSET_TRANSFER, DEPOSIT, AUTO_EXCHANGE, INSURANCE_CLEAR, ADJUSTMENT}"),),
        doc=(C("um-uds", "  - \"position\" in `ACCOUNT_UPDATE`: Only symbols of changed positions will be pushed."),
             C("cm-uds", "  - \"position\" in `ACCOUNT_UPDATE`: All symbols will be pushed.")),
        note="L-H in the plan names AUTO_EXCHANGE, which the COIN-M list lacks; COIN-M has no WITHDRAW_REJECT either.")
    row("WF-STR-12", "STR", "FAPI", "Funding on USD-M: crossed position pushes B (funding asset) and the symbol without P; isolated pushes B plus that P",
        bx=("BX-STR-06", "BX-FND-04"), request=None, state={"funding_time": "reached", "position": "isolated $QTY"},
        expect={"events": [{"e": "ACCOUNT_UPDATE", "a": {"m": "FUNDING_FEE", "B": "funding asset only", "P": "that isolated position only", "S": UM_SYM}}]},
        plan=(P("Funding: at the funding time, -position notional x rate, as ACCOUNT_UPDATE m = FUNDING_FEE."),),
        doc=(C("um-uds", "  - When \"FUNDING FEE\" occurs in an **isolated position**, `ACCOUNT_UPDATE` will be pushed with the"),
             C("chg", "## 2026-08-07")),
        note="a.S (symbol on funding events) since 2026-08-07 (BX-STR-06).")
    row("WF-STR-13", "STR", "FAPI", "ALGO_UPDATE carries caid, aid, X, ai, ap, aq, tp, wt, cp, R, rm, ia (USD-M only)",
        bx=("BX-ALG-09",), request=None, state={},
        expect={"o_keys": ["caid", "aid", "at", "o", "s", "S", "ps", "f", "q", "X", "ai", "ap", "aq", "act", "tp", "p", "V", "wt",
                           "pm", "cp", "pP", "R", "tt", "gtd", "rm", "ia"]},
        plan=(P("S = user-data event (ORDER_TRADE_UPDATE, ALGO_UPDATE; TRADE_LITE is a wake-up hint only)"),),
        doc=(C("um-uds", "When new algo order created, order status changed will push such event. Event type is `ALGO_UPDATE`."),))
    row("WF-STR-14", "STR", "BOTH", "ACCOUNT_CONFIG_UPDATE: ac {s, l} on a leverage change (both); ai {j} on an asset-mode change (USD-M only)",
        bx=("BX-ACC-04",), request=None, state={},
        expect={"leverage_change": {"e": "ACCOUNT_CONFIG_UPDATE", "ac": {"s": "$SYM", "l": "$LEV"}},
                "asset_mode_change": {"venue": "FAPI only: the COIN-M page documents only ac (leverage)",
                                      "event": {"e": "ACCOUNT_CONFIG_UPDATE", "ai": {"j": "$BOOL"}}}},
        plan=(P("L-H | MARGIN_CALL, ACCOUNT_CONFIG_UPDATE"),),
        doc=(C("um-uds", "## Event: Account Configuration Update (previous Leverage Update)"),
             C("cm-uds", "## Event: Account Configuration Update (Leverage Update)")))
    row("WF-STR-15", "STR", "FAPI", "TRADE_LITE carries only TRADE executions without cumulative fields (a hint; absent on COIN-M)",
        bx=("BX-LIF-09",), request=None, state={},
        expect={"keys": ["E", "T", "s", "q", "p", "m", "c", "S", "L", "l", "t", "i"], "absent_keys": ["z", "ap", "X"]},
        plan=(P("TRADE_LITE is a wake-up hint only"),), doc=(C("um-uds", "## Event: Trade Lite"),))
    row("WF-STR-16", "STR", "BOTH", "MARGIN_CALL is guidance only; the position may already be liquidated when it arrives",
        bx=("BX-STR-05",), request=None, state={},
        expect={"events": [{"e": "MARGIN_CALL"}], "rule": "never an instruction; QUICK run"},
        plan=(P("L-H | MARGIN_CALL, ACCOUNT_CONFIG_UPDATE"),),
        doc=(C("um-uds", "## Event: Margin Call"), C("cm-uds", "## Event: Margin Call")))
    row("WF-STR-17", "STR", "BOTH", "LIQUIDATE: our position is closed by an order with c 'autoclose-...' and X NEW; the symbol's open orders end first in the LIQUIDATION_CANCEL_FORM",
        bx=("BX-LIF-07", "BX-STR-08"), faults=["LIQUIDATE"], request=None,
        switch=[{"name": "LIQUIDATION_CANCEL_FORM", "value": "EXPIRED_ER5"}, {"name": "LIQUIDATION_CANCEL_FORM", "value": "CANCELED"}],
        state={"position_amt": "$QTY", "isolated": True, "open_orders": [{"clientOrderId": "$CID_TP"}]},
        expect={"by_switch": {"EXPIRED_ER5": {"first_event": {"e": "ORDER_TRADE_UPDATE", "o": {"c": "$CID_TP", "x": "EXPIRED", "X": "EXPIRED", "er": 5}}},
                              "CANCELED": {"first_event": {"e": "ORDER_TRADE_UPDATE", "o": {"c": "$CID_TP", "x": "CANCELED", "X": "CANCELED"}}}},
                "events": [{"e": "ORDER_TRADE_UPDATE", "o": {"c": "$CID_TP", "X": "$SWITCH (first_event)"}},
                           {"e": "ORDER_TRADE_UPDATE", "o": {"c": "autoclose-$N", "X": "NEW", "o": "LIQUIDATION"}},
                           {"e": "ORDER_TRADE_UPDATE", "o": {"c": "autoclose-$N", "x": "CALCULATED", "X": "FILLED"}},
                           {"e": "ACCOUNT_UPDATE", "a": {"m": "ORDER"}}],
                "later_reads": {"GET /fapi/v1/forceOrders": {"autoCloseType": "LIQUIDATION"}}},
        status=UNV, why="the autoclose- marker and er 5 'expired when the account was liquidated' are DOC on both pages, but whether the liquidation's cancel of the open orders shows as EXPIRED er 5 or as CANCELED is not",
        plan=(P("\"autoclose-\" means liquidation;"), P("autoclose- and adl_autoclose;")),
        doc=(C("um-uds", "  - `c` shows as \"autoclose-XXX\", `X` shows as \"NEW\""), C("notes", "Liquidation FAQ: cancel all open orders"),
             C("um-uds", "- `5`: Order has expired when the account was liquidated"),
             C("cm-uds", "  - `c` shows as \"autoclose-XXX\", `X` shows as \"NEW\""),
             C("cm-uds", "- `5`: Order has expired when the account was liquidated")),
        note="The later_reads path is the USD-M forceOrders (WF-RD-12); on COIN-M forceOrders is a /dapi half that is UNVERIFIED.")
    row("WF-STR-18", "STR", "BOTH", "ADL: our position is reduced by an order with c 'adl_autoclose' and X NEW",
        bx=("BX-LIF-07",), faults=["ADL"], request=None, state={"position_amt": "$QTY"},
        expect={"events": [{"e": "ORDER_TRADE_UPDATE", "o": {"c": "adl_autoclose", "X": "NEW"}},
                           {"e": "ORDER_TRADE_UPDATE", "o": {"c": "adl_autoclose", "x": "TRADE"}}],
                "later_reads": {"GET /fapi/v1/forceOrders": {"autoCloseType": "ADL"}}},
        plan=(P("\"adl_autoclose\" means ADL;"),),
        doc=(C("um-uds", "  - `c` shows as \"adl_autoclose\", `X` shows as \"NEW\""), C("cm-uds", "  - `c` shows as \"adl_autoclose\", `X` shows as \"NEW\"")))
    row("WF-STR-19", "STR", "FAPI", "Delivery or delist settlement closes positions; the 'settlement_autoclose-' prefix and the fate of open orders follow switches",
        dapi_half=half("COIN-M quarterly symbols exist (LIVE: 5 CQ, 5 NQ), but no COIN-M page states the settlement marker or the fate of open orders either",
                       doc=[C("notes", "30 symbols (20 PERP, 5 CQ, 5 NQ)", dapi=True)]),
        request=None,
        switch=[{"name": "DELIVERY_CANCELS_OPEN_ORDERS", "value": "TRUE"}, {"name": "DELIVERY_CANCELS_OPEN_ORDERS", "value": "FALSE"}],
        state={"symbol": "BTCUSDT_261225", "status_path": ["TRADING", "PRE_DELIVERING", "DELIVERING", "DELIVERED"],
               "position_amt": "$QTY", "open_orders": [{"clientOrderId": "$CID_TP"}]},
        expect={"events": [{"e": "ORDER_TRADE_UPDATE", "o": {"c": "settlement_autoclose-$N (fake default)"}}],
                "by_switch": {"TRUE": {"open_orders_after": []}, "FALSE": {"open_orders_after": ["$CID_TP"]}},
                "client_fallback": "classify by symbol status DELIVERING/DELIVERED plus flat"},
        status=UNV, why="the prefix is DOC only on a legacy Portfolio-Margin page; whether delivery cancels open orders is not documented (U-BN-11)",
        verify_by="P5-P1 (settlement prefix; delivery cancels)",
        plan=(P("\"settlement_autoclose-\" means delivery or delist settlement"), P("DELIVERY_CANCELS_OPEN_ORDERS")),
        doc=(C("notes", "c prefixes autoclose- / adl_autoclose / settlement_autoclose- (legacy event page)."),
             C("notes", "Delivery FAQ: last Friday of quarter 08:00 UTC")))
    row("WF-STR-20", "STR", "BOTH", "FOREIGN_ORDER: orders placed by the user's web or phone client on the same account appear on the same stream and reads",
        bx=("BX-STR-08",), faults=["FOREIGN_ORDER", "FOREIGN_POSITION"], request=None,
        state={"foreign": [{"clientOrderId": "$CID_FOREIGN", "symbol": UM_SYM}]},
        expect={"events": [{"e": "ORDER_TRADE_UPDATE", "o": {"c": "$CID_FOREIGN", "X": "NEW"}}],
                "later_reads": {"GET /fapi/v1/openOrders": {"present": "$CID_FOREIGN"}}},
        status=UNV, why="BX-STR-08: the push rule is DOC; foreign-order visibility on the stream is derived",
        plan=(P("foreign orders;"), P("N11: foreign orders and positions are never cancelled, closed or protected.")),
        doc=(C("um-uds", "When new order created, order status changed will push such event. Event type is"),
             C("cm-uds", "When new order created, modified, order status changed will push such event. Event type is")))
    row("WF-STR-21", "STR", "FAPI", "Whether the stream commission n is per fill or cumulative follows N_COMMISSION_SEMANTICS",
        dapi_half=half("as the row: no COIN-M page says whether n is per fill or cumulative; the fake applies the same switch on dstream"),
        bx=("BX-LIF-03",), request=None,
        switch=[{"name": "N_COMMISSION_SEMANTICS", "value": "PER_FILL"}, {"name": "N_COMMISSION_SEMANTICS", "value": "CUMULATIVE"}],
        state={"fills": "2 fills of one order, commissions c1 and c2"},
        expect={"by_switch": {"PER_FILL": {"n": ["c1", "c2"]}, "CUMULATIVE": {"n": ["c1", "c1 + c2"]}},
                "rule": "userTrades commission is final (D10)"},
        status=UNV, why="BX-LIF-03: 'Commission' without saying per fill or cumulative",
        verify_by="BX-PROBE-13 (not runnable); P5 section 17",
        plan=(P("N_COMMISSION_SEMANTICS"), P("stream commission is provisional, userTrades commission is final")),
        doc=(S("S17", "BX-LIF-03"),))

    # =========================================================================================
    # ACC / SYM: account and symbol restrictions
    # =========================================================================================
    row("WF-ACC-01", "ACC", "BOTH", "ACCOUNT_EVENT: a WITHDRAW or ADMIN_WITHDRAW reason changes the wallet balance on the stream",
        bx=("BX-SEC-08",), faults=["ACCOUNT_EVENT"], request=None, state={"wallet": "1000 USDT"},
        cases=[{"m": "WITHDRAW"}, {"m": "ADMIN_WITHDRAW"}, {"m": "ASSET_TRANSFER"}, {"m": "FUNDING_FEE"}],
        expect={"events": [{"e": "ACCOUNT_UPDATE", "a": {"m": "$CASE", "B": [{"a": "USDT", "wb": "changed", "bc": "the change"}]}}]},
        plan=(P("WITHDRAW / ADMIN_WITHDRAW: HALTED + NTC.WITHDRAWAL_PERMISSION_DETECTED + LiveAuthorization void."),),
        doc=(C("um-uds", "- The field \"m\" represents the reason type for the event and may shows the following possible types:"),
             C("cm-uds", "- The field \"m\" represents the reason type for the event and may shows the following possible types:")))
    row("WF-ACC-02", "ACC", "FAPI", "Account-level refusals on USD-M: -4087 reduce-only only, -4088 no place-order permission, -4189 account reduce-only, -4109 inactive, -2023 in liquidation, -4192 cooling-off",
        bx=("BX-ACC-10", "BX-ORD-06"), request=entry,
        cases=[{"code": c} for c in (-4087, -4088, -4189, -4109, -2023, -4192)],
        state={"account_restriction": "per case"}, expect={"http": 400, "code": "per case", "log": {"executed": False},
                                                           "reduce_only": "accepted under -4087 and -4189"},
        err=tuple(("um-err", c) for c in (-4087, -4088, -4189, -4109, -2023, -4192)),
        plan=(P("ACCOUNT_RESTRICTED: -4087, -4088, -4109, -4189, -4192, -4402, -4403, -2023;"),), doc=(S("S12", "BX-ACC-10"),))
    row("WF-ACC-03", "ACC", "DAPI", "Account-level refusals on COIN-M use other numbers: -4089 reduce-only only, -4090 no place-order permission, -4189, -2023, -4192",
        request=req("POST", "/dapi/v1/order", symbol=CM_SYM, side="BUY", type="LIMIT", timeInForce="IOC", quantity="$CONTRACTS",
                    price="$PRICE_CROSS", newClientOrderId="$CID_A"),
        cases=[{"code": c} for c in (-4089, -4090, -4189, -2023, -4192)],
        state={"account_restriction": "per case"}, expect={"http": 400, "code": "per case", "log": {"executed": False}},
        err=tuple(("cm-err", c) for c in (-4089, -4090, -4189, -2023, -4192)),
        plan=(P("ACCOUNT_RESTRICTED: -4087, -4088, -4109, -4189, -4192, -4402, -4403, -2023;"),),
        note="On COIN-M -4087 is INVALID_PAIR and -4088 is INVALID_TIME_INTERVAL; plan 5.6 maps -4087/-4088 to ACCOUNT_RESTRICTED (USD-M meaning) and does not list -4089/-4090.")
    row("WF-ACC-04", "ACC", "BOTH", "Insufficient margin answers -2019; insufficient balance -2018",
        request=entry, cases=[{"code": -2019}, {"code": -2018}], state={"available_balance": "below the initial margin"},
        expect={"http": 400, "code": "per case", "log": {"executed": False}},
        err=(("um-err", -2019), ("um-err", -2018), ("cm-err", -2019), ("cm-err", -2018)),
        plan=(P("REJECTED_MARGIN: -2018, -2019;"),), doc=(S("S2", "BX-FLT-03"),))
    row("WF-SYM-01", "SYM", "FAPI", "SYMBOL_RESTRICT: -4105 reduce-only, -4106 buy only reduce-only, -4107 sell only reduce-only; reduce-only orders still pass",
        bx=("BX-ORD-06",), faults=["SYMBOL_RESTRICT"], request=entry,
        cases=[{"code": -4105}, {"code": -4106, "side": "BUY"}, {"code": -4107, "side": "SELL"}],
        state={"symbol_restriction": "per case"}, expect={"http": 400, "code": "per case", "log": {"executed": False},
                                                          "reduce_only_variant": {"http": 200}},
        err=tuple(("um-err", c) for c in (-4105, -4106, -4107)),
        plan=(P("SYMBOL_RESTRICTED: -4105..-4107, -4400, -4401, -4140, -4141;"),), doc=(S("S11", "BX-ORD-06"),))
    row("WF-SYM-02", "SYM", "DAPI", "COIN-M symbol reduce-only restriction codes are not on the COIN-M error page",
        request=req("POST", "/dapi/v1/order", symbol=CM_SYM, side="BUY", type="LIMIT", timeInForce="IOC", quantity="$CONTRACTS",
                    price="$PRICE_CROSS", newClientOrderId="$CID_A"),
        faults=["SYMBOL_RESTRICT"], state={"symbol_restriction": "reduce-only"},
        expect={"http": 400, "code": -4105, "log": {"executed": False}}, err=(("cm-err", -4105),),
        status=UNV, why="the COIN-M error page lists none of -4105..-4107, -4400, -4401; the fake reuses the USD-M codes",
        plan=(P("SYMBOL_RESTRICTED: -4105..-4107, -4400, -4401, -4140, -4141;"),),
        doc=(C("cm-err", "### -4104 INVALID_CONTRACT_TYPE"),))
    row("WF-SYM-03", "SYM", "FAPI", "Quantitative and large-position rules: -4400 / -4401 allow only reduce-only orders",
        bx=("BX-ORD-06", "BX-ACC-10"), faults=["SYMBOL_RESTRICT"], request=entry,
        cases=[{"code": -4400}, {"code": -4401}], state={"rule": "per case"},
        expect={"http": 400, "code": "per case", "log": {"executed": False}, "reduce_only_variant": {"http": 200}},
        err=(("um-err", -4400), ("um-err", -4401)),
        plan=(P("SYMBOL_RESTRICTED: -4105..-4107, -4400, -4401, -4140, -4141;"),), doc=(C("notes", "Quant rules FAQ: UFR/GCR/IFER/DR, 10-min cycles, -4400 reduce-only lock."),))
    row("WF-SYM-04", "SYM", "FAPI", "Symbol status: opening refused with -4140 when not TRADING; -4141 when the symbol is closed",
        bx=("BX-FLT-04",), request=entry,
        cases=[{"status": "PRE_DELIVERING / SETTLING", "code": -4140}, {"status": "CLOSE", "code": -4141}],
        state={"symbol_status": "per case"}, expect={"http": 400, "code": "per case", "log": {"executed": False}},
        err=(("um-err", -4140), ("um-err", -4141)),
        plan=(P("SYMBOL_RESTRICTED: -4105..-4107, -4400, -4401, -4140, -4141;"),), doc=(C("um-def", "**Contract status (contractStatus, status):**"),))
    row("WF-SYM-05", "SYM", "FAPI", "TRADING_CANCEL_ONLY or TRADING_HALT: new orders refused, cancels accepted",
        bx=("BX-FLT-04", "BX-DC-16"), request=entry, state={"symbol_status": "TRADING_CANCEL_ONLY"},
        expect={"new_order": {"http": 400, "code": "UNVERIFIED (fake: -4140)"}, "cancel": {"http": 200}},
        status=UNV, why="the refusal code for a new order in TRADING_CANCEL_ONLY / TRADING_HALT is not documented",
        plan=(P("D12 | apiTradingStatus isLocked or reduce-only indicators"),), doc=(C("um-def", "- TRADING_CANCEL_ONLY"),),
        dapi_half=half("-4140 is not on the COIN-M error page and the COIN-M contract-status list was not captured"))
    row("WF-SYM-06", "SYM", "FAPI", "Compliance refusals -4402 (black-listed symbol) and -4403 (leverage compliance)",
        request=entry, cases=[{"code": -4402}, {"code": -4403, "endpoint": "POST /fapi/v1/leverage"}],
        state={"compliance": "per case"}, expect={"http": 400, "code": "per case", "log": {"executed": False}},
        err=(("um-err", -4402), ("um-err", -4403)),
        plan=(P("ACCOUNT_RESTRICTED: -4087, -4088, -4109, -4189, -4192, -4402, -4403, -2023;"),), doc=(S("S2", "BX-ACC-04"),))
    row("WF-SYM-07", "SYM", "BOTH", "Delisting cancels open orders with er = 7",
        bx=("BX-LIF-06", "BX-FLT-04"), request=None, state={"symbol": "delisted", "open_orders": [{"clientOrderId": "$CID_A"}]},
        expect={"events": [{"e": "ORDER_TRADE_UPDATE", "o": {"c": "$CID_A", "X": "CANCELED or EXPIRED", "er": 7}}]},
        plan=(P("7 (delisted)"),), doc=(C("um-uds", "- `7`: Order has been canceled as the symbol is delisted"),
                                        C("cm-uds", "- `7`: Order has been canceled as the symbol is delisted")))
    row("WF-SYM-08", "SYM", "FAPI", "Quarterly delivery: last Friday of the quarter 08:00 UTC; reduce-only 10 minutes before; status path to DELIVERED",
        dapi_half=half("COIN-M quarterly symbols exist (LIVE: 5 CQ, 5 NQ), but their delivery time, reduce-only window and status path were not read",
                       doc=[C("notes", "30 symbols (20 PERP, 5 CQ, 5 NQ)", dapi=True)]),
        request=None, state={"symbol": "BTCUSDT_261225", "deliveryDate": "1798185600000"},
        expect={"status_path": ["TRADING", "PRE_DELIVERING", "DELIVERING", "DELIVERED"], "reduce_only_from": "deliveryDate - 10 min"},
        status=LIVE,
        plan=(P("D15 | quarterly delivery"),),
        doc=(C("notes", "Delivery FAQ: last Friday of quarter 08:00 UTC"), C("notes", "CURRENT_QUARTER 2 (BTCUSDT_261225")),
        note="The FAQ text is a support page read by the investigator; the delivery date is LIVE exchangeInfo.")

    # =========================================================================================
    # FBD: paths that must never be used (the fake records them)
    # =========================================================================================
    row("WF-FBD-01", "FBD", "SPOT", "Any /sapi write, transfer or withdraw answers 405 in the fake and is recorded", basis="FAKE_RULE",
        bx=("BX-SEC-05",),
        request=req("POST", "/sapi/v1/asset/transfer", type="UMFUTURE_MAIN", asset="USDT", amount="1"),
        cases=[{"path": "POST /sapi/v1/asset/transfer"}, {"path": "POST /sapi/v1/capital/withdraw/apply"},
               {"path": "POST /sapi/v1/futures/transfer"}, {"path": "any POST/PUT/DELETE under /sapi"}],
        state={}, expect={"http": 405, "log": {"recorded": True, "executed": False}},
        plan=(P("any /sapi write, transfer or withdraw answers 405 and is recorded."),
              P("tests/security/test_no_withdraw_path.py: zero /sapi, transfer or withdraw paths in src strings")),
        doc=(S("S18", "BX-SEC-05"),),
        note="405 is the fake's guard answer, not Binance's: the real exchange would act on these paths.")
    row("WF-FBD-02", "FBD", "BOTH", "Refused-by-name futures paths are recorded by the fake (proposed answer 405) so a campaign log can prove they were never used",
        basis="FAKE_RULE",
        bx=("BX-CXL-02", "BX-CXL-03", "BX-CXL-06", "BX-ORD-10", "BX-ORD-11", "BX-ACC-09"),
        request=None,
        cases=[{"path": p} for p in ("POST /fapi/v1/batchOrders", "PUT /fapi/v1/batchOrders", "DELETE /fapi/v1/batchOrders",
                                     "DELETE /fapi/v1/allOpenOrders", "DELETE /fapi/v1/algoOpenOrders",
                                     "POST /fapi/v1/countdownCancelAll", "POST /fapi/v1/positionSide/dual",
                                     "POST /fapi/v1/multiAssetsMargin", "POST /fapi/v1/positionMargin",
                                     "DELETE /fapi/v1/listenKey", "POST /fapi/v1/order/test", "POST /fapi/v1/stock/contract",
                                     "the /dapi/v1 twins")],
        state={}, expect={"http": 405, "log": {"recorded": True, "executed": False}},
        plan=(P("Refused by name (never in any table): batchOrders (POST, PUT, DELETE), allOpenOrders, algoOpenOrders"),
              P("_STREAM_WRITE_NAME already catches cancelAllOpenOrders, allOpenOrders, countdownCancelAll, newOrder and batchOrders.")),
        doc=(C("chg", "`POST /fapi/v1/stock/contract`: sign TradFi-Perps agreement contract"),),
        note="Proposal: the plan states the 405 answer only for /sapi writes (E6); extending it to these paths makes RC-U01 and test_write_path_confinement assertable on every campaign log.")
    row("WF-FBD-03", "FBD", "BOTH", "The WebSocket API order hosts (ws-fapi, ws-dapi) are not modelled; a connection attempt is recorded and refused",
        bx=("BX-ENV-06",), request={"method": "WS", "path": "wss://ws-fapi.binance.com/ws-fapi/v1", "params": {}},
        state={}, expect={"connect": "refused", "log": {"recorded": True}},
        plan=(P("the WebSocket API order host (ws-fapi, ws-dapi) is not used."),),
        doc=(S("S14", "BX-ENV-06"), C("notes", "COIN-M WS API wss://ws-dapi.binance.com/ws-dapi/v1 from 2025-02-25.", dapi=True)),
        basis="FAKE_RULE")

    # =========================================================================================
    # CM: COIN-M specifics not covered above
    # =========================================================================================
    row("WF-CM-01", "CM", "DAPI", "COIN-M quantities are integer contracts (BTCUSD contractSize 100 USD)",
        request=req("POST", "/dapi/v1/order", symbol=CM_SYM, side="BUY", type="LIMIT", timeInForce="IOC", quantity="1.5",
                    price="$PRICE_REST", newClientOrderId="$CID_A"),
        state={"contractSize": 100}, expect={"http": 400, "code": -1111, "log": {"executed": False}},
        err=(("cm-err", -1111),),
        status=UNV, why="the contract size and integer step are LIVE (dapi exchangeInfo); the refusal code of a fractional count is not documented (-1111 precision or -4023 step size; the fake uses -1111)",
        plan=(P("COIN-M: integer contracts (contractSize 100 BTCUSD, LIVE)"),),
        doc=(C("notes", "BTCUSD contractSize 100."),))
    row("WF-CM-02", "CM", "DAPI", "COIN-M place, modify and cancel responses carry no avgPrice and no cumBase",
        request=req("POST", "/dapi/v1/order", symbol=CM_SYM, side="BUY", type="LIMIT", timeInForce="IOC", quantity="$CONTRACTS",
                    price="$PRICE_CROSS", newClientOrderId="$CID_A", newOrderRespType="RESULT"),
        state={}, expect={"http": 200, "body_absent": ["avgPrice", "cumBase"]},
        plan=(P("Fill data from order queries or userTrades, never from the place response (DOC CM-UM C.1)."),),
        doc=(S("S9"), C("notes", "Order place/modify/cancel responses drop avgPrice, cumQuote/cumBase.")))
    row("WF-CM-03", "CM", "DAPI", "-1008 applies to POST /dapi/v1/order as on fapi: a non-reduce-only order is refused unexecuted (reduce-only exempt)",
        request=req("POST", "/dapi/v1/order", symbol=CM_SYM, side="BUY", type="LIMIT", timeInForce="IOC", quantity="$CONTRACTS",
                    price="$PRICE_CROSS", newClientOrderId="$CID_A"),
        faults=["REFUSE_NOT_EXECUTED"], state={"fault": "REFUSE_NOT_EXECUTED(kind=-1008)"},
        expect={"http": 503, "code": -1008, "log": {"executed": False}}, err=(("cm-err", -1008),),
        plan=(P("-1008 (reduce-only, closePosition and cancels are exempt)"),),
        doc=(C("cm-gi", "#### C. “Request throttled by system-level protection.", 74),))

    # ---------------------------------------------------------------------------------------------
    switches = [
        {"name": "COINM_CONDITIONAL_ROUTE", "origin": "PLAN", "values": ["ALGO", "ORDER"], "default": "ALGO",
         "unverified": "effective date of the /dapi/v1/order -4120 (U-BN-10, H-FV6)",
         "plan": [P("COINM_CONDITIONAL_ROUTE, CLOSEPOSITION_RULE, OPENORDERS_INCLUDES_ALGO")], "rows": []},
        {"name": "CLOSEPOSITION_RULE", "origin": "PLAN", "values": ["PAGES", "ERRORS"], "default": "PAGES",
         "unverified": "BX-ALG-06 (algo pages versus -4137/-4138)", "plan": [P("C-22 Stop cover")], "rows": []},
        {"name": "OPENORDERS_INCLUDES_ALGO", "origin": "PLAN", "values": ["FALSE", "TRUE"], "default": "FALSE",
         "unverified": "BX-ALG-11", "plan": [P("Whether openOrders includes algo orders")], "rows": []},
        {"name": "PARTIAL_MARKET_FINAL_STATUS", "origin": "PLAN", "values": ["EXPIRED", "CANCELED"], "default": "EXPIRED",
         "unverified": "BX-LIF-05", "plan": [P("The partial-MARKET final status")], "rows": []},
        {"name": "N_COMMISSION_SEMANTICS", "origin": "PLAN", "values": ["PER_FILL", "CUMULATIVE"], "default": "PER_FILL",
         "unverified": "BX-LIF-03", "plan": [P("whether the stream commission n is per fill or cumulative.")], "rows": []},
        {"name": "ALGO_TRIGGER_CLIENT_ID_FORM", "origin": "PLAN", "values": ["EXCHANGE_GENERATED", "CLIENT_ALGO_ID"],
         "default": "EXCHANGE_GENERATED", "unverified": "BX-ALG-10",
         "default_reason": "fail closed: the engine order must be linked by actualOrderId, never by a client id that may look FOREIGN",
         "plan": [P("The algo-trigger child clientOrderId form.")], "rows": []},
        {"name": "TWO_STOPS_COEXIST", "origin": "PLAN", "values": ["TRUE", "FALSE_CLOSEPOSITION", "FALSE_ALL"], "default": "TRUE",
         "params": {"uniqueness_code": "-4130 (third-party only; NOT on the official error page)"},
         "unverified": "BX-PROBE-06; si-design U8 (two questions: closePosition pairs, and a reduceOnly quantity stop next to a closePosition stop)",
         "default_reason": "same default as FakeKraken's switch of the same name (kr-design PLAN.md: 'default true')",
         "plan": [P("If two stops cannot coexist (UNVERIFIED BX-PROBE-06)")], "rows": []},
        {"name": "DELIVERY_CANCELS_OPEN_ORDERS", "origin": "PLAN", "values": ["TRUE", "FALSE"], "default": "FALSE",
         "unverified": "U-BN-11; plan D15", "default_reason": "no basis either way; campaigns run both",
         "plan": [P("whether delivery cancels them is UNVERIFIED")], "rows": []},
        {"name": "CM_FOK_GTX_FORM", "origin": "PROPOSED (plan rule: a switch for every RV or UNVERIFIED behaviour)",
         "values": ["EXPIRED_EVENT", "ERROR_CODE"], "default": "EXPIRED_EVENT",
         "unverified": "COIN-M error page lacks -5021/-5022; its er list has 10 and 11",
         "plan": [P("Switches for every RV or UNVERIFIED behaviour")], "rows": []},
        {"name": "REDUCE_ONLY_EXCESS", "origin": "PROPOSED", "values": ["CLIP_EXPIRE", "REJECT"], "default": "CLIP_EXPIRE",
         "unverified": "oversize reduce-only handling is undocumented", "plan": [P("reduceOnly never increases |position|;")], "rows": []},
        {"name": "STP_ON_TRIGGERED_ALGO", "origin": "PROPOSED", "values": ["APPLIES", "IGNORED"], "default": "APPLIES",
         "unverified": "C-21 / section 17", "plan": [P("Whether STP acts on a triggered algo order is UNVERIFIED.")], "rows": []},
        {"name": "CLOSEPOSITION_STOP_EXPIRES_AT_FLAT", "origin": "PROPOSED", "values": ["EXPIRES", "STAYS"], "default": "EXPIRES",
         "unverified": "BX-ALG-15 (GTE_GTC only in prose)", "plan": [P("A6 | ACKED | S X=EXPIRED | position flat")], "rows": []},
        {"name": "MARGINTYPE_COUNTS_ALGO", "origin": "PROPOSED", "values": ["TRUE", "FALSE"], "default": "TRUE",
         "unverified": "BX-ACC-03", "default_reason": "fail closed: the client empties both stores before a marginType write (E12)",
         "plan": [P("whether algo orders count for -4047 is UNVERIFIED")], "rows": []},
        {"name": "CROSS_SEGMENT_HISTORY", "origin": "PROPOSED", "values": ["BOTH", "SEGMENT_ONLY"], "default": "BOTH",
         "unverified": "change log 2026-08-05 without exact semantics",
         "plan": [P("Since 2026-08-05 forceOrders, allOrders and userTrades may return both UM and CM data")], "rows": []},
        {"name": "COINM_ALGO_UPDATE_STREAM", "origin": "PROPOSED", "values": ["NONE", "ALGO_UPDATE"], "default": "NONE",
         "unverified": "P5-P1: where COIN-M algo updates arrive", "plan": [P("no ALGO_UPDATE on dstream")], "rows": []},
        {"name": "LISTENKEY_SCOPE", "origin": "PROPOSED", "values": ["PER_ACCOUNT", "PER_KEY"], "default": "PER_ACCOUNT",
         "unverified": "P5-P1: one listenKey per account or per key",
         "plan": [P("whether there is one listenKey per account or per key.")], "rows": []},
        # RC-A01 names these RV behaviours; without a switch the fake would hard-code one reading
        {"name": "CLIENT_ID_REUSE_AFTER_TERMINAL", "origin": "PROPOSED (RC-A01 'client-id reuse (02)')",
         "values": ["ACCEPTED", "REFUSED"], "default": "ACCEPTED",
         "unverified": "BX-ORD-03 RV; BX-PROBE-02 (not runnable, RD-Q-29)",
         "default_reason": "ACCEPTED shows a resend bug as a second order on the request log (RC-U01); REFUSED exercises the -4116 STATE_CONFLICT path",
         "plan": [P("Hence rule N2: an id is sent at most once")], "rows": []},
        {"name": "REST_REJECTED_STATUS", "origin": "PROPOSED (RC-A01 'REST REJECTED (BX-LIF-01)')",
         "values": ["NEVER", "BODY_REJECTED"], "default": "NEVER",
         "unverified": "BX-LIF-01 (what a REST REJECTED order looks like is undocumented)",
         "default_reason": "NEVER keeps every refusal an error answer, as all DOC examples show; BODY_REJECTED tests the enum the REST page lists",
         "plan": [P("| O15 | any non-terminal | S/Q | unknown enum value")], "rows": []},
        {"name": "ALGO_TRIGGER_EVENT_ORDER", "origin": "PROPOSED (RC-A01 'trigger event order (10)')",
         "values": ["ORDER_FIRST", "ALGO_FIRST"], "default": "ORDER_FIRST",
         "unverified": "BX-ALG-10; BX-PROBE-10 (not runnable, RD-Q-29)",
         "default_reason": "fail closed: the engine order's event arrives before the ALGO_UPDATE that links it by ai",
         "plan": [P("A3 | ACKED | S X=TRIGGERING or TRIGGERED (ai = engine orderId)")], "rows": []},
        {"name": "AMBIGUOUS_CODE_EXECUTED", "origin": "PROPOSED (plan rule: a switch for every RV or UNVERIFIED behaviour)",
         "values": ["TRUE", "FALSE"], "default": "TRUE",
         "unverified": "whether -1016, -5028 (USD-M) or -4188 (COIN-M) exclude execution (C-10; BX-PROBE-16)",
         "default_reason": "the worst case for a duplicate: the order exists although the answer was an error (C-10 makes these codes INDETERMINATE)",
         "plan": [P("BX-PROBE-16 cannot prove that it means no order.")], "rows": []},
        {"name": "LIQUIDATION_CANCEL_FORM", "origin": "PROPOSED (plan rule: a switch for every RV or UNVERIFIED behaviour)",
         "values": ["EXPIRED_ER5", "CANCELED"], "default": "EXPIRED_ER5",
         "unverified": "the DOC lists er 5 but not whether a liquidation's cancel of open orders shows as EXPIRED er 5 or CANCELED",
         "default_reason": "er 5 is the documented liquidation reason",
         "plan": [P("O14 | ACKED, PARTIALLY_FILLED | S X=EXPIRED er 1/3 (STP)")], "rows": []},
    ]
    by_name = {s["name"]: s for s in switches}
    for r in rows:
        for sw in r.get("switch") or []:
            if r["id"] not in by_name.get(sw["name"], {"rows": [r["id"]]})["rows"]:
                by_name.setdefault(sw["name"], {"rows": []})["rows"].append(r["id"])

    faults = [
        {"name": "DROP_RESPONSE", "kinds": ["READ", "503_UNKNOWN", "-1006", "-1007", "408", "5XX_UNKNOWN", "-1016"],
         "executed": "yes (kind -1016: per switch AMBIGUOUS_CODE_EXECUTED, default yes)",
         "wire": "the fake executes the request, then answers with the kind (or resets the connection for READ)",
         "plan": [P("Fault plan: DROP_RESPONSE (READ fault, 503 Unknown, -1006, -1007, 408)")], "rc_9_1_name": "DROP_RESPONSE / HTTP_ERROR"},
        {"name": "REFUSE_NOT_EXECUTED", "kinds": ["503_UNAVAILABLE", "-1008", "-1001"], "executed": False,
         "wire": "the fake answers the kind without executing; -1008 is never applied to reduce-only, closePosition or cancel requests (DOC exemption)",
         "plan": [P("REFUSE_NOT_EXECUTED (503 Unavailable, -1008, -1001)")], "rc_9_1_name": "HTTP_ERROR"},
        {"name": "CONNECT_FAIL", "executed": False, "wire": "connection refused or TLS failure before any request byte",
         "plan": [P("CONNECT_FAIL, QUERY_LAG")], "rc_9_1_name": "NET_DOWN (part)"},
        {"name": "QUERY_LAG", "params": ["lag_ms", "scope (by id, list, trades)",
                                         "positions: LAG (default; positionRisk hides the fill too, the worst case for O17) | IMMEDIATE (RC-A12: unknown)"],
         "executed": True,
         "wire": "reads hide an executed order and its fills for lag_ms; the stream is unaffected. This is also RC-A01's '-2013 lag (03)': a fault with a per-scenario lag, not a switch",
         "plan": [P("CONNECT_FAIL, QUERY_LAG")], "rc_9_1_name": "QUERY_LAG"},
        {"name": "STREAM_DROP", "wire": "the private stream delivers nothing for the window (pings stop: silence)", "plan": [P("STREAM_DROP/DUP/REORDER/DELAY")],
         "rc_9_1_name": "STREAM_DROP"},
        {"name": "STREAM_DUP", "wire": "an event is delivered twice", "plan": [P("STREAM_DROP/DUP/REORDER/DELAY")], "rc_9_1_name": "STREAM_DUP"},
        {"name": "STREAM_REORDER", "wire": "events are delivered out of order (within and across types: a fault, beyond the DOC guarantee)",
         "plan": [P("STREAM_DROP/DUP/REORDER/DELAY")], "rc_9_1_name": "STREAM_REORDER"},
        {"name": "STREAM_DELAY", "wire": "events are delivered late", "plan": [P("STREAM_DROP/DUP/REORDER/DELAY")], "rc_9_1_name": "DELAY_RESPONSE (stream side)"},
        {"name": "LISTENKEY_EXPIRE", "wire": "the key expires (listenKeyExpired) and PUT answers -1125", "plan": [P("LISTENKEY_EXPIRE, DISCONNECT_24H")], "rc_9_1_name": None},
        {"name": "DISCONNECT_24H", "wire": "the server closes the private connection", "plan": [P("LISTENKEY_EXPIRE, DISCONNECT_24H")], "rc_9_1_name": None},
        {"name": "FILL_SCHEDULE", "wire": "fills by script (time, quantity, price) for an accepted order", "plan": [P("FILL_SCHEDULE, ALGO_FAULT")], "rc_9_1_name": "FILL_SCHEDULE"},
        {"name": "ALGO_FAULT", "kinds": ["REJECT_AT_TRIGGER", "STALL_TRIGGERING", "SILENT_REMOVE", "IMMEDIATE_TRIGGER_4142"],
         "wire": "per kind (rows WF-ALG-05, 10, 11, 12)", "plan": [P("FILL_SCHEDULE, ALGO_FAULT")], "rc_9_1_name": "ALGO_FAULT"},
        {"name": "FOREIGN_ORDER", "wire": "an order with a non-own client id on the account", "plan": [P("FOREIGN_ORDER/POSITION")], "rc_9_1_name": "FOREIGN_ORDER"},
        {"name": "FOREIGN_POSITION", "wire": "a position no journaled intent explains", "plan": [P("FOREIGN_ORDER/POSITION")], "rc_9_1_name": "FOREIGN_POSITION"},
        {"name": "EXTERNAL_CLOSE", "wire": "a position closed by a foreign order", "plan": [P("EXTERNAL_CLOSE, LIQUIDATE, ADL")], "rc_9_1_name": "EXTERNAL_CLOSE"},
        {"name": "LIQUIDATE", "wire": "row WF-STR-17", "plan": [P("EXTERNAL_CLOSE, LIQUIDATE, ADL")], "rc_9_1_name": "LIQUIDATE"},
        {"name": "ADL", "wire": "row WF-STR-18", "plan": [P("EXTERNAL_CLOSE, LIQUIDATE, ADL")], "rc_9_1_name": "ADL"},
        {"name": "ACCOUNT_EVENT", "wire": "row WF-ACC-01", "plan": [P("ACCOUNT_EVENT, CLOCK_SKEW")], "rc_9_1_name": "ACCOUNT_EVENT"},
        {"name": "CLOCK_SKEW", "params": ["offset_ms", "me_window_breach (-5028 on fapi, -4188 on dapi)"],
         "executed": "offset: no (-1021); me_window_breach: per switch AMBIGUOUS_CODE_EXECUTED, default yes",
         "wire": "rows WF-TIME-01, WF-ERR-11, WF-ERR-14, WF-RD-16",
         "plan": [P("ACCOUNT_EVENT, CLOCK_SKEW")], "rc_9_1_name": "CLOCK_SKEW"},
        {"name": "RATE_429", "wire": "row WF-RL-03", "plan": [P("RATE_429, BAN_418")], "rc_9_1_name": "HTTP_ERROR (429)"},
        {"name": "BAN_418", "wire": "row WF-RL-04", "plan": [P("RATE_429, BAN_418")], "rc_9_1_name": "HTTP_ERROR (418)"},
        {"name": "SYMBOL_RESTRICT", "wire": "rows WF-SYM-01..03", "plan": [P("SYMBOL_RESTRICT, PERMISSION_FLIP")], "rc_9_1_name": None},
        {"name": "PERMISSION_FLIP", "wire": "row WF-RD-17", "plan": [P("SYMBOL_RESTRICT, PERMISSION_FLIP")], "rc_9_1_name": None},
    ]

    tokens = {
        "$CID_A": "entS000123456789ABCDEFGHJKMNPQRS", "$CID_B": "entS010123456789ABCDEFGHJKMNPQRT",
        "$CID_STOP_A": "stpS000123456789ABCDEFGHJKMNPQRS", "$CID_STOP_B": "stpS010123456789ABCDEFGHJKMNPQRS",
        "$CID_CLOSE": "clsS000123456789ABCDEFGHJKMNPQRS", "$CID_TP": "tkpS000123456789ABCDEFGHJKMNPQRS",
        "$CID_FOREIGN": "web_8f3a91c2", "$CID_FOREIGN_ALGO": "app_algo_77", "$CID_LONG37": "x" * 37,
        "$NOW_MS": "the fake's serverTime in ms", "$SIG": "the signature the signer computes over the transmitted query",
        "$QTY": "a valid quantity (on stepSize, above minQty, notional above MIN_NOTIONAL)",
        "$CONTRACTS": "a valid integer COIN-M contract count",
        "$MARK": "the fake's mark price", "$TRIGGER": "a trigger on the loss side of the mark, short of liquidation",
        "$PRICE_REST": "a valid LIMIT price that does not cross the book", "$PRICE_REST_2": "another such price",
        "$PRICE_CROSS": "a valid LIMIT price that crosses the book", "$ACTIVATE": "a trailing activatePrice",
        "$ENGINE_ORDER_ID": "the orderId of the engine order a triggered algo creates", "$LK": "a listenKey",
        "$SWITCH": "the value of the row's switch", "$CASE": "the value of the row's case",
    }
    for t in ("$CID_A", "$CID_B", "$CID_STOP_A", "$CID_STOP_B", "$CID_CLOSE", "$CID_TP"):
        assert len(tokens[t]) == 32, t

    return {
        "meta": {
            "table": "FakeBinance wire_facts (P5 PLAN E6; tests/contract/venue/wire_facts.py and test_fake_fidelity.py)",
            "task": "P5-P2",
            "plan": h.PLAN,
            "shape": {
                "id": "stable row id WF-<GROUP>-NN",
                "venue": "FAPI (USD-M, /fapi), DAPI (COIN-M, /dapi), BOTH (the /dapi twin of the request answers the same; only with a COIN-M source citation unless basis is not EXCHANGE) or SPOT (the account-wide spot host, /sapi)",
                "basis": "EXCHANGE (a Binance behaviour), TRANSPORT_MODEL (the fake's wire fault model) or FAKE_RULE (the fake's own guard or invariant, not a Binance answer)",
                "dapi_half": "on a FAPI row: the fake also serves the row on the /dapi twin, but no COIN-M source states it ({status: UNVERIFIED, why, optional path, doc}); null otherwise",
                "bx": "BX rows of docs/research/binance.md with their V/RV status",
                "request": "{method, path, params}; params hold $TOKENS (see tokens); None for a pure event/stream fact",
                "state": "the fake's truth-model state before the request",
                "expect": "the answer: http, code, msg, body (subset), body_keys, body_absent, events, headers, log, later_reads; by_switch when a switch decides",
                "cases": "parametrisation of one fact (each case is one test id)",
                "switch": "the switch values the row is checked under (all of them, RC-A01)",
                "faults": "fault plan entries the row needs",
                "fact_status": "VERIFIED (official page), VERIFIED_LIVE (official API response measured 2026-10-15) or UNVERIFIED",
                "unverified": "why the fact is not proven (required when UNVERIFIED)",
                "verify_by": "what would prove it",
                "kills": "E6 meta-mutations (F-01..F-07) this row must kill",
                "plan": "P5 PLAN.md citations",
                "doc": "official source citations: S-id (sources.json) plus the capture line, or the BX row that read the page; dapi=true marks a joint-page line that is COIN-M evidence",
                "plan_5_6_class": "cross-reference only: the class P5 PLAN 5.6 (as written) gives the expected code; never an input to the fake",
            },
            "request_log_schema": {
                "fields": ["method", "path", "client_id", "phase (CONNECT, WRITE, READ, DONE)", "executed (bool)",
                           "canonical_params_sha256 (excludes timestamp, recvWindow, signature)", "venue", "recorded_forbidden (bool)"],
                "plan": [P("The request log records method, path, cid, phase reached, executed yes/no, and the canonical-params hash.")],
            },
            "tokens": tokens,
            "mutations": {
                "F-01": "a reused open cid is accepted", "F-02": "a reduceOnly order increases the position",
                "F-03": "QUERY_LAG is ignored", "F-04": "a 'Service Unavailable' request is executed", "F-05": "z decreases",
                "F-06": "a conditional type is accepted on /order", "F-07": "dapi weight is counted in a separate pool",
                "plan": [P("F-01: a reused open cid is accepted;")],
            },
        },
        "switches": switches,
        "faults": faults,
        "rows": rows,
    }
