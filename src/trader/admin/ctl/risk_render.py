"""Plain-text and JSON rendering of ``risk limits`` (ASCII only, 100 columns, no secret).

Owner document: the Phase 4 plan of 2026-10-15 (.cache/p4-design/PLAN.md, task R12: the label,
    the status and the hash, every key with fractions also shown as percent, the M§77 block with
    the withdrawal permission, since P6R-08 "from the SafeBox WITHDRAW_PERMISSION check" (the
    signed ``exchange status`` retired with the Core vault), the line "valid for SIMULATION and
    PAPER only", ASCII output; AMENDMENT 8 section 6 R12: the ceilings and steps with their
    sha256 and the line "enforced by the safe box"), master-prompt M§77, SECURITY.md section 12
    (nothing secret is printed: a refusal names the key, never the value).
Filled in: Phase 4 (AR-P-04), task R12 part 1. Part 2 adds the verdict lines of ``risk check``.

Rules of this module:

* Pure: it takes a finished ``LimitsReport`` (or the issues of a refusal) and returns lines. It
  reads no clock, file, network or Vault, and it computes no hash.
* ASCII only. Every text line goes through ``safe_text`` (a control character becomes ``?``, a
  character outside ASCII a backslash escape) before it is wrapped; the JSON is written with
  ``ensure_ascii``.
* A text line has at most ``LINE_WIDTH`` columns: a long value wraps under its column.
* A fraction is shown as itself and as a percent, ``0.005 (0.5%)``, computed exactly in Decimal.
  A key is a fraction when its name ends in ``_fraction`` or holds ``_share_`` (a share of a
  market quantity); a ceiling or a step is one when it is a share of equity or a rate.
"""

from __future__ import annotations

import json
import textwrap
from decimal import Decimal
from enum import Enum
from typing import TYPE_CHECKING, Final

from trader_domain.guard_wire import BandToleranceRule, CeilingKey

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence

    from trader.admin.ctl.risk import LimitsReport
    from trader.admin.ctl.risk_wiring import CheckResult
    from trader.config.errors import ConfigIssue
    from trader_domain.guard_wire import CeilingView
    from trader_domain.risk_ceilings import PaperSteps

LINE_WIDTH: Final = 100
"""Columns of a text line (the width of every ctl report). Engineering bound, no document id."""
INDENT: Final = "  "
LABEL_COLUMN: Final = 30
"""Where a value starts after a label of the M77 block and of the ceilings."""
KEY_COLUMN: Final = 58
"""Where a value starts after a key name (the longest key of the set has 55 characters)."""
TITLE: Final = "RISK LIMITS (no key, nothing sent, nothing stored)"
VALIDITY_LINE: Final = "valid for SIMULATION and PAPER only"
"""Plan R12: every number of the set is valid for SIMULATION and PAPER only until his M77
confirmation binds its hash (decision D-15)."""
ENFORCED_LINE: Final = "enforced by the safe box"
"""P4 AMENDMENT 8 R12: his ceilings are enforced by the safe box, not by this program."""
WITHDRAWAL_SOURCE: Final = "from the SafeBox WITHDRAW_PERMISSION check"
"""M77: the withdrawal permission is the SafeBox's own apiRestrictions fact, never of the limit
set. Core holds no key (P6R-08); the SafeBox trips WITHDRAW_PERMISSION when withdrawals are on."""
_WITHDRAWAL_WHEN: Final = "keyed session"
_REPLACEMENT: Final = "?"
_FRACTION_SUFFIX: Final = "_fraction"
_SHARE_WORD: Final = "_share_"
_PERCENT_SHIFT: Final = 2
"""A percent is the fraction with its decimal point moved two places (exact, no rounding)."""
_FRACTION_CEILINGS: Final = frozenset(
    {
        CeilingKey.RISK_PER_TRADE,
        CeilingKey.DAILY_LOSS,
        CeilingKey.DRAWDOWN_FLATTEN,
        CeilingKey.TOTAL_LOSS,
        CeilingKey.FAST_DAILY_LOSS,
    }
)
"""The ceilings that are shares of equity (the others are seconds, a multiple, a count or a
mode)."""


def safe_text(text: str) -> str:
    """``text`` made safe for any console: no control character, nothing outside ASCII."""
    printable = "".join(char if char.isprintable() else _REPLACEMENT for char in text)
    return printable.encode("ascii", "backslashreplace").decode("ascii")


def is_fraction_key(key: str) -> bool:
    """True for a ``risk.limits.*`` key whose value is a fraction (shown with its percent)."""
    return key.endswith(_FRACTION_SUFFIX) or _SHARE_WORD in key


