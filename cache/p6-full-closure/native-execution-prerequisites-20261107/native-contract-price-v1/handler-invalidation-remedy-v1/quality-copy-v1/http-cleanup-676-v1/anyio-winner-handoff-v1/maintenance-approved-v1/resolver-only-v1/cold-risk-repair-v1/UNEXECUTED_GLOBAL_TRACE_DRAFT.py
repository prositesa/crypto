"""Finite DATA from the original cold risk gate frames; never a verdict provider."""

import sys
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from decimal import Decimal
from enum import Enum
from hashlib import sha256
from pathlib import Path
from types import CodeType, FrameType, FunctionType
from typing import cast

_SOURCE_SHA256 = "fd69452270433d1a975246f19382b153bb6388289cb83e6520359be2d9102b8f"
_MAX_ROWS = 64
type Trace = Callable[[FrameType, str, object], Trace | None]


def _scalar(value: object) -> object:
    if value is None or type(value) in (bool, int, str):
        return value
    if type(value) is Decimal:
        return str(value)
    if isinstance(value, Enum):
        return _scalar(object.__getattribute__(value, "_value_"))
    raise TypeError("risk observation requires a primitive field")


def _field(value: object, name: str) -> object:
    """Read a named field of already-consumed DATA, never a market/clock getter."""
    return object.__getattribute__(value, name)


def _fields(value: object, names: tuple[str, ...]) -> dict[str, object]:
    if value is None:
        return {"present": False}
    return {"present": True, **{name: _scalar(_field(value, name)) for name in names}}


def _consumed(gate: object) -> dict[str, object]:
    inputs = _field(gate, "inputs")
    policy = _field(gate, "policy")
    settings = _field(gate, "settings")
    market = _field(gate, "market")
    liquidity = None if market is None else _field(market, "liquidity")
    report: dict[str, object] = {
        "now_utc_ns": _scalar(_field(inputs, "now_utc_ns")),
        "spec": _fields(_field(gate, "spec"), ("as_of_utc_ns", "onboard_ms")),
        "market_present": market is not None,
        "mark": _fields(
            None if market is None else _field(market, "mark"),
            ("as_of_utc_ns", "funding_rate"),
        ),
        "book_bounds": _fields(
            _field(policy, "book_terms"), ("max_price_age_ns", "max_account_age_ns")
        ),
        "gate_bounds": _fields(
            settings,
            (
                "depth_snapshot_max_age_ns",
                "operating_max_age_ns",
                "instrument_max_age_ns",
                "fee_max_age_ns",
                "bracket_max_age_ns",
            ),
        ),
    }
    if liquidity is not None:
        report["liquidity_source"] = _scalar(_field(liquidity, "source"))
        for name in ("volume", "top", "depth"):
            names = ("as_of_utc_ns", "band_fraction") if name == "depth" else ("as_of_utc_ns",)
            report[name] = _fields(_field(liquidity, name), names)
    return report


def _nested(code: CodeType, name: str) -> CodeType:
    matches = [item for item in code.co_consts if type(item) is CodeType and item.co_name == name]
    if len(matches) != 1:
        raise ValueError("original risk code declaration is not unique")
    return matches[0]


def _original_codes() -> dict[str, CodeType]:
    from trader_domain import risk_evaluate  # noqa: PLC0415 -- Same module already used by the actual cold risk command.

    filename = risk_evaluate.__file__
    if filename is None:
        raise ValueError("original risk source file is unavailable")
    raw = Path(filename).read_bytes()
    if sha256(raw).hexdigest() != _SOURCE_SHA256:
        raise ValueError("original risk source identity changed")
    compiled = compile(raw.decode("utf-8"), filename, "exec", dont_inherit=True)
    expected = _nested(compiled, "_GateRun")
    declaration = vars(risk_evaluate)["_GateRun"]
    codes: dict[str, CodeType] = {}
    for name in ("require", "fresh", "run"):
        function = vars(declaration)[name]
        if (
            type(function) is not FunctionType
            or function.__globals__ is not vars(risk_evaluate)
            or function.__code__ != _nested(expected, name)
        ):
            raise ValueError("original risk gate function identity changed")
        codes[name] = function.__code__
    return codes


def _caller(frame: FrameType) -> dict[str, object]:
    caller = frame.f_back
    if caller is None:
        raise ValueError("original risk caller frame is unavailable")
    return {
        "function": caller.f_code.co_qualname,
        "line": caller.f_lineno,
        "file": "src/trader_domain/risk_evaluate.py",
        "local_presence": {
            name: caller.f_locals[name] is not None
            for name in ("account", "facts", "fees", "mark", "table", "volume", "top", "depth")
            if name in caller.f_locals
        },
    }


@contextmanager
def observe_risk_gates() -> Iterator[dict[str, object]]:
    """Observe only original gate frames on the cold command's own thread."""
    codes = _original_codes()
    previous = sys.gettrace()
    if previous is not None:
        raise ValueError("cold risk observation cannot replace an existing tracer")
    rows: list[dict[str, object]] = []
    counts = dict.fromkeys(codes, 0)
    errors: list[str] = []
    report: dict[str, object] = {
        "format": "test.cold-risk-gate-observation.v1",
        "source_sha256": _SOURCE_SHA256,
        "rows": rows,
        "frame_counts": counts,
        "errors": errors,
        "valid": False,
    }

    def record(frame: FrameType, event: str, value: object) -> None:
        name = next((key for key, code in codes.items() if frame.f_code is code), None)
        if name is None:
            return
        frame.f_trace_lines = False
        frame.f_trace_opcodes = False
        if event == "call":
            counts[name] += 1
        locals_ = frame.f_locals
        row: dict[str, object] | None = None
        if (
            name == "require"
            and event == "call"
            and (locals_["condition"] is False or locals_["condition"] is None)
        ):
            row = {
                "kind": "require_false",
                "condition": _scalar(locals_["condition"]),
                "code": _scalar(locals_["code"]),
            }
        elif name == "fresh" and event == "return" and value is False:
            row = {
                "kind": "fresh_false",
                "at": _scalar(locals_["at"]),
                "maximum": _scalar(locals_["maximum"]),
            }
        elif name == "run" and event == "return" and value is not None:
            gate_codes = _field(value, "codes")
            if type(gate_codes) is not tuple or len(gate_codes) > _MAX_ROWS:
                raise ValueError("original gate report has an unexpected code shape")
            row = {
                "kind": "gate_report",
                "codes": [_scalar(code) for code in cast("tuple[object, ...]", gate_codes)],
            }
        if row is not None:
            if len(rows) >= _MAX_ROWS:
                raise ValueError("cold risk observation exceeded its finite row bound")
            row["caller"] = _caller(frame)
            row["consumed"] = _consumed(locals_["self"])
            rows.append(row)

    def trace(frame: FrameType, event: str, value: object) -> Trace | None:
        if not any(frame.f_code is code for code in codes.values()):
            return None
        try:
            record(frame, event, value)
        except Exception as error:  # noqa: BLE001 -- Record diagnostic failure without replacing the subject's exception/result.
            if not errors:
                errors.append(type(error).__name__)
            return None
        return trace

    sys.settrace(trace)
    try:
        yield report
    finally:
        report["trace_owned_at_exit"] = sys.gettrace() is trace
        sys.settrace(previous)
        report["trace_restored"] = sys.gettrace() is previous
        report["valid"] = (
            not errors
            and all(count > 0 for count in counts.values())
            and report["trace_owned_at_exit"] is True
            and report["trace_restored"] is True
        )
