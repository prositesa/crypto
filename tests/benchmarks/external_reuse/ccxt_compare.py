"""Offline CCXT/native seam comparisons, including the cost of required validation.

Run on Linux only. This harness imports the installed ccxt==4.5.94 package;
downloaded/extracted upstream functions are never used as a substitute. No send,
sign, credential, account or exchange-network operation is exercised.
"""

from __future__ import annotations

import argparse
import copy
import hashlib
import importlib
import importlib.metadata
import json
import random
import sys
from decimal import Context, Decimal, ROUND_UP, localcontext
from pathlib import Path
from typing import Any, Callable

ROOT = Path(__file__).resolve().parents[3]
FIXTURES = Path(__file__).with_name("ccxt") / "cases.json"
CCXT_VERSION = "4.5.94"
UPSTREAM_COMMIT = "b5c816c9e3e4aadb089584fc02080b96a52cf15a"
NATIVE_BASE = "62d262d470a7387896c45f2132e5ab33a9e0123b"


def _json_bytes(value: Any) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode("utf-8")


def _sha(value: Any) -> str:
    return hashlib.sha256(_json_bytes(value)).hexdigest()


def _decimal(value: Decimal | str) -> dict[str, str]:
    """Keep both exact numeric value and spelling; do not use context.normalize()."""
    number = value if isinstance(value, Decimal) else Decimal(value)
    wire = format(value, "f") if isinstance(value, Decimal) else value
    numeric = format(number, "f")
    if "." in numeric:
        numeric = numeric.rstrip("0").rstrip(".")
    if number.is_finite() and number == 0:
        numeric = "0"
    return {"numeric": numeric, "decimal_text": wire, "ascii_hex": wire.encode("ascii").hex()}


