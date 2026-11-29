"""Passive guard operands from the original selected intake; no new fact reads.

The central diagnostic plugin alone registers exact local monitoring events and
provides the original frame/return. No product method is called by the observer.
All rows contain bounded primitive copies; no frame or financial source is held.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Mapping
    from types import CodeType, FrameType

_ROW_CAP = 96
_FAULT_CAP = 8
_TEXT_CAP = 512
_ITEMS_CAP = 32


def _field(value: object, name: str) -> object:
    # Read only the declared dataclass/model DATA fields named below, never properties.
    return object.__getattribute__(value, name)


def _text(value: object) -> str:
    if type(value) is not str:
        raise TypeError("diagnostic text DATA required")
    if len(value) > _TEXT_CAP:
        raise OverflowError("diagnostic text cap")
    return value


def _enum_text(value: object) -> str:
    # Enum's already stored literal; do not call str(), .value or a product getter.
    return _text(_field(value, "_value_"))


def _texts(values: object, *, enums: bool = False) -> list[str]:
    if type(values) is not tuple:
        raise TypeError("diagnostic tuple DATA required")
    if len(values) > _ITEMS_CAP:
        raise OverflowError("diagnostic tuple cap")
    return [_enum_text(value) if enums else _text(value) for value in values]


def _int(value: object) -> int:
    if type(value) is not int:
        raise TypeError("diagnostic integer DATA required")
    return value


def _age(facts: object, now: object, maximum: object) -> dict[str, object]:
    observed_now = _int(now)
    observed_max = _int(maximum)
    held_as_of = None if facts is None else _int(_field(facts, "as_of_ns"))
    return {
        "now_utc_ns": observed_now,
        "max_age_ns": observed_max,
        "facts_as_of_ns": held_as_of,
        "signed_age_ns": None if held_as_of is None else observed_now - held_as_of,
        "coordinate_source": "original locals and stored as_of_ns DATA; no clock call",
    }


class Capture:
    """Exact-code return consumer; central plugin owns monitoring and case isolation."""

    def __init__(self) -> None:
        self._targets: dict[CodeType, str] = {}
        self._rows: list[dict[str, object]] = []
        self._faults: list[dict[str, str]] = []
        self._counts: dict[str, int] = {}
        self._overflow = False

    def targets(self) -> tuple[CodeType, ...]:
        from trader.execution.intake import IntentIntake
        from trader.risk.inputs import GuardRead, _current
        from trader_domain.risk_evaluate import _GateRun

        self._targets = {
            _current.__code__: "guard_current",
            GuardRead.select.__code__: "guard_select",
            IntentIntake.evaluate.__code__: "intake_evaluate",
            _GateRun.fresh.__code__: "gate_fresh",
            _GateRun.require.__code__: "gate_require",
            _GateRun.quality.__code__: "gate_quality",
            _GateRun.liquidity.__code__: "gate_liquidity",
        }
        return tuple(self._targets)

    def _fault(self, stage: str, error: BaseException) -> None:
        if len(self._faults) < _FAULT_CAP:
            self._faults.append({"stage": stage, "error_type": type(error).__name__})
        else:
            self._overflow = True
        if isinstance(error, OverflowError):
            self._overflow = True

    def _append(self, stage: str, row: dict[str, object]) -> None:
        if len(self._rows) >= _ROW_CAP:
            self._overflow = True
            return
        self._rows.append({"stage": stage, **row})

    def on_return(self, code: CodeType, frame: FrameType | None, value: object) -> None:
        stage = self._targets.get(code)
        if stage is None:
            return
        self._counts[stage] = self._counts.get(stage, 0) + 1
        try:
            if frame is None or frame.f_code is not code:
                raise ValueError("original exact-code frame unavailable")
            local = frame.f_locals
            if stage == "guard_current":
                row = self._current(local, value)
            elif stage == "guard_select":
                row = self._select(local, value)
            elif stage == "intake_evaluate":
                row = self._intake(value)
            elif stage == "gate_fresh":
                row = self._fresh(local, frame, value)
            elif stage == "gate_require":
                row = self._require(local, frame)
            else:
                row = self._gate_shape(local, stage)
            if row is not None:
                self._append(stage, row)
        except (AttributeError, KeyError, TypeError, ValueError, OverflowError) as error:
            self._fault(stage, error)  # Observer copy failure is UNKNOWN, never subject authority.

    @staticmethod
    def _caller(frame: FrameType) -> dict[str, object]:
        caller = frame.f_back
        return {
            "caller": None if caller is None else caller.f_code.co_qualname,
            "caller_line": None if caller is None else caller.f_lineno,
        }

    def _fresh(
        self, local: Mapping[str, object], frame: FrameType, value: object
    ) -> dict[str, object]:
        if type(value) is not bool:
            raise TypeError("original fresh return is boolean")
        run = local["self"]
        inputs = _field(run, "inputs")
        now = _int(_field(inputs, "now_utc_ns"))
        at = None if local["at"] is None else _int(local["at"])
        maximum = None if local["maximum"] is None else _int(local["maximum"])
        return {
            **self._caller(frame),
            "returned_fresh": value,
            "original_at_ns": at,
            "original_maximum_ns": maximum,
            "held_input_now_ns": now,
            "signed_age_ns": None if at is None else now - at,
            "coordinate_source": "original fresh arguments and held RiskInputs; no clock read",
        }

    def _require(
        self, local: Mapping[str, object], frame: FrameType
    ) -> dict[str, object] | None:
        code = _enum_text(local["code"])
        condition = local["condition"]
        if condition is not None and type(condition) is not bool:
            raise TypeError("targeted gate condition was not boolean or None")
        if condition is True or code not in {
            "NTC.STALE_MARKET_DATA", "RISK.CALC_FAILURE", "RISK.LIQUIDITY_UNKNOWN"
        }:
            return None
        return {
            **self._caller(frame),
            "original_condition": condition,
            "original_code": code,
            "operation": "original require returned after adding its code; no recheck",
        }

    @staticmethod
    def _quality_data(value: object) -> dict[str, object] | None:
        if value is None:
            return None
        return {
            "as_of_utc_ns": _int(_field(value, "as_of_utc_ns")),
            "state": _enum_text(_field(value, "state")),
            "ntc_codes": _texts(_field(value, "ntc_codes"), enums=True),
        }

    @staticmethod
    def _sample_data(value: object, *, depth: bool = False) -> dict[str, object] | None:
        if value is None:
            return None
        result: dict[str, object] = {
            "as_of_utc_ns": _int(_field(value, "as_of_utc_ns")),
        }
        if depth:
            # Formatting one already-held Decimal DATA value; no financial computation.
            from decimal import Decimal

            band = _field(value, "band_fraction")
            if type(band) is not Decimal:
                raise TypeError("original depth band was not Decimal DATA")
            result["band_fraction"] = _text(str(band))
        return result

    def _gate_shape(
        self, local: Mapping[str, object], stage: str
    ) -> dict[str, object]:
        run = local["self"]
        codes = _field(run, "codes")
        if type(codes) is not set or len(codes) > _ITEMS_CAP:
            raise TypeError("original gate codes unavailable or beyond cap")
        market, spec = _field(run, "market"), _field(run, "spec")
        row: dict[str, object] = {
            "codes_at_return": sorted(_enum_text(code) for code in codes),
            "candidate_market_present": market is not None,
            "candidate_spec_present": spec is not None,
        }
        if stage == "gate_quality":
            row.update(
                global_quality=self._quality_data(local.get("global_facts")),
                last_symbol_quality=self._quality_data(local.get("facts")),
                loop_market_bound="market" in local,
                loop_market_present=local.get("market") is not None,
                last_symbol_scope="last original loop binding only, not a book-wide census",
            )
        else:
            facts = local.get("facts")
            row.update(
                liquidity_bound=facts is not None,
                liquidity_source=None if facts is None else _enum_text(_field(facts, "source")),
                volume=self._sample_data(local.get("volume")),
                top=self._sample_data(local.get("top")),
                depth=self._sample_data(local.get("depth"), depth=True),
                onboard_ms=None if spec is None else _field(spec, "onboard_ms"),
            )
        return row

    @staticmethod
    def _current(local: Mapping[str, object], value: object) -> dict[str, object]:
        reason = _text(value)
        row = _age(local["facts"], local["now_utc_ns"], local["max_age_ns"])
        # This is the result of the original comparison's control path, not another hash read.
        if reason == "":
            comparison: bool | None = True
        elif reason == "ceiling hash differs":
            comparison = False
        elif reason == "stale":
            comparison = None  # The original function returned before comparing hashes.
        else:
            raise ValueError("unrecognized original guard reason")
        row.update(
            returned_reason=reason,
            ceiling_present=local["ceiling"] is not None,
            original_hash_equal=comparison,
            hash_comparison_source="original _current return path; no hash/getter calls",
        )
        return row

    @staticmethod
    def _select(local: Mapping[str, object], value: object) -> dict[str, object]:
        read = local["self"]
        facts = _field(read, "facts")
        row = _age(facts, local["now_utc_ns"], local["max_age_ns"])
        row.update(
            read_reason=_text(_field(read, "reason")),
            read_note=_text(_field(read, "note")),
            read_facts_present=facts is not None,
            read_origin_present=_field(read, "origin") is not None,
            read_ceiling_present=_field(read, "ceiling") is not None,
            returned_guard_present=_field(value, "guard") is not None,
            returned_origin_present=_field(value, "origin") is not None,
            returned_note=_text(_field(value, "note")),
        )
        return row

    @staticmethod
    def _intake(value: object) -> dict[str, object]:
        answer = _field(value, "answer")
        refusal = _field(value, "refusal")
        row: dict[str, object] = {
            "answer_present": answer is not None,
            "refusal": None if refusal is None else _enum_text(refusal),
        }
        if answer is not None:
            verdict = _field(answer, "verdict")
            gates = _field(verdict, "gates")
            row.update(
                approval_present=_field(answer, "approval") is not None,
                protection_approval_present=_field(answer, "protection_approval") is not None,
                decision=_enum_text(_field(verdict, "decision")),
                reason_codes=_texts(_field(verdict, "reason_codes"), enums=True),
                gates_present=gates is not None,
            )
            if gates is not None:
                row.update(
                    gate_codes=_texts(_field(gates, "codes"), enums=True),
                    gate_notes=_texts(_field(gates, "notes")),
                )
        return row

    def on_exception(
        self, code: CodeType, frame: FrameType | None, error_type: str
    ) -> None:
        stage = self._targets.get(code)
        if stage is None:
            return
        try:
            self._append(stage + ".exception", {"error_type": _text(error_type)})
        except (TypeError, OverflowError) as error:
            self._fault(stage, error)

    def snapshot(self) -> dict[str, object]:
        missing = [
            stage for stage in ("guard_select", "intake_evaluate")
            if self._counts.get(stage, 0) == 0
        ]
        return {
            "status": "UNKNOWN" if self._faults or self._overflow or missing else "OBSERVED_ONLY",
            "counts": dict(self._counts),
            "rows": list(self._rows),
            "observer_faults": list(self._faults),
            "overflow": self._overflow,
            "missing_original_returns": missing,
            "limits": {"rows": _ROW_CAP, "faults": _FAULT_CAP, "text": _TEXT_CAP},
            "qualification": "NONE; passive original-case evidence only",
        }
