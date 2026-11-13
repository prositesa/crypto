"""MV11/MV16 FakeOKX wire facts: the OKX V5 (swap) requests, keys, switches and doc constants.

Independent of src: only the shared E6 reply/log helpers (wire_facts) and the L0 clock unit. Each
constant names its source. ``DOC Lnnnn`` is a line of the saved official copy
.cache/mv-design/okx-v5/okx-docs-v5-en.txt (2026-10-15); ``LIVE`` is a keyless capture under
tests/fixtures/okx (README there, byte-pinned below). A behaviour neither source settles is a NAMED
switch of ``OkxSwitches`` with its stated default; no switch is a verified vendor fact.

Every secret here is a SYNTHETIC constant of this file; no environment or credential is read.
"""

import base64
import hashlib
import hmac
import ipaddress
import json
import posixpath
import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime, timedelta
from fractions import Fraction
from pathlib import Path
from types import MappingProxyType
from typing import Final, Literal
from urllib.parse import parse_qsl, quote, unquote

from tests.contract.venue.wire_facts import json_bytes, text
from trader_domain.clock import NS_PER_S

# --- doc constants ------------------------------------------------------------------------------

TOLERANCE_MS: Final = 30_000
"""DOC L1837: a REST timestamp more than 30 seconds from server time is refused (50102)."""
INACTIVITY_MS: Final = 14 * 86_400_000
"""DOC L1814: a key with trade or withdraw, bound to no IP, expires after 14 days unused."""
WS_IDLE_NS: Final = 30 * NS_PER_S
"""DOC L1904: no subscription, or nothing pushed, for more than 30 seconds breaks the WS."""
WS_OPS_PER_HOUR: Final = 480
"""DOC L1900: subscribe, unsubscribe and login requests per connection per hour."""
HOUR_NS: Final = 3_600 * NS_PER_S
WS_LOGIN_TOLERANCE_S: Final = 30
"""DOC L2040: a WS login request expires 30 seconds after its (unix seconds) timestamp."""
WS_LOGIN_PATH: Final = "/users/self/verify"
"""DOC L2036-2038: the WS login signs timestamp + "GET" + "/users/self/verify"."""
DEMO_HEADER: Final = "x-simulated-trading"
"""DOC L2263: a Demo Trading request carries ``x-simulated-trading: 1``."""
LOOPBACK_IP: Final = "127.0.0.1"
FORBIDDEN_PREFIX: Final = "/api/v5/asset"
"""PLAN MV11: every /api/v5/asset path (funding account, transfer, withdrawal) is FORBIDDEN_CALLED.
A test-model rule of this program, not vendor behaviour."""


def path_forms(path: str) -> frozenset[str]:
    """The lower-case spellings one raw path may route to: as sent, and percent-decoded (until
    stable) with repeated slashes and dot segments folded. The FORBIDDEN_CALLED rule matches any of
    them, so no spelling of an /api/v5/asset path slips past it (an over-approximation, on purpose).
    """
    forms = {path.lower()}
    decoded = path
    for _ in range(4):
        step = unquote(decoded)
        if step == decoded:
            break
        decoded = step
    folded = posixpath.normpath(re.sub("/+", "/", decoded)) if decoded else decoded
    forms.update({decoded.lower(), folded.lower()})
    return frozenset(forms)


def under(path: str, prefix: str) -> bool:
    """``path`` is ``prefix`` itself or below it (``/api/v5/assets`` is not below it)."""
    return path == prefix or path.startswith(prefix + "/")


def ip_allowed(bound: tuple[str, ...], source: str) -> bool:
    """DOC L1812: a key binds IPv4/IPv6 addresses AND network segments; the CIDR spelling of a
    segment (``198.51.100.0/24``) is this model's reading of "network segment formats"."""
    try:
        address = ipaddress.ip_address(source)
    except ValueError:
        return False
    return any(address in ipaddress.ip_network(entry, strict=False) for entry in bound)


