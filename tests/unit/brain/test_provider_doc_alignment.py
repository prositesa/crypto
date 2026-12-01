"""The phase 7 and 8 owner documents agree with RULES-PRECEDENCE, the Gemini decision and the code.

Slice P78-1-docs (PR #42) aligned the owner documents with `spec/RULES-PRECEDENCE.md` (the voids
of 2026-10-10: the terms gate AP-40, the PRB-nn probe plan, provider-specific lockdown probes and
soak requirements; the amendment of M§4 and M§80 of 2026-10-15) and with
`spec/gemini-priority-2026-10-23.md`. The alignment keeps the 2026-10-09 wording visible and marks
it (ALIGNED 2026-10-29, VOID, SUPERSEDED, "was", "former"). Each check below is a findings function
over the document texts: it finds nothing in the documents as they stand, and the self-checks at
the end show that it finds the change it exists for: a voided gate stated again as a requirement,
a code or spec reference that no longer resolves, a vendor fact or a brain rule that contradicts
the code or the user's answers, or the local model's phase treated as undecided while RD-Q-02 is
in force.

The facts come from their owners, never typed in twice: the terms chips from
``trader_domain.brain_catalog``, the agy argv from ``brain_specs``, the accepted sign-in method from
``brain_cli``, the registered exit names from ``trader.config.keys``, the M§80 statuses from the
master prompt and the dates of the voids and of the amendment from RULES-PRECEDENCE itself.
"""

import importlib
import re
from collections.abc import Callable, Mapping
from functools import cache, partial
from types import MappingProxyType
from typing import Final, NamedTuple

import pytest

from tests.conftest import PROJECT_ROOT
from trader.config.keys import PHASE_EXIT_NAMES
from trader_domain.brain_catalog import PLANS_OF, ProviderId, TermsStatus, VendorPlan, terms_of
from trader_domain.brain_cli import ACCEPTED_AUTH_METHODS
from trader_domain.brain_specs import AGY_ARGV

DOCS: Final = PROJECT_ROOT / "docs"
SPEC: Final = DOCS / "spec"
OWNER_DOCUMENTS: Final = (
    "ARCHITECTURE.md",
    "AI_PROVIDERS.md",
    "DEPLOYMENT_DESKTOP.md",
    "README.md",
    "GLOSSARY.md",
    "SECURITY.md",
    "RISK_PORTFOLIO.md",
)
# Every owner document but ARCHITECTURE has this section; ARCHITECTURE has its paragraph.
AMENDMENT_HEADING: Final = "## Amendments 2026-10-29"
ARCHITECTURE_ALIGNMENT: Final = "AR-P-07 and AR-P-08 alignment (2026-10-29)."
ALIGNED: Final = "ALIGNED 2026-10-29"
# A voided gate, key or state of RULES-PRECEDENCE (2026-10-10) and the Gemini decision (2026-10-23).
VOIDED: Final = re.compile(
    r"PRB-\d\d|`lockdown_violations`|`auth_soak_days`|`prb15_thresholds_met`"
    r"|`gemini_enabled_without_prb12`|DISABLED in v1|DISABLED slot|terms[- ]gate"
    r"|READY only if its probes pass|no enable control|interface-conforming stub"
    r"|PROV\.TERMS_BLOCKED"
)
# A stale STATE claim: never a mere procedure name such as "PRB-19", and never the DISABLE PROVIDER
# mechanism itself, which stays for a lockdown violation, an old CLI or the user's switch.
STALE_STATE: Final = re.compile(
    r"DISABLED in v1|DISABLED slot|interface-conforming stub|no enable control"
    r"|READY only if its probes pass|`auth_soak_days`|`gemini_enabled_without_prb12`"
    r"|[Gg]emini (?:DISABLED|disabled)|[Tt]erms[^|]{0,80}DISABLE PROVIDER|moves to DISABLED"
    r'|vendor "no" (?:still )?disables|terms-gate state|[Tt]erms gate closed by default until'
    r"|closed until (?:a )?(?:reply|replies)|sign-in 10 and 14 days"
)
# A line that keeps a stale state must say, somewhere on it, that the state is void or superseded:
# "was", "former" or "optional" there may speak of something else on the line, and the label
# "Historical platform record" makes only the Windows mechanisms history, not the provider rules
# (review of PR #42).
STRONG_MARKER: Final = re.compile(
    r"\bVOID\b|\bvoid\b|SUPERSEDED|superseded|ALIGNED 2026-10-29|[Ss]tatus 2026-10-29"
)
# What marks a clause as history or as the voiding itself.
MARKER: Final = re.compile(
    r"\bVOID\b|\bvoid\b|SUPERSEDED|superseded|\bformer\b|\b[Ww]as\b|\bhistory\b|\boptional\b"
    r"|not required|no longer|not (?:a |product )?gates?\b|\bn/a\b|NOT REQUESTED|NOT APPLICABLE"
)
# The current statement after an alignment marker ends at the cell or where history is quoted.
CURRENT_END: Final = re.compile(r"\||follows as history|text follows")
CLAUSE_SPLIT: Final = re.compile(r";|\. ")
# Rows whose whole definition the user voided: the cell opens with the voiding.
VOIDED_ROWS: Final = (("AI_PROVIDERS.md", "| AP-40 |"), ("README.md", "| RD-P-07 |"))
# Passages left as asked or owned by another lane: the Phase 6 rows (Phase 6 lane), and the
# questions as asked whose status line above them carries the alignment (ARCHITECTURE Open
# questions, AI_PROVIDERS Open questions).
LEFT_AS_IS: Final = (
    "| AR-P-06 |",
    "| 6 | ChatGPT provider",
    "| Q-AR-02 |",
    "| Q-AR-05 |",
    "| OQ-AP-08 |",
)
PHASE_ROWS: Final = (
    ("ARCHITECTURE.md", "| AR-P-07 |"),
    ("ARCHITECTURE.md", "| AR-P-08 |"),
    ("README.md", "| 7 | Claude provider |"),
    ("README.md", "| 8 | Gemini provider"),
)
EXIT_KEYS_AND_PROBES: Final = re.compile(
    r"PRB-\d\d|`lockdown_violations`|`auth_soak_days`|`prb15_thresholds_met`"
    r"|`gemini_enabled_without_prb12`"
)
FORMER_REACH: Final = 60
NO_ENTRY: Final = re.compile(r"`keys\.PHASE_EXIT_NAMES` has no entry for phase (\d+)")
HOLDS: Final = re.compile(r"`keys\.PHASE_EXIT_NAMES` holds phases ([0-9][0-9, and]*)")
# A backticked brain module of L0 (bare or under trader_domain), or a name of trader.config.keys.
CODE_REF: Final = re.compile(
    r"`((?:trader_domain\.)?brain_[a-z_]+(?:\.[A-Za-z_][A-Za-z0-9_]*)*|keys\.[A-Z_][A-Z0-9_]*)`"
)
SPEC_REF: Final = re.compile(r"`(?:docs/)?spec/([A-Za-z0-9_.-]+\.md)`")
M80_LIST: Final = re.compile(r"Connected(?:, | / )Authentication Required")
M80_REACH: Final = 120
CANARY: Final = '{"ok": true, "echo": "<nonce>"}'  # brain plan B6 "Canary: a 2-field schema"
# The plans the AI_PROVIDERS sentence "the Claude Pro and Max chip" speaks of.
CLAUDE_CONSUMER_PLANS: Final = (VendorPlan.CLAUDE_PRO, VendorPlan.CLAUDE_MAX)
BARE_PROBE_WAIT: Final = re.compile(r"waits for (?:no|a) probe")
PRB_PROBE_WAIT: Final = re.compile(r"waits for (?:no|a) PRB-nn probe[^.]*")
NO_GATE: Final = "Now no gate"  # the current half of the GL 1.2 agy_cli gate cell
UNDECIDED_PLACEMENT: Final = re.compile(
    r"open again|placement open|open whether|is open for the user"
)
VOID_SINCE: Final = re.compile(
    r"(?:[Vv]oid|VOID)[a-z ]{0,30} since (20\d\d-\d\d-\d\d)"
    r"|[Ss]ince (20\d\d-\d\d-\d\d) the (?:PRB-nn|soak)"
)
PRECEDENCE_DATE: Final = re.compile(r"RULES-PRECEDENCE(?:\.md`)?[,:]? \(?(20\d\d-\d\d-\d\d)")

