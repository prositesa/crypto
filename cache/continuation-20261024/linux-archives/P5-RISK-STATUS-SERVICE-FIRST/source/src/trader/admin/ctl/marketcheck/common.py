"""Shared pieces of the market checks: statuses, findings and ASCII texts (pure).

"How does a check turn what it found into one PASS, WARN, FAIL or UNKNOWN with a reason?" Every
check of the market check builds a few ``Finding`` values (a status and, for anything but PASS, a
sentence) and ``conclude`` makes the ``CheckResult`` of the preflight model out of them. The worst
finding decides, in the order FAIL, UNKNOWN, WARN, PASS: an unproven fact outranks a warning and a
failure outranks both. A finding that is not PASS and says nothing is refused loudly by the model
(a verdict without a reason does not exist), so ``conclude`` supplies a fail-closed sentence rather
than let a check disappear.

Owner document: MARKET_INTELLIGENCE.md section 11 (MI-Q01 to MI-Q09: what is judged and what it
    means); research/binance.md BX-DC-06 (a failed read is UNKNOWN, never "nothing there");
    DEPLOYMENT_DESKTOP.md 8.3 (every failure prints the check name, the measured value and the fix);
    the Phase 3 design of 2026-10-10 (task T15).
Filled in: Phase 3 (AR-P-03), READ SIDE ONLY.

Every text that reaches the report is ASCII: the PC console is cp1256 and five TRADING symbols have
Chinese names (LIVE 2026-10-10), so a symbol is written with ``name_list`` or ``ascii_text`` and a
non-ASCII character becomes a ``\\uXXXX`` escape. A check id never contains symbol text.
"""

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from types import MappingProxyType
from typing import Final

from trader.admin.ctl.preflight.model import MAX_TEXT_CHARS, CheckResult, CheckStatus
from trader_domain.market_quality import InputKind, InputVerdict, VerdictStatus

MAX_NAMES: Final = 5
"""Engineering bound, no document id: names a sentence of a check lists before "and N more"."""

MS_PER_TENTH: Final = 100
TENTHS_PER_SECOND: Final = 10
ELLIPSIS: Final = "..."
LIST_SEPARATOR: Final = ", "
NO_REASON_TEXT: Final = (
    "no reason was recorded for this verdict (internal error); it is treated as not passing"
)
"""What ``conclude`` says when a finding that is not PASS carries no sentence."""

_STATUS_RANK: Final = MappingProxyType(
    {
        CheckStatus.PASS: 0,
        CheckStatus.WARN: 1,
        CheckStatus.UNKNOWN: 2,
        CheckStatus.FAIL: 3,
    }
)
_FROM_VERDICT: Final = MappingProxyType(
    {
        VerdictStatus.PASS: CheckStatus.PASS,
        VerdictStatus.WARN: CheckStatus.WARN,
        VerdictStatus.FAIL: CheckStatus.FAIL,
        VerdictStatus.UNKNOWN: CheckStatus.UNKNOWN,
    }
)


def check_status_of(status: VerdictStatus) -> CheckStatus:
    """The check status that a verdict status stands for (UNKNOWN stays UNKNOWN, never PASS)."""
    return _FROM_VERDICT[status]


def worst(statuses: Iterable[CheckStatus]) -> CheckStatus:
    """The worst status of ``statuses``: FAIL, then UNKNOWN, then WARN, then PASS (PASS if none)."""
    return max(statuses, key=_STATUS_RANK.__getitem__, default=CheckStatus.PASS)


@dataclass(frozen=True, slots=True)
class Finding:
    """One thing a check found: a status and, for anything but PASS, the sentence that says why."""

    status: CheckStatus
    text: str = ""


def passed(text: str = "") -> Finding:
    """A PASS finding; ``text`` is an optional note that stays in the detail."""
    return Finding(CheckStatus.PASS, text)


def warn(text: str) -> Finding:
    """A WARN finding: the check passes with this reason."""
    return Finding(CheckStatus.WARN, text)


def fail(text: str) -> Finding:
    """A FAIL finding."""
    return Finding(CheckStatus.FAIL, text)


def unknown(text: str) -> Finding:
    """An UNKNOWN finding: the fact could not be read or proven (never a pass)."""
    return Finding(CheckStatus.UNKNOWN, text)