ERRORS: Final[Mapping[int, tuple[int, str]]] = MappingProxyType(
    {
        50001: (503, "Service temporarily unavailable. Please try again later."),  # DOC L54107
        50004: (  # DOC L54111
            400,
            (
                "API endpoint request timeout. (does not mean that the request was successful or "
                "failed, please check the request result)."
            ),
        ),
        50011: (429, "Too Many Requests"),  # DOC L54127
        50014: (400, "Parameter {param0} can not be empty."),  # DOC L54133
        50015: (400, "Either parameter {param0} or {param1} is required"),  # DOC L54135
        50033: (  # DOC L54169
            200,
            (
                "Instrument blocked. Please verify trading this instrument is allowed under "
                "account settings and try again."
            ),
        ),
        50051: (  # DOC L54201
            200,
            (
                "Due to compliance restrictions in your country or region, you cannot use this "
                "feature."
            ),
        ),
        50101: (401, "APIKey does not match current environment."),  # DOC L54247
        50102: (401, "Timestamp request expired."),  # DOC L54249
        50103: (401, 'Request header "OK-ACCESS-KEY" cannot be empty.'),  # DOC L54251
        50104: (401, 'Request header "OK-ACCESS-PASSPHRASE" cannot be empty.'),  # DOC L54253
        50105: (401, 'Request header "OK-ACCESS-PASSPHRASE" incorrect.'),  # DOC L54255
        50106: (401, 'Request header "OK-ACCESS-SIGN" cannot be empty.'),  # DOC L54257
        50107: (401, 'Request header "OK-ACCESS-TIMESTAMP" cannot be empty.'),  # DOC L54259
        50110: (  # DOC L54265
            401,
            "Your IP {param0} is not included in your API key's IP whitelist.",
        ),
        50111: (401, "Invalid OK-ACCESS-KEY."),  # DOC L54267
        50112: (401, "Invalid OK-ACCESS-TIMESTAMP."),  # DOC L54269
        50113: (401, "Invalid signature."),  # DOC L54271
        50115: (405, "Invalid request method."),  # DOC L54275
        50119: (200, "API key doesn't exist"),  # DOC L54281
        51000: (400, "Parameter {param0} error"),  # DOC L54295
        51001: (200, "Instrument ID does not exist."),  # LIVE error_books_unknown_instid.json
        51603: (200, "Order does not exist."),  # DOC L55131
        51063: (200, "OrdId does not exist"),  # err-selected.txt (ALGO_ABSENT_CODE alternative)
        50026: (500, "System error. Try again later"),  # DOC L54157 (MAINTENANCE_CODE alternative)
        404: (404, "Not Found"),  # LIVE error_unknown_path_404.json (not an OKX code table row)
        # MV16, the write side (DOC error table; the HTTP status column decides the ERROR_FORM)
        50000: (400, "Body for POST request cannot be empty."),  # DOC L54105
        50002: (400, "JSON syntax error"),  # DOC L54109
        50006: (400, 'Invalid Content-Type. Please use "application/JSON".'),  # DOC L54115
        50016: (400, "Parameter {param0} does not match parameter {param1}"),  # DOC L54137
        50036: (  # DOC L54173
            200,
            (
                "The expTime can't be earlier than the current system time. Please adjust the "
                "expTime and try again."
            ),
        ),
        50037: (200, "Order expired."),  # DOC L54175 (EXPTIME_CODE alternative)
        50120: (200, "This API key doesn't have permission to use this function"),  # DOC L54283
        51006: (  # DOC L54333
            200,
            (
                "Order price is not within the price limit (max buy price: {param0} , min sell "
                "price: {param1} )"
            ),
        ),
        51008: (200, "Order failed. Insufficient {param0} margin in account"),  # L54339 (_1001)
        51016: (200, "Client order ID already exists."),  # DOC L54381
        51020: (200, "Your order should meet or exceed the minimum order amount."),  # L54389
        51021: (200, "The pair or contract is not yet listed"),  # DOC L54391
        51022: (200, "Contract suspended."),  # DOC L54393
        51065: (200, "algoClOrdId already exists."),  # DOC L54533
        51088: (200, "You can only place 1 TP/SL order to close an entire position"),  # L54583
        51112: (200, "Close order size exceeds available size for this position."),  # L54631
        51121: (200, "Order quantity must be a multiple of the lot size."),  # DOC L54643
        51134: (  # DOC L54669 (REDUCE_OVERSIZE_CODE alternative)
            200,
            (
                "Closing failed. Please check your margin holdings and pending orders. Turn off "
                "the Reduce-only to continue."
            ),
        ),
        51149: (  # DOC L54693
            500,
            (
                "Order timed out. Please try again. (does not mean that the request was "
                "successful or failed, please check the request result)"
            ),
        ),
        51169: (  # DOC L54709
            200,
            (
                "Order failed because you don't have any positions in this direction for this "
                "contract to reduce or close."
            ),
        ),
        51170: (  # DOC L54711
            200,
            (
                "Failed to place order. A reduce-only order can\N{RIGHT SINGLE QUOTATION MARK}t be "
                "the same trading "
                "direction as your existing positions."
            ),
        ),
        51205: (200, "Reduce Only is not available."),  # DOC L54759
        51277: (200, "TP trigger price cannot be higher than the last price."),  # DOC L54843
        51278: (200, "SL trigger price cannot be lower than the last price."),  # DOC L54845
        51279: (200, "TP trigger price cannot be lower than the last price."),  # DOC L54847
        51280: (200, "SL trigger price cannot be higher than the last price."),  # DOC L54849
        51298: (  # DOC L54881
            200,
            (
                "Trigger orders are not available in the net mode of Expiry Futures and "
                "Perpetual Futures"
            ),
        ),
        51328: (200, "closeFraction is only available for reduceOnly orders"),  # DOC L54915
        51400: (  # DOC L55009
            200,
            "Order cancellation failed as the order has been filled, canceled or does not exist.",
        ),
        51406: (400, "Canceled - order count exceeds the limit {param0}."),  # DOC L55023
        59102: (200, "Leverage exceeds the maximum limit. Please lower the leverage."),  # L55761
    }
)
"""The HTTP status and message of each REST code the model answers (DOC error table)."""

WS_ERRORS: Final[Mapping[int, str]] = MappingProxyType(
    {
        60004: "Invalid timestamp",  # DOC L56345
        60005: "Invalid apiKey",  # DOC L56347
        60006: "Timestamp request expired",  # DOC L56349
        60007: "Invalid sign",  # DOC L56351
        60009: "Login failed.",  # DOC L2002 (failure example; table L56355)
        60011: "Please log in",  # DOC L56357
        60012: "Invalid request",  # DOC L56359
        60013: "Invalid args",  # DOC L56361
        60014: "Requests too frequent",  # DOC L56363
        60018: (  # LIVE ws_control_public.json (DOC L56365)
            "Subscribe failed, wrong URL or channel:{selector} doesn't exist. "
            "Please use the correct URL, channel and parameters referring to API document."
        ),
        60019: "Invalid op: {op}",  # DOC L56367
        60024: "Wrong passphrase",  # DOC L56371
        60027: "Parameter {param0} can not be empty.",  # DOC L56375
        60028: (  # DOC L56377
            "The current operation is not supported by this URL. Please use the correct "
            "WebSocket URL for the operation."
        ),
        60031: "The WebSocket endpoint does not allow multiple or repeated logins.",  # L56379
        60032: "API key doesn't exist.",  # DOC L56381
    }
)


def _words(text: str) -> tuple[str, ...]:
    return tuple(text.split())


CONFIG_KEYS: Final = _words(
    "acctLv acctStpMode autoLoan ctIsoMode enableSpotBorrow feeType greeksType ip kycLv label "
    "level levelTmp liquidationGear mainUid mgnIsoMode opAuth perm posMode roleType settleCcy "
    "settleCcyList spotBorrowAutoRepay spotOffsetType spotRoleType spotTraderInsts stgyType "
    "traderInsts type uid"
)
"""DOC L4455: the response example of account/config."""
CONFIG_BOOLEANS: Final = frozenset({"autoLoan", "enableSpotBorrow", "spotBorrowAutoRepay"})
CONFIG_LISTS: Final = frozenset({"spotTraderInsts", "traderInsts", "settleCcyList"})

BALANCE_KEYS: Final = _words(
    "adjEq availEq borrowFroz delta deltaLever deltaNeutralStatus details imr isoEq mgnRatio "
    "mmr notionalUsd notionalUsdForBorrow notionalUsdForFutures notionalUsdForOption "
    "notionalUsdForSwap ordFroz totalEq uTime upl"
)
"""DOC L2941: the response example of account/balance."""

BALANCE_DETAIL_KEYS: Final = _words(
    "accAvgPx autoLendMtAmt autoLendStatus availBal availEq borrowFroz cashBal ccy "
    "clSpotInUseAmt colBorrAutoConversion colRes collateralEnabled collateralRestrict "
    "crossLiab disEq eq eqUsd fixedBal frozenBal frpType imr interest isoEq isoLiab isoUpl "
    "liab maxLoan maxSpotInUse mgnRatio mmr notionalLever openAvgPx ordFrozen rewardBal "
    "smtSyncEq spotBal spotCopyTradingEq spotInUseAmt spotIsoBal spotUpl spotUplRatio stgyEq "
    "totalPnl totalPnlRatio twap uTime upl uplLiab"
)
"""DOC L2941: the response example of account/balance ``details``."""
DETAIL_BOOLEANS: Final = frozenset({"collateralEnabled", "collateralRestrict"})

