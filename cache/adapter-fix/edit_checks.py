import pathlib

p = pathlib.Path("src/trader/sys/preflight/checks.py")
s = p.read_text(encoding="utf-8")

old = '''from trader.store.grade import SqliteGrade, SqliteGradeRecord
from trader.sys.preflight.facts import ('''
new = '''from trader.adapters.base.interface import ReadDiagnostics
from trader.store.grade import SqliteGrade, SqliteGradeRecord
from trader.sys.preflight.facts import ('''
assert old in s
s = s.replace(old, new, 1)

old = '''MAX_LISTED: Final = 10
"""Most names listed in one line of a report before "and N more". Engineering bound."""
'''
new = '''MAX_LISTED: Final = 10
"""Most names listed in one line of a report before "and N more". Engineering bound."""

EXCHANGE_INFO_REFRESH_S: Final = 900
"""BX-CFG-17: ``exchange_info.refresh_s``, how often the listing is read again (default 900 s)."""
EXCHANGE_INFO_STALE_PERIODS: Final = 4
"""A listing older than this many refresh periods is reported as possibly cached. Engineering bound:
no document says how old a listing may be (the real answer of 2026-10-09 was 9.3 hours old,
docs/evidence/phase-2/public-probes.md probes 7 and 8)."""
_MS_PER_SECOND: Final = 1_000
_MS_PER_MINUTE: Final = 60 * _MS_PER_SECOND
_MS_PER_HOUR: Final = 60 * _MS_PER_MINUTE
_TENTHS: Final = 10
EXCHANGE_INFO_MAX_LAG_MS: Final = (
    EXCHANGE_INFO_REFRESH_S * EXCHANGE_INFO_STALE_PERIODS * _MS_PER_SECOND
)
"""The listing age (exchange time now minus ``exchangeInfo.serverTime``) above which
``PING.exchange_info`` warns. A parameter of ``check_ping_info``; this is its default."""
'''
assert old in s
s = s.replace(old, new, 1)

old = '''def listed(names: list[str] | tuple[str, ...]) -> str:'''
new = '''def format_age(milliseconds: int) -> str:
    """An age as whole seconds, whole minutes or hours with one decimal ("9.3 hours")."""
    age = max(milliseconds, 0)
    if age < _MS_PER_MINUTE:
        return f"{age // _MS_PER_SECOND} seconds"
    if age < _MS_PER_HOUR:
        return f"{age // _MS_PER_MINUTE} minutes"
    tenths = age * _TENTHS // _MS_PER_HOUR
    return f"{tenths // _TENTHS}.{tenths % _TENTHS} hours"


def unknown_value_texts(diagnostics: ReadDiagnostics) -> list[str]:
    """One ``operation: field=value`` text per enumeration value the code did not know (BX-DC-18)."""
    return [f"{item.operation}: {item.field}={item.value}" for item in diagnostics.unknown_values]


def listed(names: list[str] | tuple[str, ...]) -> str:'''
assert old in s
s = s.replace(old, new, 1)

old = s[s.index("def check_ping_info(facts: PublicFacts) -> CheckResult:"):]
new = '''def _listing_notes(diagnostics: ReadDiagnostics) -> str:
    """Skipped symbols and unknown values of the listing, as sentences (empty if there are none)."""
    notes: list[str] = []
    if diagnostics.skipped_symbols:
        notes.append(
            f"{len(diagnostics.skipped_symbols)} symbols could not be parsed and are left out "
            f"(not tradable here): {listed(diagnostics.skipped_symbols)}."
        )
    unknown = unknown_value_texts(diagnostics)
    if unknown:
        notes.append(
            f"{len(unknown)} values this code does not know were read as UNKNOWN, never as "
            f"success (BX-DC-18): {listed(unknown)}."
        )
    return " ".join(notes)


def check_ping_info(
    facts: PublicFacts, max_lag_ms: int = EXCHANGE_INFO_MAX_LAG_MS
) -> CheckResult:
    """The public exchangeInfo answered and parsed, with at least one symbol, and is not stale.

    A listing whose own time (``serverTime``) is more than ``max_lag_ms`` behind the exchange clock
    is a WARN: it may be a cached copy that still shows halted symbols as TRADING (review finding
    F5, BX-TIME-03). The skipped symbols and unknown values the adapter noticed are named in the
    result (BX-DC-18); they do not change the status.
    """
    title = "Public exchange info is readable"
    required = "GET /fapi/v1/exchangeInfo answers and parses, with at least one symbol"
    sources = ("BX-FLT-01", "BX-ENV-01", "BX-TIME-03", "BX-DC-18")
    info = facts.exchange_info
    if info is None:
        return _unknown(
            CHECK_PING_INFO,
            title,
            required,
            sources,
            facts.failure("exchange_info"),
            operation="exchange_info",
        )
    trading = sum(1 for spec in info.symbols if spec.status is SymbolStatus.TRADING)
    if not info.symbols:
        return _result(
            CHECK_PING_INFO,
            title,
            CheckStatus.FAIL,
            observed="0 symbols",
            required=required,
            detail="The exchange answered with no symbol; treat the answer as unusable.",
            sources=sources,
        )
    observed = f"{len(info.symbols)} symbols, {trading} in status TRADING"
    notes = _listing_notes(facts.diagnostics)
    lag = facts.diagnostics.info_lag_ms
    if lag is not None and lag > max_lag_ms:
        return _result(
            CHECK_PING_INFO,
            title,
            CheckStatus.WARN,
            observed=f"{observed}; the listing is {format_age(lag)} behind the exchange clock",
            required=f"{required}, from a listing not older than {format_age(max_lag_ms)}",
            detail=(
                "The time inside the answer (exchangeInfo.serverTime) is far behind the exchange "
                "clock, so this may be a cached copy: halted or settling symbols may still show "
                "TRADING and the limits may be old. Do not size an order from it; repeat later. "
                + notes
            ).strip(),
            sources=sources,
        )
    age_note = (
        "The age of the listing could not be determined (no usable clock offset, or no serverTime "
        "in the answer). "
        if lag is None
        else ""
    )
    return _result(
        CHECK_PING_INFO,
        title,
        CheckStatus.PASS,
        observed=observed,
        required=required,
        detail=f"{age_note}{notes}".strip(),
        sources=sources,
    )
'''
s = s.replace(old, new)
p.write_text(s, encoding="utf-8", newline="\n")