Texts = Mapping[str, str]
Check = Callable[[Texts], list[str]]


@cache
def documents() -> Mapping[str, str]:
    """The owner documents as they stand, by file name (read once per session)."""
    return MappingProxyType(
        {name: (DOCS / name).read_text(encoding="utf-8") for name in OWNER_DOCUMENTS}
    )


def _rows(text: str, prefix: str) -> list[str]:
    return [line for line in text.splitlines() if line.startswith(prefix)]


def _cells(row: str) -> list[str]:
    return [cell.strip() for cell in row.strip().strip("|").split("|")]


def _numbered(texts: Texts) -> list[tuple[str, int, str]]:
    return [
        (name, number, line)
        for name, text in texts.items()
        for number, line in enumerate(text.splitlines(), 1)
    ]


def m80_statuses() -> tuple[str, ...]:
    """The five statuses of M§80, read from the master prompt."""
    prompt = (SPEC / "master-prompt.md").read_text(encoding="utf-8")
    section = prompt.split("## 80.", 1)[1]
    listed = re.search(r"Each shows ([^.]+)\.", section)
    assert listed is not None
    return tuple(status.strip() for status in listed.group(1).split(" / "))


def precedence_dates() -> tuple[str, str]:
    """The date of the voids and of the amendment of M§4 and M§80, from RULES-PRECEDENCE."""
    text = (SPEC / "RULES-PRECEDENCE.md").read_text(encoding="utf-8")
    declared = re.search(r"declared by the user on (20\d\d-\d\d-\d\d)", text)
    amended = re.search(r"## User amendments to the master prompt \((20\d\d-\d\d-\d\d)", text)
    assert declared is not None
    assert amended is not None
    return declared.group(1), amended.group(1)