POSITION_KEYS: Final = _words(
    "adl availPos avgPx baseBal baseBorrowed baseInterest bePx bizRefId bizRefType cTime ccy "
    "clSpotInUseAmt closeOrderAlgo deltaBS deltaPA fee fundingFee gammaBS gammaPA hedgedPos "
    "idxPx imr instId instType interest last lever liab liabCcy liqPenalty liqPx margin "
    "markPx maxSpotInUseAmt mgnMode mgnRatio mmr nonSettleAvgPx notionalUsd optVal "
    "pendingCloseOrdLiabVal pnl pos posCcy posId posSide quoteBal quoteBorrowed quoteInterest "
    "realizedPnl settledPnl spotInUseAmt spotInUseCcy thetaBS thetaPA tradeId uTime upl "
    "uplLastPx uplRatio uplRatioLastPx usdPx vegaBS vegaPA"
)
"""DOC L3341: the response example of account/positions."""

ORDER_KEYS: Final = _words(
    "accFillSz algoClOrdId algoId attachAlgoClOrdId attachAlgoOrds avgPx cTime cancelSource "
    "cancelSourceReason category ccy clOrdId fee feeCcy fillPx fillSz fillTime instId "
    "instType isTpLimit lever linkedAlgoOrd ordId ordType pnl posSide px pxType pxUsd pxVol "
    "quickMgnType rebate rebateCcy reduceOnly side slOrdPx slTriggerPx slTriggerPxType source "
    "state stpId stpMode sz tag tdMode tgtCcy tpOrdPx tpTriggerPx tpTriggerPxType tradeId "
    "tradeQuoteCcy uTime"
)
"""DOC L12266 (orders-pending) and L11999 (order details): one order row."""

ALGO_KEYS: Final = _words(
    "activePx actualPx actualSide actualSz algoClOrdId algoId amendPxOnTriggerType "
    "attachAlgoOrds cTime callbackRatio callbackSpread ccy chaseType chaseVal clOrdId "
    "closeFraction failCode instId instType isTradeBorrowMode last lever linkedOrd "
    "maxChaseType maxChaseVal moveTriggerPx ordId ordIdList ordPx ordType posSide pxLimit "
    "pxSpread pxVar quickMgnType reduceOnly side slOrdPx slTriggerPx slTriggerPxType state sz "
    "szLimit tag tdMode tgtCcy timeInterval tpOrdPx tpTriggerPx tpTriggerPxType tradeQuoteCcy "
    "triggerPx triggerPxType triggerTime uTime"
)
"""DOC L17404 (orders-algo-pending) and L17131 (algo order details): one algo row."""

FILL_KEYS: Final = _words(
    "billId clOrdId execType fee feeCcy feeRate fillFwdPx fillIdxPx fillMarkPx fillMarkVol "
    "fillPnl fillPx fillPxUsd fillPxVol fillSz fillTime instId instType ordId posSide side "
    "subType tag tradeId tradeQuoteCcy ts"
)
"""DOC L13087: the response example of trade/fills."""

ORDER_PUSH_KEYS: Final = _words(
    "accFillSz algoClOrdId algoId amendResult amendSource attachAlgoClOrdId attachAlgoOrds "
    "avgPx cTime cancelSource category ccy clOrdId code execType fee feeCcy fillFee "
    "fillFeeCcy fillFwdPx fillIdxPx fillMarkPx fillMarkVol fillNotionalUsd fillPnl fillPx "
    "fillPxUsd fillPxVol fillSz fillTime instId instType isTpLimit lastPx lever "
    "linkedAlgoOrd msg notionalUsd ordId ordType pnl posSide px pxType pxUsd pxVol "
    "quickMgnType rebate rebateCcy reduceOnly reqId riskBypassResult side slOrdPx "
    "slTriggerPx slTriggerPxType source state stpId stpMode sz tag tdMode tgtCcy tpOrdPx "
    "tpTriggerPx tpTriggerPxType tradeId tradeQuoteCcy uTime"
)
"""DOC L14659-14730: the push data example of the orders channel (one order row)."""

ALGO_PUSH_KEYS: Final = _words(
    "actualPx actualSide actualSz algoClOrdId algoId amendPxOnTriggerType amendResult "
    "attachAlgoOrds cTime ccy clOrdId closeFraction failCode instId instType "
    "isTradeBorrowMode last lever linkedOrd notionalUsd ordId ordIdList ordPx ordType posSide "
    "quickMgnType reduceOnly reqId side slOrdPx slTriggerPx slTriggerPxType state sz tag "
    "tdMode tgtCcy tpOrdPx tpTriggerPx tpTriggerPxType tradeQuoteCcy triggerPx triggerTime "
    "uTime"
)
"""DOC L18135-18180: the push data example of the orders-algo channel (one algo row)."""

POSITION_PUSH_EXTRA: Final = ("pTime",)
"""DOC L9674: the positions channel row carries ``pTime`` beside the REST row (DOC L3341)."""

# --- LIVE captures (byte-pinned) ----------------------------------------------------------------