def percent_text(value: Decimal) -> str:
    """The exact percent of a finite fraction, without exponent or trailing zeros
    (``0.005`` -> ``0.5``, ``1.5`` -> ``150``, ``0.10`` -> ``10``)."""
    return format(value.scaleb(_PERCENT_SHIFT).normalize(), "f")


def _percent_of(value: object) -> str | None:
    if type(value) is Decimal and value.is_finite():
        return percent_text(value)
    return None


def value_text(value: object) -> str:
    """One value as the report writes it: a decimal without exponent, a name, ``true`` or
    ``false``, a list joined by commas, ``none`` for nothing."""
    if value is None:
        return "none"
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, Enum):
        return str(value.value)
    if isinstance(value, Decimal):
        return format(value, "f")
    if isinstance(value, tuple | list):
        return ", ".join(value_text(item) for item in value) or "none"
    return str(value)


def fraction_text(value: object) -> str:
    """``value`` with its percent when it is a finite Decimal: ``0.005 (0.5%)``."""
    percent = _percent_of(value)
    shown = value_text(value)
    return shown if percent is None else f"{shown} ({percent}%)"


def _key_text(key: str, value: object) -> str:
    return fraction_text(value) if is_fraction_key(key) else value_text(value)


def _row(label: str, text: str, column: int = LABEL_COLUMN) -> list[str]:
    """``label`` then ``text`` from ``column`` on, wrapped to ``LINE_WIDTH`` under the column."""
    head = f"{INDENT}{safe_text(label)} ".ljust(column)
    lines = textwrap.wrap(
        safe_text(text),
        width=LINE_WIDTH,
        initial_indent=head,
        subsequent_indent=" " * column,
        break_long_words=True,
        break_on_hyphens=False,
    )
    return lines or [head.rstrip()]


def _pairs[K](mapping: Mapping[K, object], *, fractions: bool = False) -> str:
    shown = fraction_text if fractions else value_text
    return (
        ", ".join(f"{value_text(key)} {shown(value)}" for key, value in mapping.items()) or "none"
    )


def _band_text(band: object) -> str:
    if isinstance(band, BandToleranceRule):
        return f"{value_text(band.min_bps)} bps and {band.min_ticks} ticks"
    return f"{value_text(band)} bps"


# ---------------------------------------------------------------------------------------------
# risk limits: text
# ---------------------------------------------------------------------------------------------


def _ceiling_view_lines(view: CeilingView) -> list[str]:
    lines = _row("ceiling set sha256", view.sha256)
    lines += _row("version", value_text(view.version))
    for key in CeilingKey:
        value = view.values.get(key)
        lines += _row(
            key.value, fraction_text(value) if key in _FRACTION_CEILINGS else value_text(value)
        )
    liquidity = view.liquidity
    lines += _row("min quote volume 24h", value_text(liquidity.min_quote_volume_24h))
    lines += _row(
        "max share of volume 24h", fraction_text(liquidity.max_notional_share_of_volume_24h)
    )
    lines += _row("new listing cooldown hours", value_text(liquidity.new_listing_cooldown_hours))
    lines += _row("max spread bps", _pairs(liquidity.max_spread_bps))
    lines += _row("max slippage bps", _pairs(view.max_slippage_bps))
    lines += _row("allowed families", value_text(view.allowed_families))
    lines += _row("gap budget", "on" if view.gap_budget_on else "off")
    lines += _row("fee rate f_v", _pairs(view.f_v, fractions=True))
    lines += _row("slippage allowance", fraction_text(view.slippage_allowance))
    lines += _row("m_min", fraction_text(view.m_min))
    lines += _row("band tolerance", _band_text(view.band_tol_bps))
    return lines


def _steps_lines(steps: PaperSteps, sha256: str | None) -> list[str]:
    lines = _row("steps sha256", value_text(sha256))
    for venue, step in steps.venues.items():
        lines += _row(
            f"steps {value_text(venue)}",
            f"risk per trade {fraction_text(step.risk_per_trade)}, daily loss "
            f"{fraction_text(step.daily_loss)}, drawdown {fraction_text(step.drawdown)}",
        )
    for venue, floor in steps.pending.items():
        lines += _row(
            f"reset floor {value_text(venue)}",
            f"daily {fraction_text(floor.daily)}, drawdown {fraction_text(floor.drawdown)}",
        )
    for venue, b3 in steps.b3.items():
        lines += _row(
            f"B3 steps {value_text(venue)}",
            f"daily loss {fraction_text(b3.daily_loss)}, drawdown {fraction_text(b3.drawdown)}",
        )
    lines += _row("fast step (global)", fraction_text(steps.fast.fast))
    return lines