def ascii_text(text: str) -> str:
    """``text`` made safe for any console: printable ASCII, other characters escaped or ``?``."""
    printable = "".join(char if char.isprintable() else "?" for char in text)
    return printable.encode("ascii", "backslashreplace").decode("ascii")


def clip(text: str, limit: int = MAX_TEXT_CHARS) -> str:
    """``text`` as ASCII, cut to ``limit`` characters with "..." when it was longer."""
    safe = ascii_text(text)
    if len(safe) <= limit:
        return safe
    return safe[: limit - len(ELLIPSIS)].rstrip() + ELLIPSIS


def name_list(names: Sequence[str], limit: int = MAX_NAMES) -> str:
    """Comma-joined names (ASCII), at most ``limit``, then "and N more"; "none" for no name."""
    if not names:
        return "none"
    shown = [ascii_text(name) for name in names[:limit]]
    text = LIST_SEPARATOR.join(shown)
    extra = len(names) - len(shown)
    return text if extra <= 0 else f"{text} and {extra} more"


def counts_text(counts: Mapping[str, int], *, skip_zero: bool = True) -> str:
    """``name count`` pairs in the order given, zero counts left out unless ``skip_zero`` is off."""
    parts = [f"{name} {count}" for name, count in counts.items() if count or not skip_zero]
    return LIST_SEPARATOR.join(parts) if parts else "none"


def seconds_text(milliseconds: int | None) -> str:
    """An age in milliseconds as seconds with one decimal ("0.3 s"), or "not seen"."""
    if milliseconds is None:
        return "not seen"
    tenths = max(milliseconds, 0) // MS_PER_TENTH
    return f"{tenths // TENTHS_PER_SECOND}.{tenths % TENTHS_PER_SECOND} s"


def plural(count: int, noun: str) -> str:
    """``1 symbol`` and ``2 symbols``."""
    return f"{count} {noun}" if count == 1 else f"{count} {noun}s"


def input_of(inputs: Sequence[InputVerdict], kind: InputKind) -> InputVerdict | None:
    """The verdict of the input of ``kind`` among ``inputs``, or None."""
    for item in inputs:
        if item.kind is kind:
            return item
    return None


def reasons_text(verdict: InputVerdict) -> str:
    """The rule ids behind a verdict, comma-joined (``MD-05.LAG_ABOVE_WARN, ...``)."""
    return LIST_SEPARATOR.join(reason.value for reason in verdict.reasons)


def evidence_text(verdict: InputVerdict) -> str:
    """The numbers behind a verdict (``samples=300, lag_p95_ms=210``), empty if there are none."""
    return LIST_SEPARATOR.join(f"{name}={value}" for name, value in verdict.evidence)


def finding_of_input(verdict: InputVerdict, subject: str) -> Finding:
    """The finding that an input verdict of the hub stands for: its status, its rule ids, numbers.

    A PASS carries no sentence. Anything else says ``subject``, the state and the rules behind it.
    """
    status = check_status_of(verdict.status)
    if status is CheckStatus.PASS:
        return passed()
    numbers = evidence_text(verdict)
    suffix = f" ({numbers})" if numbers else ""
    return Finding(status, f"{subject} is {verdict.state.value}: {reasons_text(verdict)}{suffix}.")


def conclude(
    *,
    check_id: str,
    title: str,
    required: str,
    observed: str,
    findings: Sequence[Finding],
    sources: tuple[str, ...] = (),
) -> CheckResult:
    """The ``CheckResult`` of a check: the worst finding decides, the sentences are the detail.

    No finding at all is UNKNOWN: a check that looked at nothing proved nothing. A PASS keeps the
    notes of its PASS findings as detail; a WARN, FAIL or UNKNOWN lists the sentences of every
    finding that is not PASS first, then the notes.
    """
    status = worst(item.status for item in findings) if findings else CheckStatus.UNKNOWN
    problems = [item.text for item in findings if item.status is not CheckStatus.PASS and item.text]
    notes = [item.text for item in findings if item.status is CheckStatus.PASS and item.text]
    sentences = [*problems, *notes]
    if not findings:
        sentences = ["the check had nothing to look at, so nothing is proven"]
    elif status is not CheckStatus.PASS and not problems:
        sentences = [NO_REASON_TEXT, *notes]
    return CheckResult(
        check_id=check_id,
        title=clip(title),
        status=status,
        observed=clip(observed),
        required=clip(required),
        detail=clip(" ".join(sentences)),
        sources=sources,
    )