FIXTURES: Final = Path(__file__).resolve().parents[2] / "fixtures" / "okx"
CAPTURED_SHA256: Final[Mapping[str, str]] = MappingProxyType(
    {
        "instruments_swap_btc.json": (
            "7dc4986e7a741956a8b1503a64e94068d7bad4e8d316c22a1f96a158096f0493"
        ),
        "instruments_swap_all_selected.json": (
            "b6cbcc71470021176f6a099714711c27b84a0cc73d307f60476a0e749de210f5"
        ),
        "funding_rate_btc.json": "cae23c2eb72e6a354c5bf257b8ce0ca8a1842cab3b6fa80f791b092248b70eba",
        "funding_rate_any_selected.json": (
            "734d10c1551dcef2918524984d37b47e1e418149ddb39c72386a8e184a411670"
        ),
        "funding_rate_history_btc_l10.json": (
            "827f17bef5b1a9ead0948c66b039901fa4dd2f42e7df4136b556c4d075a20a1d"
        ),
        "open_interest_btc.json": (
            "90fe2313fab12a7568255e021a99adc9c765afe8fb0bb85943dbcdadec19457a"
        ),
        "open_interest_swap_all_selected.json": (
            "b367516b76a7474d8ccc9a00c394c60bd66a5536cbcc4c0c3c3d92a3cbd2a0a0"
        ),
        "mark_price_btc.json": "21c34062e93e2c29f12aeb8b1e078f87969be37c6119c8674ead749baf497f6e",
        "mark_price_swap_all_selected.json": (
            "3339b91e55ed3f346110c72d0761a9943150f0f29971a608f82c847c35b91da9"
        ),
        "price_limit_btc.json": "fa65e5e422c0b0e4012f68f53eb24ce0bf474885d216e27268a3ad97d7890547",
        "position_tiers_btc_isolated.json": (
            "f82d415d657dd060f3f4dbb94e1855f716bba8de3f33a30de4b3aba4cc6e8496"
        ),
        "tickers_swap_all_selected.json": (
            "ad8c7f4e036636faffe90dacbe330fa310b2ba5f4635ac9064d8aeb900239d18"
        ),
        "books_btc_sz50.json": "b9b4c7912d37e6f3db97d0f49d56e74d3635d11b9dd08587c68175af333b8c8c",
        "candles_btc_1m_l10.json": (
            "2862cb33521ef5c9812584aa7153931a9bcc59547e6138a6f4244b4d056638e8"
        ),
        "history_candles_btc_1h_l5.json": (
            "bb45fd4b4be9d3b6f051397df07060f3712a7d0c4e255844b7f8bb3298e2d2ef"
        ),
        "trades_btc_l20.json": "e17bff6c7d0843e0f6fad50e511a4c91f21099227887054e51b0d096025c4d09",
    }
)


def _pinned(name: str, digest: str) -> object:
    data = (FIXTURES / name).read_bytes()
    if hashlib.sha256(data).hexdigest() != digest:
        raise ValueError("retained OKX LIVE capture changed")
    document: object = json.loads(data)
    return document


def captured_body(name: str) -> dict[str, object]:
    """The unedited ``body`` of one pinned LIVE capture (fails closed when its bytes changed)."""
    digest = CAPTURED_SHA256.get(name)
    if digest is None:
        raise ValueError("not a pinned OKX capture")
    document = _pinned(name, digest)
    body = document.get("body") if isinstance(document, dict) else None
    if not isinstance(body, dict) or body.get("code") != "0" or "data" not in body:
        raise ValueError("captured OKX success envelope required")
    return body


SWAP_RULES_CAPTURE: Final = "instruments_swap_all_rules.json"
SWAP_RULES_SHA256: Final = "7f4924277854003b2b853866b66df17a5e998b0e70ace4d9a5b41fb28afa226e"


def captured_swap_rules() -> dict[str, dict[str, object]]:
    """LIVE (a projection capture): the 13 rule columns of all 505 SWAP rows of the full
    instruments answer, by instId, in the vendor's answer order."""
    document = _pinned(SWAP_RULES_CAPTURE, SWAP_RULES_SHA256)
    columns = document.get("columns") if isinstance(document, dict) else None
    rows = document.get("rows") if isinstance(document, dict) else None
    if not isinstance(columns, list) or not isinstance(rows, list) or columns[0] != "instId":
        raise ValueError("captured OKX rules projection required")
    found: dict[str, dict[str, object]] = {}
    for row in rows:
        if not isinstance(row, list) or len(row) != len(columns):
            raise ValueError("captured OKX rules row required")
        found[str(row[0])] = dict(zip((str(name) for name in columns), row, strict=True))
    if len(found) != len(rows):
        raise ValueError("captured OKX instIds repeat")
    return found