def _safe_value(value: Any) -> Any:
    if isinstance(value, Decimal):
        return {"decimal": str(value)}
    if isinstance(value, dict):
        return {str(k): _safe_value(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_safe_value(v) for v in value]
    return value


def _capture(
    call: Callable[[], Any],
    *,
    business_rejections: tuple[type[Exception], ...] = (),
) -> dict[str, Any]:
    rejection_types = (ValueError, ArithmeticError, AssertionError) + business_rejections
    try:
        return {"status": "OK", "value": _safe_value(call())}
    except rejection_types as error:
        return {"status": "REJECTED", "exception": type(error).__name__}


def _semantic(value: Any) -> Any:
    """Exception wording is not the public contract; rejection and outputs are."""
    if isinstance(value, dict):
        return {k: _semantic(v) for k, v in value.items() if k != "exception"}
    if isinstance(value, list):
        return [_semantic(v) for v in value]
    return value


def _parity(native: list[Any], other: list[Any], ids: list[str], *, fields: tuple[str, ...] = ()) -> dict[str, Any]:
    def projected(value: Any) -> Any:
        return {field: value[field] for field in fields} if fields else _semantic(value)

    differences = [
        {"case": case_id, "native": before, "candidate": after}
        for case_id, before, after in zip(ids, native, other, strict=True)
        if projected(before) != projected(after)
    ]
    return {
        "cases": len(ids),
        "compared_fields": list(fields) if fields else "full_semantic_output",
        "matched": len(ids) - len(differences),
        "mismatch_count": len(differences),
        "equivalent_on_measured_cases": not differences,
        "differences": differences,
    }


def _precision_cases(manifest: dict[str, Any], seed: int) -> list[dict[str, Any]]:
    cases = copy.deepcopy(manifest["precision"])
    rng = random.Random(seed)
    for index in range(64):
        # At most 23 significant digits, inside the native 40-digit input domain.
        step = Decimal(rng.choice(("0.00000001", "0.001", "0.05", "0.5", "1", "1000")))
        with localcontext(Context(prec=400)):
            value = step * Decimal(rng.randrange(1, 10**12)) + step * Decimal(rng.randrange(1000)) / 1000
        cases.append({
            "id": f"seed-{seed}-{index}",
            "operation": rng.choice(("floor", "down", "up")),
            "value": str(value),
            "step": str(step),
        })
    return cases


def _typed(value: Any, kind: str = "decimal") -> Any:
    if kind == "str":
        return str(value)
    if kind == "float":
        return float(value)  # Deliberately invalid input, exercised equally in both arms.
    if kind == "bool":
        return bool(value)
    return Decimal(value)


def _precision_arms(runtime: dict[str, Any], cases: list[dict[str, Any]], hostile: bool) -> dict[str, Callable[[], Any]]:
    money = runtime["money"]
    precision = runtime["precision"]
    # Same private precision as native risk_money._EXACT; this is adapter cost.
    adapter_context = Context(prec=10 * runtime["decimal_max_digits"])

    def native(value: Any, step: Decimal, operation: str) -> Decimal:
        if operation == "floor":
            return money.floor_to_step(value, step)
        direction = money.TickRounding.UP if operation == "up" else money.TickRounding.DOWN
        return money.price_on_tick(value, step, direction)

    def raw(value: Any, step: Decimal, operation: str) -> str:
        del operation
        # TRUNCATE alone is a floor only for nonnegative inputs, not directional ceil.
        return precision.decimal_to_precision(value, precision.TRUNCATE, step, precision.TICK_SIZE)

    def hybrid(value: Any, step: Decimal, operation: str) -> Decimal:
        if not isinstance(value, Decimal) or not value.is_finite():
            raise ValueError("finite Decimal required")
        if not isinstance(step, Decimal) or not step.is_finite() or step <= 0:
            raise ValueError("positive finite Decimal step required")
        if value < 0 or (operation != "floor" and value == 0):
            raise ValueError("value outside native operation domain")
        with localcontext(adapter_context) as context:
            result = Decimal(precision.decimal_to_precision(value, precision.TRUNCATE, step, precision.TICK_SIZE))
            if operation == "up" and result < value:
                result += step
            # Preserve the native Decimal quantum/spelling, including a zero result.
            return context.quantize(result, step)

    def arm(function: Callable[[Any, Decimal, str], Any]) -> Callable[[], Any]:
        def batch() -> list[Any]:
            result = []
            for case in cases:
                value = _typed(case["value"], case.get("value_kind", "decimal"))
                step = _typed(case["step"], case.get("step_kind", "decimal"))
                context = Context(prec=5, rounding=ROUND_UP) if hostile else Context(prec=28)
                with localcontext(context) as active:
                    signature = (active.prec, active.rounding, tuple(active.traps.items()))
                    observed = _capture(lambda: _decimal(function(value, step, case["operation"])))
                    observed["ambient_context_unchanged"] = signature == (
                        active.prec, active.rounding, tuple(active.traps.items())
                    )
                result.append(observed)
            return result
        return batch

    return {"native": arm(native), "ccxt_raw": arm(raw), "ccxt_contract_adapter": arm(hybrid)}


def _candle_cases(manifest: dict[str, Any], seed: int) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    source = ROOT / manifest["candle_source"]
    document = json.loads(source.read_text(encoding="utf-8"))
    payload = document["body"]
    normal = {"id": "captured-10", "payload": payload, "limit": 10}
    large = copy.deepcopy(normal)
    large["id"], large["limit"] = "same-capture-expanded-300", 300
    newest = int(payload["data"][0][0])
    large["payload"]["data"] = []
    for index in range(300):
        row = copy.deepcopy(payload["data"][index % len(payload["data"])])
        row[0] = str(newest - 60_000 * index)
        large["payload"]["data"].append(row)
    cases = [normal, large]
    rng = random.Random(seed)
    for fault in manifest["candle_faults"]:
        case = copy.deepcopy(normal)
        case["id"] = fault
        row = case["payload"]["data"][rng.randrange(10)]
        if fault == "nan-price":
            row[1] = "NaN"
        elif fault == "float-price":
            row[1] = 82245.2
        elif fault == "negative-volume":
            row[5] = "-1"
        elif fault == "wrong-confirm":
            row[8] = "unknown"
        elif fault == "missing-confirm":
            row.pop()
        elif fault == "duplicate-time":
            case["payload"]["data"][1][0] = case["payload"]["data"][0][0]
        elif fault == "bad-high":
            row[2] = "0.01"
        elif fault == "unaligned-time":
            row[0] = str(int(row[0]) + 1)
        elif fault == "not-success":
            case["payload"]["code"] = "50004"
        elif fault == "not-array":
            case["payload"]["data"] = {}
        elif fault == "non-ascii-number":
            row[1] = "１２３"
        elif fault == "too-many-digits":
            row[1] = "9" * 41
        cases.append(case)
    return cases, {
        "path": manifest["candle_source"],
        "sha256": hashlib.sha256(source.read_bytes()).hexdigest(),
        "capture_header": document["header"],
        "expansion": "300 copies with aligned descending timestamps; values/confirm preserved",
        "fault_seed": seed,
    }


def _candle_arms(runtime: dict[str, Any], cases: list[dict[str, Any]]) -> dict[str, Callable[[], Any]]:
    parser = runtime["okx_parser"]
    checks = runtime["okx_checks"]
    candles = runtime["candles"]
    exchange = runtime["exchange"]
    market = {"type": "swap", "swap": True, "inverse": False, "linear": True, "contract": True}

    def normalized(row: Any) -> tuple[Any, ...]:
        return (row.start_ms, *[str(getattr(row, name)) for name in (
            "open", "high", "low", "close", "volume_contracts", "volume_coin", "volume_quote"
        )], row.confirmed)

    def native(case: dict[str, Any]) -> list[Any]:
        rows = parser.parse_candles(case["payload"], timeframe=candles.Timeframe.M1, requested_limit=case["limit"])
        return [normalized(row) for row in rows]

    def raw(case: dict[str, Any]) -> list[Any]:
        # Real CCXT seam, explicitly not full native contract or a valid substitution.
        return [exchange.parse_ohlcv(row, market) for row in reversed(case["payload"]["data"])]

    def hybrid(case: dict[str, Any]) -> list[Any]:
        # Retained validation is timed, not precomputed away. No native candle parser call.
        parser.check_limit(case["limit"], runtime["candle_limit_max"])
        rows = checks.envelope(case["payload"])
        if len(rows) > case["limit"]:
            raise ValueError("more than requested")
        result = []
        previous = None
        for value in reversed(rows):
            row = checks.as_array(value, "candle")
            if len(row) != 9 or type(row[-1]) is not str or row[-1] not in {"0", "1"}:
                raise ValueError("wrong candle shape")
            timestamp = checks.integer_value(row[0], "ts")
            if candles.bucket_open_ms(timestamp, candles.Timeframe.M1) != timestamp:
                raise ValueError("unaligned candle")
            numbers = tuple(checks.decimal_value(item, "candle.value") for item in row[1:-1])
            opening, high, low, close = numbers[:4]
            if not 0 < low <= min(opening, close) <= max(opening, close) <= high:
                raise ValueError("inconsistent OHLC")
            if previous is not None and timestamp <= previous:
                raise ValueError("not newest first")
            common = exchange.parse_ohlcv(row, market)
            result.append(parser.OkxCandle(
                timestamp, *common[1:5], numbers[4], common[5], numbers[6], row[8] == "1"
            ))
            previous = timestamp
        return [normalized(row) for row in tuple(result)]

    def arm(function: Callable[[dict[str, Any]], Any]) -> Callable[[], Any]:
        return lambda: [
            _capture(
                lambda case=case: function(case),
                business_rejections=(checks.ParseFailure,),
            )
            for case in cases
        ]

    return {"native": arm(native), "ccxt_raw": arm(raw), "ccxt_contract_adapter": arm(hybrid)}


def _project_ccxt_error(errors: Any, error: Exception) -> str:
    if isinstance(error, errors.RateLimitExceeded):
        return "RATE_LIMITED"
    if isinstance(error, (errors.AuthenticationError, errors.PermissionDenied, errors.InvalidNonce)):
        return "AUTH_OR_CLOCK"
    if isinstance(error, (errors.RequestTimeout, errors.NetworkError)):
        return "INDETERMINATE"
    if isinstance(error, (errors.InvalidOrder, errors.InsufficientFunds, errors.BadRequest)):
        return "REJECTED"
    return "INDETERMINATE"


def _error_arms(runtime: dict[str, Any], cases: list[dict[str, Any]]) -> dict[str, Callable[[], Any]]:
    exchange = runtime["exchange"]
    classifier = runtime["okx_outcomes"].classify_okx_write
    operation = runtime["write_operation"].ORDER_NEW
    errors = runtime["ccxt_errors"]

    def native(case: dict[str, Any]) -> str:
        return classifier(operation, case["http_status"], case["body"]).outcome_class.value

    def upstream(case: dict[str, Any]) -> dict[str, str]:
        try:
            payload = json.loads(case["body"], parse_float=Decimal)
            exchange.handle_errors(case["http_status"], "synthetic", "https://offline.invalid", "POST", {}, case["body"], payload, {}, None)
            observed = "NO_EXCEPTION"
            projected = "NO_DECISION"
        except errors.BaseError as error:
            observed = type(error).__name__
            projected = _project_ccxt_error(errors, error)
        except (ValueError, TypeError, AttributeError) as error:
            observed = type(error).__name__
            projected = "INDETERMINATE"
        return {"class": projected, "observed": observed}

    def raw() -> list[Any]:
        return [upstream(case) for case in cases]

    def retained_policy() -> list[Any]:
        # Honest hybrid control: actual CCXT + full native policy retained, not a deletion.
        return [{"class": (upstream(case), native(case))[1]} for case in cases]

    return {"native": lambda: [{"class": native(case)} for case in cases], "ccxt_raw": raw, "ccxt_retained_native_policy": retained_policy}


def run_http_error_probe() -> dict[str, Any]:
    """Once-only functional probe of actual CCXT.fetch, not a new timing campaign."""
    import requests
    from requests.adapters import BaseAdapter

    class Replies(BaseAdapter):
        case: dict[str, Any]
        calls = 0

        def send(self, request: Any, **kwargs: Any) -> Any:
            del kwargs
            if request.url != "https://offline.invalid/ccxt-error-probe":
                raise AssertionError("Unexpected offline probe URL")
            self.calls += 1
            if self.case["id"] == "sent-no-response":
                raise requests.exceptions.ReadTimeout("synthetic SENT read timeout", request=request)
            response = requests.Response()
            response.status_code, response.reason = self.case["http_status"], "SYNTHETIC"
            response._content = self.case["body"].encode("utf-8")
            response.url, response.request = request.url, request
            response.headers["Content-Type"] = "application/json"
            return response

        def close(self) -> None:
            pass  # No sockets or files were opened by this adapter.

    manifest = json.loads(FIXTURES.read_text(encoding="utf-8"))
    cases = copy.deepcopy(manifest["write_outcomes"])
    for case in cases:
        case["body"] = case.get("raw_body", json.dumps(case.get("payload"), separators=(",", ":")))
    original = _sha(cases)
    runtime = _runtime()
    exchange, errors = runtime["exchange"], runtime["ccxt_errors"]
    exchange.session.close()
    exchange.session = requests.Session()
    exchange.session.trust_env = False
    adapter = Replies()
    exchange.session.mount("https://", adapter)
    exchange.session.mount("http://", adapter)
    native = [{"class": case["expected"]} for case in cases]
    observations = []
    try:
        diagnostic = _error_arms(runtime, cases)["ccxt_raw"]()
        for case in cases:
            adapter.case = case
            try:
                # Unbound lookup calls installed library.fetch, not our no-network instance stub.
                value = type(exchange).fetch(exchange, "https://offline.invalid/ccxt-error-probe", "POST", {"Content-Type": "application/json"}, "{}")
                observation = {"class": "NO_DECISION", "observed": "NO_EXCEPTION", "returned_type": type(value).__name__}
            except errors.BaseError as error:
                observation = {"class": _project_ccxt_error(errors, error), "observed": type(error).__name__}
            observations.append(observation)
    finally:
        exchange.close()
    unchanged = original == _sha(cases)
    return {
        "schema_version": 1, "component": "ccxt-http-errors-only", "case_count": len(cases),
        "status": "MEASURED" if unchanged and adapter.calls == len(cases) else "INVALID_INPUT_OR_HTTP_CONTROL",
        "library_version": runtime["version"], "input_sha256": original,
        "http_adapter_calls": adapter.calls, "actual_network_calls": 0, "signing_calls": 0,
        "case_ids": [case["id"] for case in cases], "cases": cases,
        "native_baseline": "Existing validated native fixture goldens reused; native/hybrid timings not replayed",
        "native": native, "http_fetch_observations": observations,
        "outcome_projection_comparison": _parity(native, observations, [case["id"] for case in cases], fields=("class",)),
        "handle_errors_diagnostic": {"eligible": False, "reason": "Excludes HTTP/transport layer; no exception is no decision", "observations": diagnostic},
        "limits": "Functional HTTP/error layer only; no ACK-envelope validation, retry/send semantics, order lifecycle, engine reliability score or performance winner",
        "no_exception_policy": "NO_DECISION until a separately validated successful ACK contract; never inferred ACCEPTED",
        "comparisons": [],
    }


def _runtime() -> dict[str, Any]:
    if sys.platform != "linux":
        raise RuntimeError("Product comparisons run on Linux only")
    version = importlib.metadata.version("ccxt")
    if version != CCXT_VERSION:
        raise RuntimeError(f"Required ccxt=={CCXT_VERSION}; installed {version}")
    ccxt = importlib.import_module("ccxt")
    exchange = ccxt.okx({"enableRateLimit": False, "trust_env": False})
    exchange.number = Decimal

    def no_network(*args: Any, **kwargs: Any) -> Any:
        del args, kwargs
        raise AssertionError("Network/request/sign operations are forbidden in this benchmark")

    # Parse/handle_errors remain the installed library's actual bound implementations.
    for name in ("fetch", "request", "sign", "fetch2", "load_markets"):
        setattr(exchange, name, no_network)
    model = importlib.import_module("trader_domain.exchange_models")
    endpoint = importlib.import_module("trader.adapters.okx.endpoints")
    return {
        "version": version,
        "exchange": exchange,
        "precision": importlib.import_module("ccxt.base.decimal_to_precision"),
        "ccxt_errors": importlib.import_module("ccxt.base.errors"),
        "money": importlib.import_module("trader_domain.risk_money"),
        "decimal_max_digits": model.DECIMAL_MAX_DIGITS,
        "okx_parser": importlib.import_module("trader.adapters.okx.parse_market"),
        "okx_checks": importlib.import_module("trader.adapters.okx.parsing"),
        "candles": importlib.import_module("trader_domain.candles"),
        "candle_limit_max": endpoint.CANDLE_LIMIT_MAX,
        "okx_outcomes": importlib.import_module("trader.adapters.okx.outcomes"),
        "write_operation": importlib.import_module("trader_domain.venue_write_binding").WriteOperation,
    }


def run(*, samples: int = 9, loops: int = 100, warmup: int = 10, seed: int = 213) -> dict[str, Any]:
    """Return a JSON-safe report; a measured mismatch never becomes a faster winner."""
    from tests.benchmarks.external_reuse.common import compare, environment

    manifest = json.loads(FIXTURES.read_text(encoding="utf-8"))
    precision = _precision_cases(manifest, seed)
    candles, candle_source = _candle_cases(manifest, seed)
    errors = copy.deepcopy(manifest["write_outcomes"])
    for case in errors:
        case["body"] = case.get("raw_body", json.dumps(case.get("payload"), separators=(",", ":")))
    all_inputs = {"precision": precision, "candles": candles, "errors": errors}
    original_digest = _sha(all_inputs)
    rows = []
    native_failures = []
    environment_before = environment()
    runtime = _runtime()

    def add(seam: str, cases: list[dict[str, Any]], arms: dict[str, Callable[[], Any]], *, external: str, unit: str) -> None:
        snapshots = {name: function() for name, function in arms.items()}
        ids = [case["id"] for case in cases]
        fields = ("class",) if seam == "okx_sent_write_outcomes" else ()
        equivalence = {name: _parity(snapshots["native"], value, ids, fields=fields) for name, value in snapshots.items() if name != "native"}
        eligibility = {name: parity["equivalent_on_measured_cases"] and name == external for name, parity in equivalence.items()}
        measurements = compare(arms, samples=samples, loops=loops, warmup=warmup)
        rows.append({
            "seam": seam, "unit": unit, "units_per_call": len(cases),
            "case_ids": ids, "input_sha256": _sha(cases),
            "snapshots": snapshots, "parity": equivalence,
            "eligible_for_performance_comparison_on_measured_contract": eligibility,
            "timing": measurements,
            "winner": "UNDECIDED; timing cannot select a non-equivalent arm or prove production readiness",
        })
        for case, actual in zip(cases, snapshots["native"], strict=True):
            if seam.startswith("precision") and "expected" in case:
                expected = {"status": "OK", "value": _decimal(case["expected"]), "ambient_context_unchanged": True}
                if _semantic(actual) != expected:
                    native_failures.append({"seam": seam, "case": case["id"], "expected": expected, "actual": actual})
            if seam.startswith("precision") and case.get("reject") and actual["status"] != "REJECTED":
                native_failures.append({"seam": seam, "case": case["id"], "expected": "REJECTED", "actual": actual})
            if seam == "okx_sent_write_outcomes" and actual["class"] != case["expected"]:
                native_failures.append({"seam": seam, "case": case["id"], "expected": case["expected"], "actual": actual})
            if seam.endswith("faults") and actual["status"] != "REJECTED":
                native_failures.append({"seam": seam, "case": case["id"], "expected": "REJECTED", "actual": actual})

    try:
        for hostile in (False, True):
            add("precision_hostile_context" if hostile else "precision_normal_context", precision, _precision_arms(runtime, precision, hostile), external="ccxt_contract_adapter", unit="rounding operation")
        for selected, name in ((candles[:1], "okx_candles_10"), (candles[1:2], "okx_candles_300"), (candles[2:], "okx_candles_faults")):
            add(name, selected, _candle_arms(runtime, selected), external="ccxt_contract_adapter", unit="raw REST response page")
        add("okx_sent_write_outcomes", errors, _error_arms(runtime, errors), external="", unit="sent response/fault classification")
    finally:
        runtime["exchange"].close()

    unchanged = original_digest == _sha(all_inputs)
    module_files = {}
    for name in ("ccxt", "ccxt.base.decimal_to_precision", "ccxt.okx"):
        module = importlib.import_module(name)
        path = Path(module.__file__)
        module_files[name] = {"path": str(path), "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}
    return {
        "schema_version": 1,
        "component": "ccxt",
        "status": "MEASURED" if unchanged and not native_failures else "INVALID_NATIVE_CONTROL_OR_INPUT_MUTATION",
        "native_reference_base": NATIVE_BASE,
        "environment_before": environment_before,
        "environment_after": environment(),
        "library": {"name": "ccxt", "version": runtime["version"], "license": "MIT", "pinned_upstream_commit": UPSTREAM_COMMIT, "imported_files": module_files},
        "policy": {"offline": True, "private_or_signing_calls": 0, "same_inputs_per_arm": True, "input_unchanged": unchanged, "seed": seed, "warm_imports_and_warm_data": True, "validation_and_normalization_timed": True, "production_readiness_proven": False, "live_order_or_recovery_test": False},
        "fairness": [
            "Raw CCXT arms implement a smaller/different contract; they cannot win a native-contract comparison.",
            "The precision adapter includes finite/type checks, private Decimal context, directional rounding and exact output spelling.",
            "The candle adapter retains all nine fields, strict validation, ordering and OkxCandle DTO construction/serialization; no native candle parser is called by this arm.",
            "Error hybrid deliberately retains the complete native write policy; this is an overhead/control result, not a code-removal candidate.",
            "Python allocation peaks do not include native-library allocations, process RSS or whole-router resource cost.",
            "REST/network latency, permission, persistent state, fills, signing and whole-engine restart behavior are outside these pure seams.",
        ],
        "fixtures": {"manifest": str(FIXTURES.relative_to(ROOT)), "sha256": hashlib.sha256(FIXTURES.read_bytes()).hexdigest(), "all_inputs_sha256": original_digest, "candle_source": candle_source},
        "native_control_failures": native_failures,
        "comparisons": rows,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--samples", type=int, default=9)
    parser.add_argument("--loops", type=int, default=100)
    parser.add_argument("--warmup", type=int, default=10)
    parser.add_argument("--seed", type=int, default=213)
    parser.add_argument("--errors-only", action="store_true", help="Once-only full HTTP/error-layer functional probe; reuse existing timings")
    args = parser.parse_args()
    if not args.errors_only and (args.samples < 3 or args.loops < 1 or args.warmup < 0):
        parser.error("at least three samples, positive loops and nonnegative warmup required")
    result = run_http_error_probe() if args.errors_only else run(samples=args.samples, loops=args.loops, warmup=args.warmup, seed=args.seed)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, ensure_ascii=True, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"component": "ccxt", "status": result["status"], "output": str(args.output), "comparisons": len(result["comparisons"])}))
    return 0 if result["status"] == "MEASURED" else 1


if __name__ == "__main__":
    sys.path.insert(0, str(ROOT))
    sys.path.insert(0, str(ROOT / "src"))
    raise SystemExit(main())
