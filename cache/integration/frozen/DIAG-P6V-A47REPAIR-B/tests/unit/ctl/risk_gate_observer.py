"""Finite DATA from the original cold risk gate frames; never a verdict provider."""

import sys
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from decimal import Decimal
from enum import Enum
from hashlib import sha256
from pathlib import Path
from threading import get_ident
from types import CodeType, FrameType, FunctionType
from typing import cast

_SOURCE_SHA256 = "fd69452270433d1a975246f19382b153bb6388289cb83e6520359be2d9102b8f"
_MAX_ROWS = 64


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


@dataclass
class _Observer:
    codes: dict[str, CodeType]
    rows: list[dict[str, object]] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    counts: dict[str, int] = field(init=False)
    owner_thread: int = field(default_factory=get_ident)

    def __post_init__(self) -> None:
        self.counts = dict.fromkeys(self.codes, 0)

    def record(self, frame: FrameType, code: CodeType, event: str, value: object) -> None:
        if frame.f_code is not code or get_ident() != self.owner_thread:
            raise ValueError("cold risk callback is not the original frame/thread")
        name = next((key for key, code_ in self.codes.items() if code is code_), None)
        if name is None:
            raise ValueError("cold risk callback is outside the original code set")
        if event == "call":
            self.counts[name] += 1
        row = self.event_row(frame, name, event, value)
        if row is not None:
            if len(self.rows) >= _MAX_ROWS:
                raise ValueError("cold risk observation exceeded its finite row bound")
            row["caller"] = _caller(frame)
            row["consumed"] = _consumed(frame.f_locals["self"])
            self.rows.append(row)

    @staticmethod
    def event_row(
        frame: FrameType, name: str, event: str, value: object
    ) -> dict[str, object] | None:
        locals_ = frame.f_locals
        if (
            name == "require"
            and event == "call"
            and (locals_["condition"] is False or locals_["condition"] is None)
        ):
            return {
                "kind": "require_false",
                "condition": _scalar(locals_["condition"]),
                "code": _scalar(locals_["code"]),
            }
        if name == "fresh" and event == "return" and value is False:
            return {
                "kind": "fresh_false",
                "at": _scalar(locals_["at"]),
                "maximum": _scalar(locals_["maximum"]),
            }
        if name == "run" and event == "return" and value is not None:
            gate_codes = _field(value, "codes")
            if type(gate_codes) is not tuple or len(gate_codes) > _MAX_ROWS:
                raise ValueError("original gate report has an unexpected code shape")
            return {
                "kind": "gate_report",
                "codes": [_scalar(code) for code in cast("tuple[object, ...]", gate_codes)],
            }
        return None

    def observed(self, frame: FrameType, code: CodeType, event: str, value: object) -> None:
        try:
            self.record(frame, code, event, value)
        except Exception as error:  # noqa: BLE001 -- Record diagnostic failure without replacing the subject's exception/result.
            if not self.errors:
                self.errors.append(type(error).__name__)

    def entered(self, code: CodeType, _offset: int) -> None:
        self.observed(sys._getframe(1), code, "call", None)

    def returned(self, code: CodeType, _offset: int, value: object) -> None:
        self.observed(sys._getframe(1), code, "return", value)


@contextmanager
def observe_risk_gates() -> Iterator[dict[str, object]]:
    """Observe only original gate frames on the cold command's own thread."""
    codes = _original_codes()
    monitor = sys.monitoring
    before_tools = tuple(monitor.get_tool(number) for number in range(6))
    tool = next(number for number, owner in enumerate(before_tools) if owner is None)
    observer = _Observer(codes)
    report: dict[str, object] = {
        "format": "test.cold-risk-gate-observation.v1",
        "source_sha256": _SOURCE_SHA256,
        "rows": observer.rows,
        "frame_counts": observer.counts,
        "errors": observer.errors,
        "valid": False,
        "limits": "Local original-Code monitoring; overhead, no performance qualification.",
    }
    monitor.use_tool_id(tool, "cold-risk-original-gate-facts")
    try:
        if monitor.get_events(tool) != 0:
            raise ValueError("cold risk observation requires no global events")
        assert monitor.register_callback(tool, monitor.events.PY_START, observer.entered) is None
        assert monitor.register_callback(tool, monitor.events.PY_RETURN, observer.returned) is None
        for code in codes.values():
            monitor.set_local_events(tool, code, monitor.events.PY_START | monitor.events.PY_RETURN)
        yield report
    finally:
        report["global_events_unchanged"] = monitor.get_events(tool) == 0
        for code in codes.values():
            monitor.set_local_events(tool, code, 0)
        for event in (monitor.events.PY_START, monitor.events.PY_RETURN):
            monitor.register_callback(tool, event, None)
        monitor.free_tool_id(tool)
        report["tool_owners_restored"] = (
            tuple(monitor.get_tool(number) for number in range(6)) == before_tools
        )
        report["valid"] = (
            not observer.errors
            and all(count > 0 for count in observer.counts.values())
            and report["global_events_unchanged"] is True
            and report["tool_owners_restored"] is True
        )