# --- switches ----------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class OkxSwitches:
    """Every FakeOKX read behaviour the saved sources do not settle, as an explicit named choice.

    * ``inactivity_expiry`` INACTIVITY_EXPIRY (default True): the DOC L1814 rule is on. False
      is a counterfactual world only.
    * ``gone_key_code`` GONE_KEY_CODE (UNVERIFIED, default 50119 "API key doesn't exist", DOC
      L54281): the REST code of an expired or deleted key; 50111 is the alternative.
    * ``malformed_timestamp_code`` MALFORMED_TIMESTAMP_CODE (UNVERIFIED, default 50112, DOC
      L54269): the code of a timestamp that is not ``YYYY-MM-DDTHH:MM:SS.mmmZ``.
    * ``error_data`` ERROR_DATA_KEY (UNVERIFIED, default True): a non-LIVE error envelope
      carries ``"data": []`` (LIVE shows both forms: 51000 with, 51001 without).
    * ``refused_call_is_use`` REFUSED_CALL_IS_USE (UNVERIFIED, default False): whether a signed
      call that is then refused counts as use of the key (DOC L1816 names only authentication).
    * ``maintenance_code`` MAINTENANCE_CODE (UNVERIFIED, default 50001, DOC L54107): the REST
      answer while a MAINTENANCE fault holds.
    * ``algo_absent_code`` ALGO_ABSENT_CODE (UNVERIFIED, default 51603): the algo-details answer
      for an id the venue does not hold (DOC L17107 names none).
    * ``idle_close_code`` IDLE_CLOSE_CODE (UNVERIFIED, default 4004): the WS close code of the
      DOC L1904 30-second cut.
    * ``unsubscribed_cut`` UNSUBSCRIBED_CUT (UNVERIFIED reading of DOC L1904, default True): a
      connection that never subscribed is cut after 30 s even when pongs were pushed.
    * ``ops_over_limit`` OPS_OVER_LIMIT (UNVERIFIED, default ERROR_60014, DOC L56363): the answer
      to the 481st op in an hour; CLOSE closes the connection with 1008 instead.
    * ``ops_window`` OPS_WINDOW (UNVERIFIED, default ROLLING): DOC L1900 "per hour" as a rolling
      hour; FIXED counts whole hours since the connect.
    * ``login_failure`` LOGIN_FAILURE (UNVERIFIED, default SPECIFIC): a failed WS login names its
      reason (60005, 60006, 60007, 60024, 60032; DOC L56345-56381) or GENERIC_60009 (DOC L2002).

    MV16, the write side:

    * ``closefraction_rule`` CLOSEFRACTION_RULE (UNVERIFIED, default AT_TRIGGER): a closeFraction
      "1" algo closes the whole position as it is WHEN IT TRIGGERS (DOC L16680 "Fraction of
      position to be closed when the algo order is triggered"); AT_PLACEMENT closes at most the
      position held when it was placed.
    * ``caa_cancels_algos`` CAA_CANCELS_ALGOS (UNVERIFIED, default False): Cancel All After
      cancels pending orders "through order book" (DOC L14187) and leaves algo orders live; True
      cancels the pending algo orders as well.
    * ``market_rest_at_band`` MARKET_REST_AT_BAND (UNVERIFIED, default True): a SWAP market
      order "will be placed to order book with most aggressive price allowed by Price Limit"
      (DOC L10957), so its unfilled rest stays live at the band edge; False cancels the rest.
    * ``trigger_in_net_mode`` TRIGGER_IN_NET_MODE (UNVERIFIED, default False): a trigger algo in
      net mode is refused 51298 (DOC L54881); True accepts it (DOC L16738 lists SWAP).
    * ``exptime_code`` EXPTIME_CODE (UNVERIFIED, default 50036, DOC L54173): the answer to a
      place order whose expTime header is before the server time (DOC L2387); 50037 (DOC L54175)
      is the alternative.
    * ``reduce_oversize_code`` REDUCE_OVERSIZE_CODE (UNVERIFIED, default 51112, DOC L54631): the
      code of a reduce-only order larger than the position, which is rejected and never trimmed
      (DOC L10995, verified); 51134 (DOC L54669) is the alternative.
    * ``error_form`` ERROR_FORM (UNVERIFIED, default BY_STATUS): a business refusal whose DOC
      HTTP status is 200 answers per item (top code "1", DOC L54101, with the item's sCode, DOC
      L10885); one with another status (51000 is 400, DOC L54295) answers at the top level. ITEM
      answers every business refusal per item, HTTP 200.
    * ``long_short_reduce_only`` LONG_SHORT_REDUCE_ONLY (default IGNORED, the reading of DOC
      L10993 "not affected by this parameter" and L16808 "ignored in the long/short mode"):
      reduceOnly protects nothing in long/short mode; REJECT_51205 (DOC L54759) is the
      UNVERIFIED alternative.
    * ``cancel_algos_trailing`` CANCEL_ALGOS_TRAILING (UNVERIFIED, default True): cancel-algos
      cancels a move_order_stop ("Cancel unfilled algo orders", DOC L16893); False follows the
      DOC L16931 SDK comment (trailing stops excluded): its item answers sCode 51000.
    * ``isolated_swap`` ISOLATED_SWAP (UNVERIFIED, default True): tdMode isolated is accepted for
      SWAP (DOC L4618-4660 set-leverage scenario 10, L9669 an isolated position); False is the
      literal reading of DOC L10773 ("isolated is only applicable to spot margin isolated").
    * ``trigger_check_price`` TRIGGER_CHECK_PRICE (UNVERIFIED, default TRIGGER_TYPE): a TP/SL
      trigger on the wrong side is refused 51277-51280 (DOC L54843-54849) against the price of
      the leg's own trigger type; LAST compares with the last price the messages name.
    * ``unfilled_cancel_retention`` UNFILLED_CANCEL_RETENTION (UNVERIFIED, default DETAILS): the
      2-hour rule for a canceled order with no fill is stated for the HISTORY reads only (DOC
      L12481 for GET /api/v5/trade/orders-history, L12489; L35237 for GET
      /api/v5/sprd/orders-history, L35245: filledSz 0 and canceled); DETAILS applies it to the
      order details read GET /api/v5/trade/order too; HISTORY_ONLY keeps the order there.
    * ``attached_algo_type`` ATTACHED_ALGO_TYPE (UNVERIFIED, default OCO_WHEN_BOTH): the DOC
      (L10815-10835, L11043-11045) does not say which ordType the algo order generated from
      attachAlgoOrds gets; OCO_WHEN_BOTH makes an attached TP plus SL an oco (both legs armed)
      and a single leg a conditional; CONDITIONAL always makes a conditional, so in net mode DOC
      L16713 (written for order-algo) runs only its SL and drops the attached TP.
    * ``partial_cancel_attach`` PARTIAL_CANCEL_ATTACH (UNVERIFIED, default False): a parent
      canceled after a PARTIAL fill generates no attached TP/SL (DOC L10817, L11591 "filled
      completely", L11045 "only when this order is filled"); True reads DOC L11043/L11045
      ("cancelled before any fill" discards) the other way and generates it for the filled part.
    * ``trigger_child_fill`` TRIGGER_CHILD_FILL (UNVERIFIED, default FULL_AT_LAST): the market
      child of a triggered algo fills in full at the last price clamped into the price band,
      with a SYNTHETIC zero fee (the model has no fee schedule); SCRIPTED makes it meet only the
      taker liquidity scripted under the algo's algoClOrdId (``script_fills``), its rest handled
      like any market order (MARKET_REST_AT_BAND).
    * ``trailing_price`` TRAILING_PRICE (UNVERIFIED, default LAST): the price a move_order_stop
      tracks (DOC L16790 says only "the market price"); MARK and INDEX are the alternatives.
    * ``algo_client_scope`` ALGO_CLIENT_SCOPE (UNVERIFIED, default PENDING): DOC L54533 (51065
      "algoClOrdId already exists") names no scope; PENDING refuses only the algoClOrdId of a
      pending algo order (as DOC L10929 states for clOrdId); EVER refuses any algoClOrdId the
      account has held, terminal algo orders included.
    """

    inactivity_expiry: bool
    gone_key_code: Literal[50119, 50111]
    malformed_timestamp_code: Literal[50112, 50102]
    error_data: bool
    refused_call_is_use: bool
    maintenance_code: Literal[50001, 50026]
    algo_absent_code: Literal[51603, 51063]
    idle_close_code: int
    unsubscribed_cut: bool
    ops_over_limit: Literal["ERROR_60014", "CLOSE"]
    ops_window: Literal["ROLLING", "FIXED"]
    login_failure: Literal["SPECIFIC", "GENERIC_60009"]
    closefraction_rule: Literal["AT_TRIGGER", "AT_PLACEMENT"]
    caa_cancels_algos: bool
    market_rest_at_band: bool
    trigger_in_net_mode: bool
    exptime_code: Literal[50036, 50037]
    reduce_oversize_code: Literal[51112, 51134]
    error_form: Literal["BY_STATUS", "ITEM"]
    long_short_reduce_only: Literal["IGNORED", "REJECT_51205"]
    cancel_algos_trailing: bool
    isolated_swap: bool
    trigger_check_price: Literal["TRIGGER_TYPE", "LAST"]
    unfilled_cancel_retention: Literal["DETAILS", "HISTORY_ONLY"]
    attached_algo_type: Literal["OCO_WHEN_BOTH", "CONDITIONAL"]
    partial_cancel_attach: bool
    trigger_child_fill: Literal["FULL_AT_LAST", "SCRIPTED"]
    trailing_price: Literal["LAST", "MARK", "INDEX"]
    algo_client_scope: Literal["PENDING", "EVER"]

    def __post_init__(self) -> None:
        for name in (
            "inactivity_expiry",
            "error_data",
            "refused_call_is_use",
            "unsubscribed_cut",
            "caa_cancels_algos",
            "market_rest_at_band",
            "trigger_in_net_mode",
            "cancel_algos_trailing",
            "isolated_swap",
            "partial_cancel_attach",
        ):
            if type(getattr(self, name)) is not bool:
                raise ValueError("native switch boolean required")
        choices: dict[str, frozenset[object]] = {
            "gone_key_code": frozenset({50119, 50111}),
            "malformed_timestamp_code": frozenset({50112, 50102}),
            "maintenance_code": frozenset({50001, 50026}),
            "algo_absent_code": frozenset({51603, 51063}),
            "ops_over_limit": frozenset({"ERROR_60014", "CLOSE"}),
            "ops_window": frozenset({"ROLLING", "FIXED"}),
            "login_failure": frozenset({"SPECIFIC", "GENERIC_60009"}),
            "closefraction_rule": frozenset({"AT_TRIGGER", "AT_PLACEMENT"}),
            "exptime_code": frozenset({50036, 50037}),
            "reduce_oversize_code": frozenset({51112, 51134}),
            "error_form": frozenset({"BY_STATUS", "ITEM"}),
            "long_short_reduce_only": frozenset({"IGNORED", "REJECT_51205"}),
            "trigger_check_price": frozenset({"TRIGGER_TYPE", "LAST"}),
            "unfilled_cancel_retention": frozenset({"DETAILS", "HISTORY_ONLY"}),
            "attached_algo_type": frozenset({"OCO_WHEN_BOTH", "CONDITIONAL"}),
            "trigger_child_fill": frozenset({"FULL_AT_LAST", "SCRIPTED"}),
            "trailing_price": frozenset({"LAST", "MARK", "INDEX"}),
            "algo_client_scope": frozenset({"PENDING", "EVER"}),
        }
        for name, allowed in choices.items():
            value: object = getattr(self, name)
            if type(value) not in {int, str} or value not in allowed:
                raise ValueError("closed switch choice required")
        close_code: object = self.idle_close_code
        if type(close_code) is not int or not 1000 <= self.idle_close_code <= 4999:
            raise ValueError("WS close code required")