def _ceiling_lines(report: LimitsReport) -> list[str]:
    copy = report.copy
    if copy is None:
        return [
            *_row("ceilings", report.copy_note or "not read"),
            f"{INDENT}nothing was checked against his ceilings",
        ]
    lines = _row("source", copy.source)
    lines += _ceiling_view_lines(copy.ceilings)
    lines += _steps_lines(copy.steps, report.steps_sha256)
    if not report.checked:
        return [*lines, *_row("ceiling check", report.copy_note or "not checked")]
    above = ", ".join(report.above) + " (his ceiling binds there)" if report.above else "none"
    return [*lines, *_row("limits above his ceilings", above)]


def limits_lines(report: LimitsReport) -> list[str]:
    """The text of ``risk limits``: header, M77 block, every key, his ceilings and the steps."""
    limits = report.limits
    summary = limits.live_summary()
    lines = [
        TITLE,
        VALIDITY_LINE,
        f"label: {summary.label}",
        f"status: {summary.status.value}",
        f"limit set sha256: {summary.limit_set_hash}",
    ]
    if report.from_file:
        lines.append("limits file: your values over the registry defaults, checked, not stored")
    lines += ["", "M77 BLOCK (what the LIVE TRADING CONFIRMATION shows)"]
    lines += _row("risk per trade", fraction_text(summary.risk_per_trade_fraction))
    lines += _row(
        "maximum exposure", fraction_text(summary.max_exposure_fraction) + " of equity, gross"
    )
    lines += _row("leverage", f"{summary.leverage_cap}x")
    lines += _row("daily loss limit", fraction_text(summary.daily_loss_fraction))
    lines += _row("withdrawal permission", f"{WITHDRAWAL_SOURCE} ({_WITHDRAWAL_WHEN})")
    lines += ["", "LIMITS (every risk.limits.* key; a fraction is also shown as a percent)"]
    for key, value in limits.to_values().items():
        lines += _row(key, _key_text(key, value), KEY_COLUMN)
    if report.outside:
        lines += ["", "OUTSIDE THE LIMIT SET (the aggregate layer reads them; not in its sha256)"]
        for key, value in report.outside:
            lines += _row(key, _key_text(key, value), KEY_COLUMN)
    lines += [
        "",
        "CEILINGS AND STEPS",
        f"{INDENT}{ENFORCED_LINE}; no ctl command writes a ceiling",
    ]
    lines += _ceiling_lines(report)
    return [safe_text(line) for line in lines]


# ---------------------------------------------------------------------------------------------
# risk limits: JSON
# ---------------------------------------------------------------------------------------------


def _json_value(value: object) -> object:
    """A value as JSON data: decimals as exact strings, names as strings, lists as arrays."""
    if value is None or isinstance(value, bool):
        return value
    if isinstance(value, Enum):
        return str(value.value)
    if isinstance(value, Decimal):
        return value_text(value)
    if isinstance(value, int):
        return value
    if isinstance(value, tuple | list):
        return [_json_value(item) for item in value]
    return str(value)


def _fraction_json(value: object) -> dict[str, object]:
    return {"value": _json_value(value), "percent": _percent_of(value)}


def _key_json(key: str, value: object) -> dict[str, object]:
    percent = _percent_of(value) if is_fraction_key(key) else None
    return {"key": key, "value": _json_value(value), "percent": percent}


def _mapping_json[K](mapping: Mapping[K, object], *, fractions: bool = False) -> object:
    return {
        value_text(key): _fraction_json(value) if fractions else _json_value(value)
        for key, value in mapping.items()
    }


def _band_json(band: object) -> object:
    if isinstance(band, BandToleranceRule):
        return {"min_bps": _json_value(band.min_bps), "min_ticks": band.min_ticks}
    return _json_value(band)


def _ceilings_json(source: str, view: CeilingView) -> dict[str, object]:
    liquidity = view.liquidity
    return {
        "source": source,
        "enforcement": ENFORCED_LINE,
        "sha256": view.sha256,
        "version": view.version,
        "values": {
            key.value: _fraction_json(view.values.get(key))
            if key in _FRACTION_CEILINGS
            else {"value": _json_value(view.values.get(key)), "percent": None}
            for key in CeilingKey
        },
        "liquidity": {
            "min_quote_volume_24h": _json_value(liquidity.min_quote_volume_24h),
            "max_notional_share_of_volume_24h": _fraction_json(
                liquidity.max_notional_share_of_volume_24h
            ),
            "new_listing_cooldown_hours": _json_value(liquidity.new_listing_cooldown_hours),
            "max_spread_bps": _mapping_json(liquidity.max_spread_bps),
        },
        "max_slippage_bps": _mapping_json(view.max_slippage_bps),
        "allowed_families": _json_value(view.allowed_families),
        "gap_budget_on": view.gap_budget_on,
        "f_v": _mapping_json(view.f_v, fractions=True),
        "slippage_allowance": _fraction_json(view.slippage_allowance),
        "m_min": _fraction_json(view.m_min),
        "band_tol_bps": _band_json(view.band_tol_bps),
    }


