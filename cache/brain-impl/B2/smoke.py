import json
import sys
import warnings

warnings.simplefilter("error")
sys.path.insert(0, r"C:/Users/NSDAA/CRYPTO-brain/src")
from decimal import Decimal as D

from trader_domain import brain_outputs as bo
from trader_domain import brain_pack as bp
from trader_domain.brain_catalog import ProviderId, Role
from trader_domain.brain_ids import cycle_id_of, request_id_of
from trader_domain.brain_wire import BrainCallRequest, CallPurpose
from trader_domain.candles import Timeframe
from trader_domain.contract_family import ContractFamily, ContractVenue
from trader_domain.market_quality import Reason, VerdictStatus

AS_OF = 1_792_000_800_000


def series(tf, n, price):
    if n == 0:
        return bp.BarSeries(timeframe=tf, status=bp.SeriesStatus.INSUFFICIENT_DATA, first_open_ms=None, rows=())
    ms = tf.milliseconds
    first = (AS_OF - AS_OF % ms) - n * ms
    p = D(price)
    rows = tuple((p, p + 1, p - 1, p, D("12.5")) for _ in range(n))
    return bp.BarSeries(timeframe=tf, status=bp.SeriesStatus.OK, first_open_ms=first, rows=rows)


def facts(symbol, mark, n=3):
    m = D(mark)
    return bp.SymbolFacts(
        symbol=symbol,
        family=ContractFamily.CRYPTO_PERPETUAL,
        venue=ContractVenue.USD_M,
        session=bp.PackSession.CONTINUOUS,
        book=bp.BookSection(bid=m - 1, ask=m + 1, bid_qty=D(3), ask_qty=D(4), spread_bps=D("0.3")),
        mark=bp.MarkSection(mark=m, index=m, band_low=m * D("0.95"), band_high=m * D("1.05"), tick_size=D("0.1")),
        funding=bp.FundingSection(rate=D("0.0001"), next_funding_ms=AS_OF + 3_600_000),
        quality=bp.QualitySection(verdict=VerdictStatus.PASS, reasons=()),
        bars=tuple(series(tf, n, mark) for tf in bp.PACK_TIMEFRAMES),
        stats=bp.SymbolStats(
            ret_1h=D("0.001"), ret_4h=D("-0.002"), ret_24h=D("0.01"), atr14_1h=D("120.5"),
            sigma_1h=D("0.004"), z24=D("1.2"), vol_ratio=D("1.1"), theta_1h=D("0.00172"),
            theta_4h=D("0.00344"), clim_1h=bp.ClassCounts(up=200, flat=300, down=220),
            clim_4h=bp.ClassCounts(up=50, flat=80, down=50),
        ),
        regime=bp.RegimeBucket.UP_NORMAL,
    )


pack = bp.EvidencePack.seal(as_of_exch_ms=AS_OF, symbols=[facts("BTCUSDT", "67000"), facts("ETHUSDT", "2500")])
print(pack.pack_ref, len(bp.pack_bytes(pack)), pack.sections[:4])
again = bp.EvidencePack.model_validate_json(bp.pack_bytes(pack))
print("roundtrip", again == pack)

cycle = cycle_id_of(AS_OF)
req = BrainCallRequest(
    request_id=request_id_of(cycle, Role.FORECASTER, ProviderId.CLAUDE_CLI, 0), cycle_id=cycle,
    role=Role.FORECASTER, purpose=CallPurpose.DECISION, output_schema_id="brain.forecast.v1",
    pack_sha256=bp.pack_sha256(pack), pack_ref=pack.pack_ref, system_text="s", user_text="u",
    model_id="m", account_id="acc_01JABCDEFGHJKMNPQRSTVWXYZ0", deadline_utc_ns=1)