DEFAULT_SWITCHES: Final = OkxSwitches(
    inactivity_expiry=True,
    gone_key_code=50119,
    malformed_timestamp_code=50112,
    error_data=True,
    refused_call_is_use=False,
    maintenance_code=50001,
    algo_absent_code=51603,
    idle_close_code=4004,
    unsubscribed_cut=True,
    ops_over_limit="ERROR_60014",
    ops_window="ROLLING",
    login_failure="SPECIFIC",
    closefraction_rule="AT_TRIGGER",
    caa_cancels_algos=False,
    market_rest_at_band=True,
    trigger_in_net_mode=False,
    exptime_code=50036,
    reduce_oversize_code=51112,
    error_form="BY_STATUS",
    long_short_reduce_only="IGNORED",
    cancel_algos_trailing=True,
    isolated_swap=True,
    trigger_check_price="TRIGGER_TYPE",
    unfilled_cancel_retention="DETAILS",
    attached_algo_type="OCO_WHEN_BOTH",
    partial_cancel_attach=False,
    trigger_child_fill="FULL_AT_LAST",
    trailing_price="LAST",
    algo_client_scope="PENDING",
)


def okx_profile(**changes: object) -> OkxSwitches:
    """The default switches with explicit counterfactual changes (each one named)."""
    unknown = set(changes) - set(OkxSwitches.__dataclass_fields__)
    if unknown:
        raise ValueError("unknown FakeOKX switch")
    result = replace(DEFAULT_SWITCHES, **changes)  # type: ignore[arg-type]
    result.__post_init__()
    return result


# --- keys and account ---------------------------------------------------------------------------

SYNTHETIC_KEY: Final = "SYNTHETIC-MV11-OKX-KEY"
SYNTHETIC_SECRET: Final = b"SYNTHETIC_MV11_OKX_SECRET"
SYNTHETIC_PHRASE: Final = "SYNTHETIC_MV11_phrase"
PERM_TOKENS: Final = ("read_only", "trade", "withdraw")
"""DOC L4541: the ``perm`` tokens of account/config (read_only, trade, withdraw)."""


@dataclass(frozen=True, slots=True)
class OkxKey:
    """One synthetic API key: id, secret and passphrase, its permissions, IP binding and mode."""

    api_key: str = field(repr=False)
    secret: bytes = field(repr=False)
    passphrase: str = field(repr=False)
    perm: str
    ip: tuple[str, ...]
    demo: bool

    def __post_init__(self) -> None:
        if (
            type(self.api_key) is not str
            or not self.api_key.startswith("SYNTHETIC")
            or type(self.secret) is not bytes
            or not self.secret.startswith(b"SYNTHETIC")
            or type(self.passphrase) is not str
            or not self.passphrase.startswith("SYNTHETIC")
            or not self.passphrase.isascii()
        ):
            raise ValueError("synthetic OKX key material only")
        tokens = self.perm.split(",") if type(self.perm) is str else []
        if (
            not tokens
            or tokens[0] != "read_only"
            or len(set(tokens)) != len(tokens)
            or any(token not in PERM_TOKENS for token in tokens)
        ):
            raise ValueError("closed OKX permission text required")
        if type(self.ip) is not tuple or any(type(row) is not str or not row for row in self.ip):
            raise ValueError("native IP binding required")
        for row in self.ip:
            ipaddress.ip_network(row, strict=False)  # DOC L1812: an address or a segment
        if type(self.demo) is not bool:
            raise ValueError("native demo flag required")

    @property
    def expires_when_idle(self) -> bool:
        """DOC L1814: trade or withdraw, no IP, not demo trading."""
        tokens = self.perm.split(",")
        return not self.demo and not self.ip and ("trade" in tokens or "withdraw" in tokens)


def synthetic_key(**changes: object) -> OkxKey:
    """The default synthetic read+trade key, unbound, live; changes name each difference."""
    base = OkxKey(
        SYNTHETIC_KEY, SYNTHETIC_SECRET, SYNTHETIC_PHRASE, "read_only,trade", (), demo=False
    )
    result = replace(base, **changes)  # type: ignore[arg-type]
    result.__post_init__()
    return result