def _steps_json(steps: PaperSteps, sha256: str | None) -> dict[str, object]:
    return {
        "sha256": sha256,
        "venues": {
            value_text(venue): {
                "risk_per_trade": _fraction_json(step.risk_per_trade),
                "daily_loss": _fraction_json(step.daily_loss),
                "drawdown": _fraction_json(step.drawdown),
                "last_up_ns": step.last_up_ns,
            }
            for venue, step in steps.venues.items()
        },
        "pending": {
            value_text(venue): {
                "daily": _fraction_json(floor.daily),
                "drawdown": _fraction_json(floor.drawdown),
            }
            for venue, floor in steps.pending.items()
        },
        "b3": {
            value_text(venue): {
                "daily_loss": _fraction_json(b3.daily_loss),
                "drawdown": _fraction_json(b3.drawdown),
            }
            for venue, b3 in steps.b3.items()
        },
        "fast": {"fast": _fraction_json(steps.fast.fast), "last_up_ns": steps.fast.last_up_ns},
    }


def limits_json(report: LimitsReport) -> list[str]:
    """The same report as one JSON object (ASCII, two-space indent), split into lines."""
    limits = report.limits
    summary = limits.live_summary()
    copy = report.copy
    document = {
        "command": "risk limits",
        "validity": VALIDITY_LINE,
        "label": summary.label,
        "status": summary.status.value,
        "limit_set_sha256": summary.limit_set_hash,
        "from_file": report.from_file,
        "m77": {
            "risk_per_trade": _fraction_json(summary.risk_per_trade_fraction),
            "max_exposure": _fraction_json(summary.max_exposure_fraction),
            "leverage_cap": summary.leverage_cap,
            "daily_loss": _fraction_json(summary.daily_loss_fraction),
            "withdrawal_permission": WITHDRAWAL_SOURCE,
        },
        "limits": [_key_json(key, value) for key, value in limits.to_values().items()],
        "outside_limit_set": [_key_json(key, value) for key, value in report.outside],
        "ceilings": None if copy is None else _ceilings_json(copy.source, copy.ceilings),
        "steps": None if copy is None else _steps_json(copy.steps, report.steps_sha256),
        "ceiling_check": {
            "checked": report.checked,
            "note": report.copy_note,
            "above_ceilings": list(report.above),
        },
    }
    return json.dumps(document, indent=2, ensure_ascii=True).splitlines()


# ---------------------------------------------------------------------------------------------
# A refused --limits file
# ---------------------------------------------------------------------------------------------


def refusal_lines(issues: Sequence[ConfigIssue]) -> list[str]:
    """Why a --limits file is refused: one entry per issue, ``KIND key: rule`` (never a value)."""
    lines = ["error: the --limits file is refused; nothing was stored and no value is shown"]
    for issue in issues:
        lines += textwrap.wrap(
            safe_text(str(issue)),
            width=LINE_WIDTH,
            initial_indent=INDENT,
            subsequent_indent=INDENT * 2,
            break_long_words=True,
            break_on_hyphens=False,
        )
    return [safe_text(line) for line in lines]


def check_lines(result: CheckResult) -> list[str]:
    """Render a computed preview with its offline authority and missing observations."""
    verdict = result.verdict
    lines = [
        "RISK CHECK (dry run; nothing sent or stored)",
        result.guard_note,
        f"book: {verdict.book.value}",
        f"decision: {verdict.decision.value}",
        "codes: " + (", ".join(code.value for code in verdict.reason_codes) or "none"),
        "binding constraint: "
        + ("none" if verdict.binding_constraint is None else verdict.binding_constraint.value),
    ]
    for label, value in (
        ("quantity", verdict.approved_quantity),
        ("notional USD", verdict.approved_notional_usd),
        ("effective leverage", verdict.effective_leverage),
        ("margin", verdict.margin_type),
        ("liquidation price estimate", verdict.liq_price_estimate),
        ("liquidation distance", verdict.liq_distance_fraction),
        ("required liquidation distance", verdict.liq_required_fraction),
    ):
        lines.extend(_row(label, "unknown" if value is None else value_text(value)))
    for use in verdict.utilization:
        lines.extend(
            _row(
                "utilization " + use.code.value,
                f"used={value_text(use.used)}, limit={value_text(use.limit)}, "
                f"headroom={value_text(use.headroom_after)}",
            )
        )
    lines.append(f"request weight used: {result.used_request_weight}")
    for gap in result.public_data_gaps:
        lines.extend(_row("public input gap", gap))
    return [
        part
        for line in lines
        for part in textwrap.wrap(safe_text(line), width=LINE_WIDTH, break_long_words=True)
    ]