def row(symbol, entry, stop, tp):
    return {
        "symbol": symbol, "status": "FORECAST", "abstain_reason": "NONE",
        "h1": {"up_pct": 40, "flat_pct": 35, "down_pct": 25},
        "h4": {"up_pct": 45, "flat_pct": 25, "down_pct": 30},
        "regime_view": "UPTREND",
        "plan": {"side": "LONG", "order_kind": "LIMIT", "entry": entry, "stop": stop, "take_profit": tp,
                 "timeframe": "1h", "max_hold_min": 240, "p_tp_first_pct": 55},
        "confidence_pct": 60, "rationale": "trend\nup\u202e", "invalidation": {"price": stop, "condition": "below"},
        "data_used": [f"{symbol}.stats", f"{symbol}.bars1h"],
    }


answer = {"schema_id": "brain.forecast.v1", "pack_hash": pack.pack_ref,
          "forecasts": [row("BTCUSDT", "66900", "66000", "68500"), row("ETHUSDT", "2490", "2400", "2600")]}
text = json.dumps(answer)
result = bo.parse_output(text, "brain.forecast.v1", req, pack)
print(type(result).__name__, getattr(result, "message", ""))
if isinstance(result, bo.Parsed):
    print(result.answer.forecasts[0].rationale, result.answer.forecasts[0].h1.probabilities())
    print(json.dumps(bo.structured_view(result.answer))[:200])

for label, raw, mode in [
    ("nan", text.replace('"confidence_pct": 60', '"confidence_pct": NaN', 1), bo.SchemaMode.NATIVE),
    ("dup", text.replace('{"schema_id"', '{"pack_hash": "x", "schema_id"', 1), bo.SchemaMode.NATIVE),
    ("number price", text.replace('"entry": "66900"', '"entry": 66900.5', 1), bo.SchemaMode.NATIVE),
    ("float int", text.replace('"confidence_pct": 60', '"confidence_pct": 60.0', 1), bo.SchemaMode.NATIVE),
    ("extra", text.replace('"side": "LONG"', '"side": "LONG", "note": "x"', 1), bo.SchemaMode.NATIVE),
    ("sum", text.replace('"up_pct": 40', '"up_pct": 60', 1), bo.SchemaMode.NATIVE),
    ("fence", "```json\n" + text + "\n```", bo.SchemaMode.EXTRACT),
    ("prose", "Here: " + text, bo.SchemaMode.EXTRACT),
    ("after", text + " ok", bo.SchemaMode.EXTRACT),
    ("deep", "[" * 10000, bo.SchemaMode.NATIVE),
    ("deep obj", "{" + '"a":[' * 5000, bo.SchemaMode.NATIVE),
    ("bom", "\ufeff" + text, bo.SchemaMode.NATIVE),
    ("bytes16", text.encode("utf-16-le"), bo.SchemaMode.NATIVE),
    ("wrong ref", text.replace(pack.pack_ref, "pk_0000000000000000"), bo.SchemaMode.NATIVE),
    ("far entry", text.replace('"entry": "66900"', '"entry": "62000"', 1), bo.SchemaMode.NATIVE),
    ("dev entry", text.replace('"entry": "66900"', '"entry": "65000"', 1).replace('"stop": "66000"', '"stop": "64000"', 1), bo.SchemaMode.NATIVE),
    ("bad ref", text.replace('"BTCUSDT.stats"', '"BTCUSDT.news"', 1), bo.SchemaMode.NATIVE),
    ("geometry", text.replace('"stop": "66000"', '"stop": "67000"', 1), bo.SchemaMode.NATIVE),
    ("big", "{" + " " * 70000 + "}", bo.SchemaMode.NATIVE),
]:
    r = bo.parse_output(raw, "brain.forecast.v1", req, pack, mode=mode)
    print(f"{label:12} {type(r).__name__:8} {getattr(r, 'reason', '')} | {getattr(r, 'message', '')}")

for sid in bo.OutputSchemaId:
    print(sid, len(bo.schema_bytes(sid)))
print(json.dumps(bo.ForecastV1.model_json_schema())[:600])