@dataclass(frozen=True, slots=True)
class OkxAccount:
    """The synthetic account facts account/config reports (DOC L4495-4560 field meanings)."""

    uid: str
    acct_lv: str
    pos_mode: Literal["net_mode", "long_short_mode"]
    ct_iso_mode: Literal["automatic", "autonomy"]
    label: str

    def __post_init__(self) -> None:
        if self.acct_lv not in {"1", "2", "3", "4"}:
            raise ValueError("DOC L4501 account mode required")
        if self.pos_mode not in {"net_mode", "long_short_mode"}:
            raise ValueError("DOC L4505 position mode required")
        if self.ct_iso_mode not in {"automatic", "autonomy"}:
            raise ValueError("DOC L4517 isolated setting required")
        if not self.uid.isdigit() or not self.label.startswith("SYNTHETIC"):
            raise ValueError("synthetic account identity required")


SYNTHETIC_ACCOUNT: Final = OkxAccount(
    "700000000000000001", "2", "net_mode", "automatic", "SYNTHETIC"
)

# --- request ------------------------------------------------------------------------------------

_QUERY_TEXT: Final = re.compile(r"[\x21-\x7e]*")


def _check_headers(value: object) -> None:
    if type(value) is not tuple:
        raise ValueError("native header tuple required")
    names: list[str] = []
    for row in value:
        if type(row) is not tuple or len(row) != 2 or any(type(x) is not str for x in row):
            raise ValueError("native header text pairs required")
        names.append(str(row[0]).lower())
    if len(set(names)) != len(names):
        raise ValueError("duplicate header refused")


@dataclass(frozen=True, slots=True)
class OkxRequest:
    """One raw OKX REST request as the wire carries it: the RAW query is what the client signed."""

    method: str
    path: str
    query: str = ""
    headers: tuple[tuple[str, str], ...] = ()
    body: bytes = b""
    source_ip: str = LOOPBACK_IP

    def __post_init__(self) -> None:
        if type(self.method) is not str or self.method not in {"GET", "POST"}:
            raise ValueError("closed OKX method required")
        if (
            type(self.path) is not str
            or not self.path.startswith("/")
            or any(x in self.path for x in ("..", "?", "#", "\0", "\r", "\n", " ", "%"))
        ):
            raise ValueError("closed raw path required")
        if type(self.query) is not str or _QUERY_TEXT.fullmatch(self.query) is None:
            raise ValueError("printable ASCII raw query required")
        if "#" in self.query:
            raise ValueError("fragment refused")
        _check_headers(self.headers)
        if type(self.body) is not bytes or type(self.source_ip) is not str:
            raise ValueError("native body and source address required")

    def __repr__(self) -> str:
        return (
            f"OkxRequest(method={self.method!r},path={self.path!r},query_bytes={len(self.query)})"
        )

    @property
    def params(self) -> tuple[tuple[str, str], ...]:
        if not self.query:
            return ()
        return tuple(
            parse_qsl(
                self.query,
                keep_blank_values=True,
                strict_parsing=True,
                encoding="utf-8",
                errors="strict",
                max_num_fields=64,
            )
        )

    @property
    def target(self) -> str:
        """The DOC L1872 requestPath: GET parameters belong to it, not to the body."""
        return self.path + ("?" + self.query if self.query else "")

    def header(self, name: str) -> str | None:
        return next((v for k, v in self.headers if k.lower() == name.lower()), None)

    @property
    def params_hash(self) -> str:
        return params_digest(self.query, self.body)


def encode_query(pairs: Sequence[tuple[str, str]]) -> str:
    """A client's query text: pairs in the given order, each value percent-encoded."""
    return "&".join(quote(k, safe="-._~") + "=" + quote(v, safe="-._~") for k, v in pairs)


def raw_params(query: str) -> tuple[tuple[str, str], ...] | None:
    """The pairs of a raw query, or None when it is not a strict ``name=value&...`` text."""
    if not query:
        return ()
    try:
        return tuple(
            parse_qsl(
                query,
                keep_blank_values=True,
                strict_parsing=True,
                encoding="utf-8",
                errors="strict",
                max_num_fields=64,
            )
        )
    except ValueError:
        return None


def params_digest(query: str, body: bytes = b"") -> str:
    """The request-log digest: the sorted canonical query (a query that does not parse is hashed
    exactly as sent), then the body when there is one."""
    pairs = raw_params(query)
    canonical = query if pairs is None else encode_query(tuple(sorted(pairs)))
    tail = b"\n" + body if body else b""
    return hashlib.sha256(canonical.encode("utf-8", "backslashreplace") + tail).hexdigest()


class OkxRefusalError(Exception):
    """One REST refusal of the model: code, its DOC HTTP status and message."""

    def __init__(
        self,
        code: int,
        *,
        params: tuple[str, ...] = (),
        data: bool | None = None,
        status: int | None = None,
        sub: str = "",
    ) -> None:
        default_status, message = ERRORS[code]
        for index, value in enumerate(params):
            message = message.replace("{param" + str(index) + "}", value)
        self.code, self.message, self.data, self.sub = code, message, data, sub
        self.status = default_status if status is None else status
        super().__init__(f"SYNTHETIC_OKX_{code}")

    def body(self, *, error_data: bool) -> dict[str, object]:
        result: dict[str, object] = {"code": str(self.code), "msg": self.message}
        include = error_data if self.data is None else self.data
        if include:
            result["data"] = []
        return result


def reply_body(rows: list[object]) -> bytes:
    """The OKX success envelope (LIVE: code "0", data list, msg "")."""
    return json_bytes({"code": "0", "data": rows, "msg": ""})


# --- exact text and time ------------------------------------------------------------------------

_EPOCH: Final = datetime(1970, 1, 1, tzinfo=UTC)
_ISO_MS: Final = re.compile(
    r"([0-9]{4})-([0-9]{2})-([0-9]{2})T([0-9]{2}):([0-9]{2}):([0-9]{2})\.([0-9]{3})Z"
)
_MAX_SCALE: Final = 18


def exact_text(value: Fraction) -> str:
    """The shortest plain decimal text of an exact terminating Fraction (never float)."""
    if type(value) is not Fraction:
        raise ValueError("native Fraction required")
    for scale in range(_MAX_SCALE + 1):
        if (value * 10**scale).denominator == 1:
            return text(value, scale)
    raise ValueError("terminating decimal required")