# --- voided gates are never stated again as current requirements -----------------------------
def aligned_clause_findings(texts: Texts) -> list[str]:
    """After each alignment marker, up to the end of its cell or to the quoted history, every
    clause that names a voided gate also says it is void, former or history."""
    findings: list[str] = []
    for name, number, line in _numbered(texts):
        if line.startswith(LEFT_AS_IS):
            continue
        for segment in line.split(ALIGNED)[1:]:
            end = CURRENT_END.search(segment)
            current = segment[: end.start()] if end else segment
            findings += [
                f"{name}:{number}: {clause.strip()[:120]}"
                for clause in CLAUSE_SPLIT.split(current)
                if VOIDED.search(clause) and not MARKER.search(clause)
            ]
    return findings


def stale_state_findings(texts: Texts) -> list[str]:
    """No line claims a voided state (DISABLED Gemini, the terms-change disable, the terms-gate
    state, the probe-gated READY, the soak key) without saying that it is void or superseded."""
    return [
        f"{name}:{number}: {line[:100]}"
        for name, number, line in _numbered(texts)
        if STALE_STATE.search(line)
        and not STRONG_MARKER.search(line)
        and not line.startswith(LEFT_AS_IS)
    ]


def voided_row_findings(texts: Texts) -> list[str]:
    """A definition row the user voided as a whole (AP-40, RD-P-07) opens with the voiding."""
    findings: list[str] = []
    for name, prefix in VOIDED_ROWS:
        rows = _rows(texts[name], prefix)
        if not rows:
            findings.append(f"{name}: no {prefix} row")
        findings += [
            f"{name}: {prefix} opens with {row[len(prefix) :].lstrip()[:40]!r}"
            for row in rows
            if not row[len(prefix) :].lstrip().startswith("VOID")
        ]
    return findings


def phase_row_findings(texts: Texts) -> list[str]:
    """In the Phase 7 and 8 rows every old probe or exit key comes after VOID, or right after
    "former"."""
    findings: list[str] = []
    for name, prefix in PHASE_ROWS:
        rows = _rows(texts[name], prefix)
        if len(rows) != 1:
            findings.append(f"{name}: {len(rows)} rows start with {prefix!r}")
            continue
        for hit in EXIT_KEYS_AND_PROBES.finditer(rows[0]):
            before = rows[0][: hit.start()]
            if "VOID" not in before and "former" not in before[-FORMER_REACH:]:
                findings.append(f"{name}: {prefix} {hit.group()}")
    return findings


def ar_d_05_findings(texts: Texts) -> list[str]:
    """AR-D-05 decides a connected Gemini, and the local model in Phase 8 by RD-Q-02, before its
    alignment note."""
    lines = [line for line in texts["ARCHITECTURE.md"].splitlines() if line.startswith("AR-D-05")]
    if len(lines) != 1:
        return [f"ARCHITECTURE.md: {len(lines)} AR-D-05 lines"]
    decision = lines[0].split(ALIGNED, 1)[0]
    wanted = ("as a real, connected provider", "adds the local model", "RD-Q-02")
    findings = [f"AR-D-05 decision lacks {part!r}" for part in wanted if part not in decision]
    if "DISABLED" in decision:
        findings.append("AR-D-05 decision names DISABLED")
    return findings


def exit_name_findings(texts: Texts, registered: Mapping[int, tuple[str, ...]]) -> list[str]:
    """What the documents say of the registered exit names is true: AR-P-07 and AR-P-08 list every
    registered name of their phase, or say that none is registered while none is."""
    findings: list[str] = []
    for name, number, line in _numbered(texts):
        findings += [
            f"{name}:{number}: phase {hit.group(1)} is registered"
            for hit in NO_ENTRY.finditer(line)
            if int(hit.group(1)) in registered
        ]
        findings += [
            f"{name}:{number}: holds phases {hit.group(1)!r}, registered {sorted(registered)}"
            for hit in HOLDS.finditer(line)
            if {int(n) for n in re.findall(r"\d+", hit.group(1))} != set(registered)
        ]
    for phase in (7, 8):
        prefix = f"| AR-P-0{phase} |"
        rows = _rows(texts["ARCHITECTURE.md"], prefix)
        row = rows[0] if len(rows) == 1 else ""
        if phase in registered:
            findings += [f"{prefix} lacks `{n}`" for n in registered[phase] if f"`{n}`" not in row]
            if "not registered yet" in row:
                findings.append(f"{prefix} says not registered yet")
        elif "not registered yet" not in row or f"has no entry for phase {phase}" not in row:
            findings.append(f"{prefix} does not say that phase {phase} has no exit names yet")
    return findings


# --- references resolve -----------------------------------------------------------------------
def _resolves(dotted: str) -> bool:
    if dotted.startswith("keys."):
        module, attributes = "trader.config.keys", dotted.split(".")[1:]
    else:
        parts = dotted.removeprefix("trader_domain.").split(".")
        module, attributes = f"trader_domain.{parts[0]}", parts[1:]
    try:
        target: object = importlib.import_module(module)
    except ModuleNotFoundError:
        return False
    for attribute in attributes:
        if not hasattr(target, attribute):
            return False
        target = getattr(target, attribute)
    return True


def code_reference_findings(texts: Texts) -> list[str]:
    """Every backticked brain module of L0 (and its names) and every `keys.` name resolves."""
    return [
        f"{name}: `{hit.group(1)}`"
        for name, text in texts.items()
        for hit in CODE_REF.finditer(text)
        if not _resolves(hit.group(1))
    ]


