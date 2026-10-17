import pathlib

p = pathlib.Path("src/trader/admin/ctl/render.py")
s = p.read_text(encoding="utf-8")

old = '''from trader.admin.ctl.wiring import ReadKeyInfo
from trader.sys.preflight.checks import format_decimal, ns_to_ms
'''
new = '''from trader.adapters.base.interface import ReadDiagnostics
from trader.admin.ctl.wiring import ReadKeyInfo
from trader.sys.preflight.checks import (
    format_age,
    format_decimal,
    listed,
    ns_to_ms,
    unknown_value_texts,
)
'''
assert old in s
s = s.replace(old, new, 1)

old = '''# --- checks, unverified items, probes, verdict ---------------------------------------------------
'''
new = '''def diagnostics_lines(
    diagnostics: ReadDiagnostics, failure: ReadFailure | None, *, listing: bool
) -> list[str]:
    """What the reads noticed and this code did not understand (BX-DC-18, review finding F5).

    Always printed, with "none" when nothing was noticed, so that silence cannot be mistaken for
    "not looked at". ``listing`` adds the two facts of an ``exchangeInfo`` read: how old the
    listing was and which symbols were left out (the status run reads no listing).
    """
    lines = _title("READ NOTES (what this code did not understand)")
    if failure is not None:
        return lines + _not_read(failure)
    unknown = unknown_value_texts(diagnostics)
    if unknown:
        lines += _wrapped(
            f"unknown enumeration values: {len(unknown)}; read as UNKNOWN, never as success: "
            + listed(unknown)
        )
    else:
        lines.append(f"{INDENT}unknown enumeration values: none")
    if not listing:
        return lines
    lag = diagnostics.info_lag_ms
    if lag is None:
        lines.append(f"{INDENT}listing age: not determined (no usable clock offset or no time)")
    else:
        lines.append(f"{INDENT}listing age: {format_age(lag)} behind the exchange clock")
    skipped = diagnostics.skipped_symbols
    if skipped:
        lines += _wrapped(
            f"symbols left out of the listing: {len(skipped)}; not tradable here: {listed(skipped)}"
        )
    else:
        lines.append(f"{INDENT}symbols left out of the listing: none")
    return lines


# --- checks, unverified items, probes, verdict ---------------------------------------------------
'''
assert old in s
s = s.replace(old, new, 1)

old = '''    lines += restriction_lines(facts.restrictions, facts.failure("api_permissions"))
    lines += _checks_section(report)
'''
new = '''    lines += restriction_lines(facts.restrictions, facts.failure("api_permissions"))
    lines += diagnostics_lines(facts.diagnostics, facts.failure("diagnostics"), listing=False)
    lines += _checks_section(report)
'''
assert old in s
s = s.replace(old, new, 1)

old = '''    lines += exchange_info_lines(facts.exchange_info, facts.failure("exchange_info"))
    lines += _checks_section(report)
'''
new = '''    lines += exchange_info_lines(facts.exchange_info, facts.failure("exchange_info"))
    lines += diagnostics_lines(facts.diagnostics, facts.failure("diagnostics"), listing=True)
    lines += _checks_section(report)
'''
assert old in s
s = s.replace(old, new, 1)
p.write_text(s, encoding="utf-8", newline="\n")