def iso_ms(timestamp_ms: int) -> str:
    """DOC L1837: ISO 8601 UTC with milliseconds, e.g. 2020-12-08T09:08:57.715Z."""
    if type(timestamp_ms) is not int or timestamp_ms < 0:
        raise ValueError("native nonnegative milliseconds required")
    seconds, millis = divmod(timestamp_ms, 1000)
    moment = _EPOCH + timedelta(seconds=seconds)
    return moment.strftime("%Y-%m-%dT%H:%M:%S") + f".{millis:03d}Z"


def parse_iso_ms(value: str) -> int | None:
    """The milliseconds of an exact DOC L1837 timestamp, or None for any other spelling."""
    found = _ISO_MS.fullmatch(value)
    if found is None:
        return None
    year, month, day, hour, minute, second, millis = (int(part) for part in found.groups())
    try:
        moment = datetime(year, month, day, hour, minute, second, tzinfo=UTC)
    except ValueError:
        return None
    delta = moment - _EPOCH
    return (delta.days * 86_400 + delta.seconds) * 1000 + millis


def rest_signature(secret: bytes, prehash: str, body: bytes = b"") -> str:
    """DOC L1846-1856: Base64(HMAC-SHA256(secret, timestamp + METHOD + requestPath + body))."""
    digest = hmac.new(secret, prehash.encode("utf-8") + body, hashlib.sha256).digest()
    return base64.b64encode(digest).decode("ascii")


# --- a synthetic client (independent of the SafeBox signer) -------------------------------------


@dataclass(frozen=True, slots=True)
class Tamper:
    """One deliberate deviation of a synthetic signed request; a fidelity row changes one."""

    drop: str | None = None
    stamp: str | None = None
    passphrase: str | None = None
    secret: bytes | None = field(default=None, repr=False)
    prehash: Literal["NO_QUERY", "LOWER_METHOD"] | None = None
    hex_digest: bool = False
    api_key: str | None = None
    demo_header: bool = False
    sent_query: str | None = None
    source_ip: str = LOOPBACK_IP
    sent_body: bytes | None = None


def signed_request(
    path: str,
    params: Sequence[tuple[str, str]] = (),
    *,
    key: OkxKey,
    timestamp_ms: int,
    tamper: Tamper | None = None,
) -> OkxRequest:
    """A GET signed as DOC L1824-1877 says, with at most the one deviation ``tamper`` names."""
    change = tamper or Tamper()
    query = encode_query(params)
    stamp = change.stamp if change.stamp is not None else iso_ms(timestamp_ms)
    target = path + ("?" + query if query else "")
    prehash = stamp + "GET" + target
    if change.prehash == "NO_QUERY":
        prehash = stamp + "GET" + path
    elif change.prehash == "LOWER_METHOD":
        prehash = stamp + "get" + target
    secret = change.secret if change.secret is not None else key.secret
    if change.hex_digest:
        sign = hmac.new(secret, prehash.encode("utf-8"), hashlib.sha256).hexdigest()
    else:
        sign = rest_signature(secret, prehash)
    headers = [
        ("OK-ACCESS-KEY", change.api_key if change.api_key is not None else key.api_key),
        ("OK-ACCESS-SIGN", sign),
        ("OK-ACCESS-TIMESTAMP", stamp),
        ("OK-ACCESS-PASSPHRASE", change.passphrase or key.passphrase),
    ]
    if change.demo_header or key.demo:
        headers.append((DEMO_HEADER, "1"))
    kept = tuple(row for row in headers if row[0] != change.drop)
    sent = change.sent_query if change.sent_query is not None else query
    return OkxRequest("GET", path, sent, kept, b"", change.source_ip)


def public_request(path: str, params: Sequence[tuple[str, str]] = ()) -> OkxRequest:
    return OkxRequest("GET", path, encode_query(params))


JSON_CONTENT: Final = "application/json"
"""DOC L54115 (50006): a POST body is ``application/JSON``."""
EXP_TIME_HEADER: Final = "expTime"
"""DOC L2391-2395: the request header of the place-order deadline (milliseconds)."""


def signed_write(
    path: str,
    document: object,
    *,
    key: OkxKey,
    timestamp_ms: int,
    exp_time_ms: int | None = None,
    tamper: Tamper | None = None,
) -> OkxRequest:
    """A POST with a JSON body (sorted keys, no white space: the SafeBox's canonical form)
    signed as DOC L1850-1872 says (timestamp + "POST" + requestPath + body), with at most the one
    deviation ``tamper`` names (``drop`` may name Content-Type or expTime as well)."""
    change = tamper or Tamper()
    body = json_bytes(document)
    stamp = change.stamp if change.stamp is not None else iso_ms(timestamp_ms)
    secret = change.secret if change.secret is not None else key.secret
    sign = rest_signature(secret, stamp + "POST" + path, body)
    headers = [
        ("Content-Type", JSON_CONTENT),
        ("OK-ACCESS-KEY", change.api_key if change.api_key is not None else key.api_key),
        ("OK-ACCESS-SIGN", sign),
        ("OK-ACCESS-TIMESTAMP", stamp),
        ("OK-ACCESS-PASSPHRASE", change.passphrase or key.passphrase),
    ]
    if exp_time_ms is not None:
        headers.append((EXP_TIME_HEADER, str(exp_time_ms)))
    if change.demo_header or key.demo:
        headers.append((DEMO_HEADER, "1"))
    kept = tuple(row for row in headers if row[0] != change.drop)
    sent = change.sent_body if change.sent_body is not None else body
    return OkxRequest("POST", path, "", kept, sent, change.source_ip)


def ws_login_frame(
    key: OkxKey,
    timestamp_s: int,
    *,
    passphrase: str | None = None,
    secret: bytes | None = None,
) -> str:
    """DOC L1958-2040: {"op":"login","args":[{apiKey, passphrase, timestamp, sign}]}."""
    stamp = str(timestamp_s)
    sign = rest_signature(secret or key.secret, stamp + "GET" + WS_LOGIN_PATH)
    args = {
        "apiKey": key.api_key,
        "passphrase": passphrase or key.passphrase,
        "timestamp": stamp,
        "sign": sign,
    }
    return json_bytes({"op": "login", "args": [args]}).decode("utf-8")


def ws_op_frame(op: str, args: list[dict[str, str]], request_id: str | None = None) -> str:
    """DOC L2052-2090: {"id": .., "op": subscribe|unsubscribe, "args": [channel objects]}."""
    document: dict[str, object] = {"op": op, "args": args}
    if request_id is not None:
        document["id"] = request_id
    return json_bytes(document).decode("utf-8")