def spec_reference_findings(texts: Texts) -> list[str]:
    """Every backticked `spec/<name>.md` exists under docs/spec."""
    return sorted(
        {
            f"{name}: spec/{cited}"
            for name, text in texts.items()
            for cited in SPEC_REF.findall(text)
            if not (SPEC / cited).is_file()
        }
    )


# --- vendor facts and M§80 agree with their owners --------------------------------------------
def terms_chip_findings(texts: Texts) -> list[str]:
    """The GL terms-chip line lists every terms status, in the order of TermsStatus."""
    lines = _rows(texts["GLOSSARY.md"], "- terms chip:")
    listed = re.search(r"\(([A-Z_, ]+(?: or [A-Z_]+)?)\)", lines[0]) if len(lines) == 1 else None
    if listed is None:
        return ["GLOSSARY.md: no terms chip line with a status list"]
    statuses = re.findall(r"[A-Z_]{4,}", listed.group(1))
    expected = [status.value for status in TermsStatus]
    return [] if statuses == expected else [f"terms chip lists {statuses}, not {expected}"]


def register_chip_findings(texts: Texts) -> list[str]:
    """The Claude Pro and Max chip and the chip of every consumer Gemini plan in AI_PROVIDERS are
    the register's."""
    text = texts["AI_PROVIDERS.md"]
    claude = re.search(r"the Claude Pro and Max chip is ([A-Z_]+)", text)
    gemini = re.search(r"every consumer Gemini plan \([^)]*\) is therefore ([A-Z_]+)", text)
    if claude is None or gemini is None:
        return ["AI_PROVIDERS.md: the Claude or Gemini chip sentence is missing"]
    stated = [
        *((ProviderId.CLAUDE_CLI, plan, claude.group(1)) for plan in CLAUDE_CONSUMER_PLANS),
        *((ProviderId.AGY_CLI, plan, gemini.group(1)) for plan in PLANS_OF[ProviderId.AGY_CLI]),
    ]
    findings: list[str] = []
    for provider, plan, chip in stated:
        record = terms_of(provider, plan)
        if record is None or record.status.value != chip:
            findings.append(f"{provider.value} {plan.value}: document {chip}, register {record}")
    return findings


def m80_findings(texts: Texts) -> list[str]:
    """Every M§80 status list names all five statuses of the master prompt."""
    statuses = m80_statuses()
    return [
        f"{name}: {text[hit.start() : hit.start() + 90]}"
        for name, text in texts.items()
        for hit in M80_LIST.finditer(text)
        if not all(status in text[hit.start() : hit.start() + M80_REACH] for status in statuses)
    ]


def agy_argv_findings(texts: Texts) -> list[str]:
    """The GL 1.2 agy row names only flags of the shipped argv, and never --sandbox."""
    rows = [row for row in _rows(texts["GLOSSARY.md"], "| `agy_cli` |") if "`agy -p`" in row]
    if len(rows) != 1:
        return [f"GLOSSARY.md: {len(rows)} GL 1.2 agy rows"]
    flags = re.findall(r"--[a-z][a-z-]*", _cells(rows[0])[2])
    findings = [f"agy flag {flag} not in AGY_ARGV" for flag in flags if flag not in AGY_ARGV]
    if not flags:
        findings.append("the GL 1.2 agy row names no flag")
    if "--sandbox" in rows[0]:
        findings.append("the GL 1.2 agy row names --sandbox")
    return findings


def status_probe_findings(texts: Texts) -> list[str]:
    """Every `authMethod` the documents require is one the B5 status probe accepts."""
    named = [
        (name, method)
        for name, text in texts.items()
        for method in re.findall(r"`authMethod`(?: must be| must show)? `([a-z_.]+)`", text)
    ]
    findings = [
        f"{name}: {method}" for name, method in named if method not in ACCEPTED_AUTH_METHODS
    ]
    if not any(name == "GLOSSARY.md" for name, _ in named):
        findings.append("GLOSSARY.md: the status probe names no authMethod")
    return findings


# --- brain rules, probe wording, local model, dates and amendment records ---------------------
def brain_rule_findings(texts: Texts) -> list[str]:
    """The canary is B6's two fields; one repair at most; the seat may fall back so the
    opportunity is not lost, and no brain decides alone because the moderator decides
    (readme-answers 2026-10-15; brain plan C24)."""
    glossary = texts["GLOSSARY.md"]
    findings: list[str] = []
    canary = _rows(glossary, "- canary:")
    if len(canary) != 1 or CANARY not in canary[0]:
        findings.append("GL canary line lacks the B6 schema")
    seat = _rows(glossary, "- seat fallback:")
    line = seat[0] if len(seat) == 1 else ""
    wanted = ("may pass", "so the opportunity is not lost", "ever decides alone", "moderator")
    findings += [f"GL seat fallback lacks {part!r}" for part in wanted if part not in line]
    if "may decide alone" in line:
        findings.append("GL seat fallback lets a brain decide alone")
    for name in ("GLOSSARY.md", "AI_PROVIDERS.md"):
        if "at most one repair call" not in texts[name]:
            findings.append(f"{name}: no 'at most one repair call'")
    findings += [
        f"{name}: {hit.group()}"
        for name, text in texts.items()
        for hit in re.finditer(r"at most (?:two|three|four|\d+) repair", text)
    ]
    ar_p_08 = "".join(_rows(texts["ARCHITECTURE.md"], "| AR-P-08 |"))
    if "may fall back" not in ar_p_08 or "seat falls back" in ar_p_08:
        findings.append("AR-P-08: the seat may fall back, it is not said to fall back always")
    return findings


