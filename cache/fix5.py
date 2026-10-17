from pathlib import Path
p = Path('src/trader/admin/ctl/market_render.py')
s = p.read_text(encoding='utf-8')
def sub(old, new, count=1):
    global s
    assert s.count(old) == count, (old, s.count(old))
    s = s.replace(old, new)

sub('''    verdict_lines,
)''', ''')''')
sub('''from trader.admin.ctl.render import (
    INDENT,''', '''from trader.admin.ctl.exit_codes import EXIT_OK, EXIT_UNVERIFIED, exit_code_for
from trader.admin.ctl.render import (
    INDENT,''')
sub("from trader.sys.preflight.model import PreflightReport\n", "from trader.sys.preflight.model import CheckStatus, PreflightReport\n")
sub('''        f" {rate:>8.1f} {kilobytes:>8.1f}  {_seconds(item.last_frame_age_ms):<{AGE_WIDTH}}"
        f" {item.canary} ({_seconds(item.last_canary_age_ms)})"
    )''', '''        f" {rate:>8.1f} {kilobytes:>8.1f}  {_seconds(item.last_frame_age_ms):<{AGE_WIDTH}}"
        f" {item.canary}"
    )''')
sub('''def check_report_lines(''', '''def verdict_block(report: PreflightReport) -> list[str]:
    """The result, the exit code and the sentences that say how far the result reaches.

    A WARN passes, but a pass that hides one is not honest: the head says "PASSED with WARN" and
    names the WARN checks. UNKNOWN is never a pass.
    """
    code = exit_code_for(report)
    counts = report.counts()
    total = len(report.checks)
    summary = ", ".join(
        f"{counts[status]} {status.value}"
        for status in CheckStatus
        if counts[status] or status is CheckStatus.PASS
    )
    warned = [check.check_id for check in report.with_status(CheckStatus.WARN)]
    if code == EXIT_OK:
        passed = counts[CheckStatus.PASS] + counts[CheckStatus.WARN]
        label = "PASSED with WARN" if warned else "PASSED"
        head = f"{label}: {passed} of {total} checks passed ({summary})."
    elif code == EXIT_UNVERIFIED:
        head = (
            f"NOT VERIFIED: nothing failed, but {counts[CheckStatus.UNKNOWN]} of {total} checks "
            f"could not be verified ({summary}). UNKNOWN is never a pass."
        )
    else:
        head = f"FAILED: {counts[CheckStatus.FAIL]} of {total} checks failed ({summary})."
    lines = ["", "RESULT", *wrapped(head)]
    if warned:
        lines += wrapped(f"WARN (it passes; read its reason under CHECKS): {', '.join(warned)}.")
    lines += wrapped(f"exit code {code}")
    lines += wrapped(
        "This says only that the listed checks gave this result in this run, over this window. "
        "It is not a statement about any other moment."
    )
    if report.not_verified:
        lines += wrapped(
            f"{len(report.not_verified)} items are listed under NOT VERIFIED: this run did not "
            "establish them and they are not part of the result."
        )
    lines += wrapped(
        "This command only reads public data. It used no key, placed no order and changed "
        "nothing on the exchange or in your account."
    )
    return lines


def check_report_lines(''')
s = s.replace("    lines += verdict_lines(report)\n", "    lines += verdict_block(report)\n")
p.write_text(s, encoding='utf-8', newline='\n')