def probe_wording_findings(texts: Texts) -> list[str]:
    """Only the PRB-nn probes are void: a sentence that says a provider waits for no probe names the
    PRB-nn probes and says what READY still follows (official sign-in, status probe, canary: B6)."""
    findings = [
        f"{name}: {hit.group()}"
        for name, text in texts.items()
        for hit in BARE_PROBE_WAIT.finditer(text)
    ]
    findings += [
        f"{name}: {hit.group()[:90]}"
        for name, text in texts.items()
        for hit in PRB_PROBE_WAIT.finditer(text)
        if "status probe" not in hit.group() or "canary" not in hit.group()
    ]
    glossary = texts["GLOSSARY.md"]
    claude = [
        row.split(ALIGNED, 1)[1] for row in _rows(glossary, "| `claude_cli` |") if ALIGNED in row
    ]
    if not any("status probe" in part and "canary" in part for part in claude):
        findings.append("GL 1.2 claude_cli: no status probe and canary before use")
    agy = [row.split(NO_GATE, 1)[1] for row in _rows(glossary, "| `agy_cli` |") if NO_GATE in row]
    if not any("canary" in part for part in agy):
        findings.append("GL 1.2 agy_cli: no canary before use")
    return findings


def local_model_findings(texts: Texts) -> list[str]:
    """RD-Q-02 (local model in Phase 8) is in force until the user answers: the Phase 8 names keep
    the local model, and no line treats its phase as undecided."""
    findings: list[str] = []
    for name, prefix in PHASE_ROWS[1::2]:
        rows = _rows(texts[name], prefix)
        if len(rows) != 1 or "local model" not in _cells(rows[0])[1]:
            findings.append(f"{name}: the Phase 8 name lacks the local model")
    for name, number, line in _numbered(texts):
        if "local model" in line and UNDECIDED_PLACEMENT.search(line):
            findings.append(f"{name}:{number}: the local model's phase is called undecided")
        if "RD-Q-02" in line and "B14" in line and "in force" not in line:
            findings.append(f"{name}:{number}: B14 named beside RD-Q-02 without 'in force'")
    return findings


def precedence_date_findings(texts: Texts) -> list[str]:
    """Every void is dated with the declaration of RULES-PRECEDENCE, and every dated citation of it
    names the declaration or the amendment of M§4 and M§80."""
    declared, amended = precedence_dates()
    findings: list[str] = []
    for name, number, line in _numbered(texts):
        for hit in VOID_SINCE.finditer(line):
            date = hit.group(1) or hit.group(2)
            if date != declared:
                findings.append(f"{name}:{number}: void since {date}")
        findings += [
            f"{name}:{number}: RULES-PRECEDENCE {hit.group(1)}"
            for hit in PRECEDENCE_DATE.finditer(line)
            if hit.group(1) not in {declared, amended}
        ]
    return findings


def amendment_record_findings(texts: Texts) -> list[str]:
    """Each aligned document records the alignment: its Amendments 2026-10-29 section, or the
    alignment paragraph of ARCHITECTURE."""
    findings = [
        f"{name}: no {AMENDMENT_HEADING!r} section"
        for name, text in texts.items()
        if name != "ARCHITECTURE.md"
        and not any(line.startswith(AMENDMENT_HEADING) for line in text.splitlines())
    ]
    if not any(
        line.startswith(ARCHITECTURE_ALIGNMENT) for line in texts["ARCHITECTURE.md"].splitlines()
    ):
        findings.append("ARCHITECTURE.md: no alignment paragraph")
    return findings


CHECKS: Final[Mapping[str, Check]] = {
    "aligned_clause": aligned_clause_findings,
    "stale_state": stale_state_findings,
    "voided_row": voided_row_findings,
    "phase_row": phase_row_findings,
    "ar_d_05": ar_d_05_findings,
    "exit_names": partial(exit_name_findings, registered=PHASE_EXIT_NAMES),
    "code_reference": code_reference_findings,
    "spec_reference": spec_reference_findings,
    "terms_chip": terms_chip_findings,
    "register_chip": register_chip_findings,
    "m80": m80_findings,
    "agy_argv": agy_argv_findings,
    "status_probe": status_probe_findings,
    "brain_rule": brain_rule_findings,
    "probe_wording": probe_wording_findings,
    "local_model": local_model_findings,
    "precedence_date": precedence_date_findings,
    "amendment_record": amendment_record_findings,
}


@pytest.mark.parametrize("check", sorted(CHECKS))
def test_the_owner_documents_pass_the_check(check: str) -> None:
    assert CHECKS[check](documents()) == []


@pytest.mark.parametrize("phase", [7, 8])
def test_registering_the_exit_names_of_a_phase_makes_its_row_stale(phase: int) -> None:
    """Registering phase 7 or 8 in keys makes AR-P-07 or AR-P-08 wrong until the row lists the
    names (the docs_updated part of that exit)."""
    registered = {**PHASE_EXIT_NAMES, phase: ("canary_pass",)}
    assert exit_name_findings(documents(), registered) != []


# --- self-checks: each check finds the change it exists for ------------------------------------
class Mutant(NamedTuple):
    """One changed passage: in ``document`` the text ``old`` (found once) becomes ``new``, and the
    check named ``check`` must find it."""

    name: str
    document: str
    old: str
    new: str
    check: str


# The first group are the reviewer's mutants of PR #42 (MA*, MP*, MG*, MD*, MS*, MR*, MX1; MA3, MA4,
# MG6 and MR1 re-anchored on the text of the review round); the N* group covers the fixes of that
# round (probe wording, RD-Q-02, the amendment records, the seat fallback reason, the stale lines
# left in SECURITY, GLOSSARY, README, AI_PROVIDERS and RISK_PORTFOLIO, the precedence citation).
_AR_P_07_VOID: Final = (
    "VOID as product rules since 2026-10-10 (`spec/RULES-PRECEDENCE.md`: provider-specific lockdown"
    " probes, the PRB-nn probe plan, soak requirements and every other architecture gate the master"
    " prompt does not state): the former tests PRB-01..07, PRB-18 and VP-01 and the former keys"
    " `lockdown_violations` = 0 (counted by those probes) and `auth_soak_days` = 14 |"
)
_RD_P_07_NOTE: Final = (
    "VOID since 2026-10-10 (RULES-PRECEDENCE) and superseded by the amendment of M§4 and M§80"
    " (2026-10-15), ALIGNED 2026-10-29: no provider waits for a PRB-nn probe, a vendor reply or a"
    " recorded acceptance; a provider becomes READY after its official sign-in, its status probe"
    " (none for agy) and one canary (brain plan B6); each provider's terms status is a chip beside"
    " its Enable switch and gates nothing. The 2026-10-09 text follows as history only: "
)
MUTANTS: Final = (
    Mutant(
        "MA1",
        "ARCHITECTURE.md",
        _AR_P_07_VOID,
        "Gates: PRB-01..07, PRB-18 and VP-01 must pass; exit keys `lockdown_violations` = 0 and"
        " `auth_soak_days` = 14 |",
        "phase_row",
    ),
    Mutant(
        "MA1-clause",
        "ARCHITECTURE.md",
        "a proposal awaits the user's approval, as in AR-P-07, and the formal exit follows"
        " Phase 7's (M§84).",
        "Gates: PRB-01..07, PRB-18 and VP-01 must pass; exit keys `lockdown_violations` = 0 and"
        " `auth_soak_days` = 14.",
        "aligned_clause",
    ),
    Mutant(
        "MA2",
        "ARCHITECTURE.md",
        "a real, connected provider, not a DISABLED slot (decision of 2026-10-23)",
        "a DISABLED slot until PRB-12 (RD-Q-24)",
        "phase_row",
    ),
    Mutant(
        "MA3",
        "ARCHITECTURE.md",
        "Phase 8 builds the Gemini provider (`agy_cli`, `providers/gemini`) as a real, connected"
        " provider,",
        "Phase 8 keeps the Gemini provider (`agy_cli`, `providers/gemini`) DISABLED in v1 until"
        " PRB-12 passes,",
        "ar_d_05",
    ),
    Mutant(
        "MA4",
        "ARCHITECTURE.md",
        "The Phase 7 exit names are registered in `keys.PHASE_EXIT_NAMES`:",
        "(`keys.PHASE_EXIT_NAMES` has no entry for phase 7)",
        "exit_names",
    ),
    Mutant(
        "MA5",
        "ARCHITECTURE.md",
        "`spec/gemini-priority-2026-10-23.md`: remove DISABLED",
        "`spec/gemini-priority-2026-10-32.md`: remove DISABLED",
        "spec_reference",
    ),
    Mutant(
        "MA6",
        "ARCHITECTURE.md",
        "shown as Connected, Authentication Required, Unavailable, Rate Limited or Error, with no"
        " secret in logs",
        "shown as Connected, Authentication Required, Unavailable or Error, with no secret in logs",
        "m80",
    ),
    Mutant(
        "MP1",
        "AI_PROVIDERS.md",
        "| AP-40 | VOID since 2026-10-10",
        "| AP-40 | A subscription provider is READY only if its probes pass and its terms gate is"
        " OPEN. VOID since 2026-10-10",
        "voided_row",
    ),
    Mutant(
        "MP2",
        "AI_PROVIDERS.md",
        "- Current state: `agy_cli` is a real provider.",
        "- Shipped: an interface-conforming stub: `probe` returns DISABLED (POLICY,"
        " `PROV.TERMS_BLOCKED`), `run_episode` raises, nothing invokes `agy`.",
        "stale_state",
    ),
    Mutant(
        "MP3",
        "AI_PROVIDERS.md",
        "(`trader_domain.brain_catalog.TERMS_REGISTER`), and enabling",
        "(`trader_domain.brain_catalog.TERMS_REGISTRY`), and enabling",
        "code_reference",
    ),
    Mutant(
        "MP4",
        "AI_PROVIDERS.md",
        "the Claude Pro and Max chip is NOT_ALLOWED, Consumer Terms s.3",
        "the Claude Pro and Max chip is ALLOWED, Consumer Terms s.3",
        "register_chip",
    ),
    Mutant(
        "MP5",
        "AI_PROVIDERS.md",
        "(Free, AI Plus, AI Pro, AI Ultra) is therefore NOT_ALLOWED",
        "(Free, AI Plus, AI Pro, AI Ultra) is therefore UNCLEAR",
        "register_chip",
    ),
    Mutant(
        "MP7",
        "AI_PROVIDERS.md",
        "a schema-breaking answer gets at most one repair call (brain plan C24)",
        "a schema-breaking answer gets at most three repair calls (brain plan C24)",
        "brain_rule",
    ),
    Mutant(
        "MG2",
        "GLOSSARY.md",
        "(ALLOWED, UNCLEAR, NOT_ALLOWED or UNAVAILABLE)",
        "(ALLOWED, UNCLEAR or NOT_ALLOWED)",
        "terms_chip",
    ),
    Mutant(
        "MG3",
        "GLOSSARY.md",
        "headless `agy -p` with `--output-format json` and `--json-schema`",
        "headless `agy -p` with `--output-format stream-json` and `--sandbox`",
        "agy_argv",
    ),
    Mutant(
        "MG4",
        "GLOSSARY.md",
        "(brain plan 5.2, `brain_specs.AGY_ARGV`)",
        "(brain plan 5.2, `brain_specs.AGY_ARGS`)",
        "code_reference",
    ),
    Mutant(
        "MG5",
        "GLOSSARY.md",
        '{"ok": true, "echo": "<nonce>"}, run after sign-in',
        '{"ok": true}, run after sign-in',
        "brain_rule",
    ),
    Mutant(
        "MG6",
        "GLOSSARY.md",
        "no brain, Gemini included, ever decides alone,",
        "Gemini may decide alone when every other brain abstains,",
        "brain_rule",
    ),
    Mutant(
        "MG7",
        "GLOSSARY.md",
        "whose `authMethod` must be `claude.ai`); agy has none.",
        "whose `authMethod` must be `oauth_token`); agy has none.",
        "status_probe",
    ),
    Mutant(
        "MD1",
        "DEPLOYMENT_DESKTOP.md",
        "| Card state: Connected, Authentication Required, Unavailable, Rate Limited or Error"
        " (M§80). Was (2026-10-09)",
        "| Card state: Connected, Authentication Required, Unavailable or Error (M§80). Was"
        " (2026-10-09)",
        "m80",
    ),
    Mutant(
        "MD2",
        "DEPLOYMENT_DESKTOP.md",
        "sees the NOT_ALLOWED terms chip beside Enable and enables knowingly; presses Test",
        "sees UNAVAILABLE (POLICY) with the M§4 sentence and no enable control; presses Test",
        "aligned_clause",
    ),
    Mutant(
        "MD3",
        "DEPLOYMENT_DESKTOP.md",
        "the wizard shows the provider's terms chip beside Enable as information",
        "the wizard blocks Enable until the terms-gate acceptance is recorded",
        "aligned_clause",
    ),
    Mutant(
        "MS1",
        "SECURITY.md",
        "superseded on 2026-10-15 and 2026-10-23, Gemini is connected and enabled only by the user"
        " (ALIGNED 2026-10-29).",
        "re-enabling needs PRB-12.",
        "stale_state",
    ),
    Mutant(
        "MS2",
        "SECURITY.md",
        "the lockdown is a tested property of the shipped argv and environment (brain plan B6) |",
        "the lockdown is a tested property of the shipped argv and environment (brain plan B6),"
        " proven again by PRB-03 and PRB-13 before enabling |",
        "aligned_clause",
    ),
    Mutant("MR1", "README.md", _RD_P_07_NOTE, "", "voided_row"),
    Mutant(
        "MR2",
        "README.md",
        "B12 router acceptance. Exit names await the user's approval. VOID since 2026-10-10",
        "B12 router acceptance. Exit keys: `lockdown_violations` = 0, `auth_soak_days` = 14. VOID"
        " since 2026-10-10",
        "phase_row",
    ),
    Mutant(
        "MX1",
        "AI_PROVIDERS.md",
        "ALIGNED 2026-10-29 (phases 7 and 8). Since 2026-10-10 the PRB-nn probe plan",
        "ALIGNED 2026-10-29 (phases 7 and 8). Since 2026-10-01 the PRB-nn probe plan",
        "precedence_date",
    ),
    Mutant(
        "N1-bare-probe",
        "AI_PROVIDERS.md",
        "`claude_cli` waits for no PRB-nn probe,",
        "`claude_cli` waits for no probe,",
        "probe_wording",
    ),
    Mutant(
        "N2-ready-dropped",
        "AI_PROVIDERS.md",
        "acceptance; a provider becomes READY after its official sign-in, its status probe"
        " (none for agy) and one canary (brain plan B6); the terms status",
        "acceptance; the terms status",
        "probe_wording",
    ),
    Mutant(
        "N3-glossary-claude",
        "GLOSSARY.md",
        "the status probe and one canary (brain plan B6), and the user's explicit enable;",
        "and the user's explicit enable;",
        "probe_wording",
    ),
    Mutant(
        "N4-ar-p-08-name",
        "ARCHITECTURE.md",
        "| AR-P-08 | 8 Gemini provider, local model |",
        "| AR-P-08 | 8 Gemini provider |",
        "local_model",
    ),
    Mutant(
        "N5-readme-name",
        "README.md",
        "| 8 | Gemini provider and local model |",
        "| 8 | Gemini provider (local model: placement open) |",
        "local_model",
    ),
    Mutant(
        "N6-open-again",
        "ARCHITECTURE.md",
        "and the local model stays in Phase 8 per RD-Q-02, which is in force;",
        "and the local model's phase is open again;",
        "local_model",
    ),
    Mutant(
        "N7-ar-d-05-local",
        "ARCHITECTURE.md",
        " provider, and adds the local model because M§84 has no phase for it (RD-Q-02, 2026-10-09,"
        " in force). ALIGNED",
        " provider. ALIGNED",
        "ar_d_05",
    ),
    Mutant(
        "N8-security-record",
        "SECURITY.md",
        "## Amendments 2026-10-29 (phases 7 and 8: owner-document alignment)",
        "## Notes of 2026-10-29",
        "amendment_record",
    ),
    Mutant(
        "N9-seat-reason",
        "GLOSSARY.md",
        "so the opportunity is not lost; no brain",
        "so no brain",
        "brain_rule",
    ),
    Mutant(
        "N10-seat-must",
        "ARCHITECTURE.md",
        "and the seat may fall back to the next brain",
        "and the seat falls back to the next brain",
        "brain_rule",
    ),
    Mutant(
        "N11-sc-t18",
        "SECURITY.md",
        " ALIGNED 2026-10-29: the terms-change DISABLE PROVIDER and the vendor-no rule are void"
        " with AP-40 and the PRB-nn plan (RULES-PRECEDENCE, 2026-10-10); a terms change updates"
        " the provider's chip (13), and the account risk stays |",
        " |",
        "stale_state",
    ),
    Mutant(
        "N12-d-34",
        "GLOSSARY.md",
        "moves to DISABLED. ALIGNED 2026-10-29: the re-check is information and the move to"
        " DISABLED on changed terms is void with AP-40 and the PRB-nn plan (RULES-PRECEDENCE,"
        " 2026-10-10); a terms change updates the provider's chip (O-02) |",
        "moves to DISABLED |",
        "stale_state",
    ),
    Mutant(
        "N13-risk-portfolio",
        "RISK_PORTFOLIO.md",
        "; status 2026-10-29: superseded, Gemini is connected since 2026-10-15 and 2026-10-23,"
        " `spec/gemini-priority-2026-10-23.md`)",
        ")",
        "stale_state",
    ),
    Mutant(
        "N14-security-go-live",
        "SECURITY.md",
        "protection does not depend on a provider (status 2026-10-29: the terms gate and the"
        ' vendor-"no" disable are void with AP-40, RULES-PRECEDENCE, 2026-10-10; the accepted'
        " account risk stays) |",
        "protection does not depend on a provider |",
        "stale_state",
    ),
    Mutant(
        "N16-readme-rd-q-22",
        "README.md",
        " (status 2026-10-29: the closed-until-replies-or-acceptance rule and the vendor-no disable"
        " are void with AP-40 since 2026-10-10, RULES-PRECEDENCE; the Codex Form T part rests on"
        " PRB-08 and is left to the Phase 6 lane) |",
        " |",
        "stale_state",
    ),
    Mutant(
        "N17-security-line-6",
        "SECURITY.md",
        " (status 2026-10-29: void with AP-40 and with the long GO LIVE package, RULES-PRECEDENCE,"
        " 2026-10-10) |",
        " |",
        "stale_state",
    ),
    Mutant(
        "N18-readme-rd-l-06",
        "README.md",
        "; status 2026-10-29: void with AP-40 since 2026-10-10, RULES-PRECEDENCE; the account risk"
        " stays);",
        ");",
        "stale_state",
    ),
    Mutant(
        "N19-oq-ap-09",
        "AI_PROVIDERS.md",
        ' no API key in v1 (status 2026-10-29: the "closed until a reply or acceptance" part is'
        " void with AP-40, RULES-PRECEDENCE, 2026-10-10) |",
        " no API key in v1 |",
        "stale_state",
    ),
    Mutant(
        "N20-readme-rd-q-04",
        "README.md",
        " (status 2026-10-29: the soaks are void as product rules since 2026-10-10,"
        " RULES-PRECEDENCE; M§84 and M§85 remain the development method) |",
        " |",
        "stale_state",
    ),
    Mutant(
        "N15-precedence-citation",
        "AI_PROVIDERS.md",
        '"connect them all ... I am responsible" (RULES-PRECEDENCE, 2026-10-15)',
        '"connect them all ... I am responsible" (RULES-PRECEDENCE, 2026-10-16)',
        "precedence_date",
    ),
)


def test_every_check_has_a_self_check() -> None:
    assert {mutant.check for mutant in MUTANTS} == set(CHECKS)


@pytest.mark.parametrize("mutant", MUTANTS, ids=[mutant.name for mutant in MUTANTS])
def test_the_check_finds_a_changed_document(mutant: Mutant) -> None:
    texts = dict(documents())
    assert texts[mutant.document].count(mutant.old) == 1
    texts[mutant.document] = texts[mutant.document].replace(mutant.old, mutant.new)
    assert CHECKS[mutant.check](texts) != []
