"""The phase 7 and 8 owner documents agree with RULES-PRECEDENCE, the Gemini decision and the code.

Reviewer proposal for PR #42 (slice P78-1-docs). The alignment of 2026-10-29 keeps the 2026-10-09
wording visible and marks it (ALIGNED 2026-10-29, VOID, SUPERSEDED, "was", "former"); these tests
fail when a voided gate is stated again as a current requirement, when a code or spec reference in
an aligned passage stops resolving, or when a vendor fact contradicts the terms register.
"""

import importlib
import re
from typing import Final

import pytest

from tests.conftest import PROJECT_ROOT
from trader.config.keys import PHASE_EXIT_NAMES
from trader_domain.brain_catalog import ProviderId, TermsStatus, VendorPlan, terms_of
from trader_domain.brain_cli import ACCEPTED_AUTH_METHODS
from trader_domain.brain_specs import AGY_ARGV

DOCS: Final = PROJECT_ROOT / "docs"
OWNER_DOCUMENTS: Final = (
    "ARCHITECTURE.md",
    "AI_PROVIDERS.md",
    "DEPLOYMENT_DESKTOP.md",
    "README.md",
    "GLOSSARY.md",
    "SECURITY.md",
)
ALIGNED: Final = "ALIGNED 2026-10-29"
# A voided gate, key or state of RULES-PRECEDENCE (2026-10-10) and the Gemini decision (2026-10-23).
VOIDED: Final = re.compile(
    r"PRB-\d\d|`lockdown_violations`|`auth_soak_days`|`prb15_thresholds_met`"
    r"|`gemini_enabled_without_prb12`|DISABLED in v1|DISABLED slot|terms[- ]gate"
    r"|READY only if its probes pass|no enable control|interface-conforming stub"
    r"|PROV\.TERMS_BLOCKED"
)
# A stale STATE claim (never a mere procedure reference such as "PRB-19").
STALE_STATE: Final = re.compile(
    r"DISABLED in v1|DISABLED slot|interface-conforming stub|no enable control"
    r"|READY only if its probes pass|`auth_soak_days`|`gemini_enabled_without_prb12`"
)
# What marks a clause as history or as the voiding itself.
MARKER: Final = re.compile(
    r"\bVOID\b|\bvoid\b|SUPERSEDED|superseded|\bformer\b|\b[Ww]as\b|\bhistory\b|\boptional\b"
    r"|not required|no longer|not (?:a |product )?gates?\b|\bn/a\b|NOT REQUESTED|NOT APPLICABLE"
)
# The current statement after an alignment marker ends at the cell or where history is quoted.
CURRENT_END: Final = re.compile(r"\||follows as history|text follows")
# Rows whose whole definition the user voided: the cell must open with the voiding.
VOIDED_ROWS: Final = (("AI_PROVIDERS.md", "| AP-40 |"), ("README.md", "| RD-P-07 |"))
# Passages deliberately left as asked or owned by another lane (PR #42 deviations 4 and 5).
LEFT_AS_IS: Final = ("| AR-P-06 |", "| 6 | ChatGPT provider", "| Q-AR-02 |", "| OQ-AP-08 |")
EXIT_KEYS_AND_PROBES: Final = re.compile(
    r"PRB-\d\d|`lockdown_violations`|`auth_soak_days`|`prb15_thresholds_met`"
    r"|`gemini_enabled_without_prb12`"
)
M80: Final = ("Connected", "Authentication Required", "Unavailable", "Rate Limited", "Error")
CANARY: Final = '{"ok": true, "echo": "<nonce>"}'  # brain plan B6 "Canary: a 2-field schema"
CODE_REF: Final = re.compile(
    r"`((?:trader_domain\.)?brain_(?:catalog|specs|records|cli)(?:\.[A-Za-z_][A-Za-z0-9_]*)?"
    r"|keys\.[A-Z_][A-Z0-9_]*)`"
)
SPEC_REF: Final = re.compile(r"`spec/([A-Za-z0-9_.-]+\.md)`")


def _read(name: str) -> str:
    return (DOCS / name).read_text(encoding="utf-8")


def _row(document: str, prefix: str) -> str:
    return next(line for line in _read(document).splitlines() if line.startswith(prefix))


# --- voided gates are never stated again as current requirements -----------------------------
@pytest.mark.parametrize("document", OWNER_DOCUMENTS)
def test_after_the_alignment_marker_every_voided_gate_is_marked_in_its_own_clause(
    document: str,
) -> None:
    unmarked = []
    for number, line in enumerate(_read(document).splitlines(), 1):
        if line.startswith(LEFT_AS_IS):
            continue
        for segment in line.split(ALIGNED)[1:]:
            end = CURRENT_END.search(segment)
            current = segment[: end.start()] if end else segment
            unmarked += [
                f"{document}:{number}: {clause.strip()[:120]}"
                for clause in re.split(r";|\. ", current)
                if VOIDED.search(clause) and not MARKER.search(clause)
            ]
    assert unmarked == []


@pytest.mark.parametrize("document", OWNER_DOCUMENTS)
def test_no_line_claims_a_voided_state_without_any_marker(document: str) -> None:
    bare = [
        f"{document}:{number}: {line[:100]}"
        for number, line in enumerate(_read(document).splitlines(), 1)
        if STALE_STATE.search(line)
        and not MARKER.search(line)
        and ALIGNED not in line
        and "status 2026-10-29" not in line.lower()
        and not line.startswith(LEFT_AS_IS)
    ]
    assert bare == []


@pytest.mark.parametrize(("document", "prefix"), VOIDED_ROWS)
def test_a_voided_definition_row_opens_with_the_voiding(document: str, prefix: str) -> None:
    rows = [line for line in _read(document).splitlines() if line.startswith(prefix)]
    assert rows
    assert all(row[len(prefix) :].lstrip().startswith("VOID") for row in rows)


@pytest.mark.parametrize(
    ("document", "prefix"),
    [
        ("ARCHITECTURE.md", "| AR-P-07 |"),
        ("ARCHITECTURE.md", "| AR-P-08 |"),
        ("README.md", "| 7 | Claude provider |"),
        ("README.md", "| 8 | Gemini provider"),
    ],
)
def test_phase_7_and_8_rows_name_old_probes_and_keys_only_as_void_or_former(
    document: str, prefix: str
) -> None:
    row = _row(document, prefix)
    for hit in EXIT_KEYS_AND_PROBES.finditer(row):
        before = row[: hit.start()]
        assert "VOID" in before or "former" in before[-60:], f"{prefix} {hit.group()}"


def test_ar_d_05_builds_gemini_as_a_connected_provider() -> None:
    line = next(
        text for text in _read("ARCHITECTURE.md").splitlines() if text.startswith("AR-D-05")
    )
    decision = line.split(ALIGNED, 1)[0]
    assert "as a real, connected provider" in decision
    assert "DISABLED" not in decision


def test_ar_p_rows_say_exactly_which_phases_have_registered_exit_names() -> None:
    text = _read("ARCHITECTURE.md")
    claim = re.search(r"`keys\.PHASE_EXIT_NAMES` holds phases ([0-9, and]+) only", text)
    assert claim is not None
    assert {int(n) for n in re.findall(r"\d+", claim.group(1))} == set(PHASE_EXIT_NAMES)
    for phase in (7, 8):
        row = _row("ARCHITECTURE.md", f"| AR-P-0{phase} |")
        if phase in PHASE_EXIT_NAMES:
            assert all(f"`{name}`" in row for name in PHASE_EXIT_NAMES[phase])
        else:
            assert "not registered yet" in row


# --- references resolve -----------------------------------------------------------------------
@pytest.mark.parametrize("document", OWNER_DOCUMENTS)
def test_every_brain_code_reference_resolves(document: str) -> None:
    missing = []
    for match in CODE_REF.finditer(_read(document)):
        dotted = match.group(1)
        if dotted.startswith("keys."):
            module, name = "trader.config.keys", dotted.split(".", 1)[1]
        else:
            parts = dotted.removeprefix("trader_domain.").split(".")
            module, name = f"trader_domain.{parts[0]}", (parts[1] if len(parts) > 1 else None)
        loaded = importlib.import_module(module)
        if name is not None and not hasattr(loaded, name):
            missing.append(dotted)
    assert missing == []


@pytest.mark.parametrize("document", OWNER_DOCUMENTS)
def test_every_cited_spec_file_exists(document: str) -> None:
    cited = set(SPEC_REF.findall(_read(document)))
    assert {name for name in cited if not (DOCS / "spec" / name).is_file()} == set()


# --- vendor facts agree with the terms register and the specs ---------------------------------
def test_the_terms_chip_line_lists_every_terms_status_in_order() -> None:
    line = next(t for t in _read("GLOSSARY.md").splitlines() if t.startswith("- terms chip:"))
    listed = re.search(r"\(([A-Z_, ]+(?: or [A-Z_]+)?)\)", line)
    assert listed is not None
    assert re.findall(r"[A-Z_]{4,}", listed.group(1)) == [status.value for status in TermsStatus]


def test_the_claude_and_gemini_chips_in_ai_providers_match_the_register() -> None:
    text = _read("AI_PROVIDERS.md")
    claude = re.search(r"the Claude Pro and Max chip is ([A-Z_]+)", text)
    gemini = re.search(r"every consumer Gemini plan \([^)]*\) is therefore ([A-Z_]+)", text)
    assert claude is not None
    assert gemini is not None
    for plan in (VendorPlan.CLAUDE_PRO, VendorPlan.CLAUDE_MAX):
        record = terms_of(ProviderId.CLAUDE_CLI, plan)
        assert record is not None
        assert record.status.value == claude.group(1)
    for plan in (
        VendorPlan.GEMINI_FREE,
        VendorPlan.GEMINI_AI_PLUS,
        VendorPlan.GEMINI_AI_PRO,
        VendorPlan.GEMINI_AI_ULTRA,
    ):
        record = terms_of(ProviderId.AGY_CLI, plan)
        assert record is not None
        assert record.status.value == gemini.group(1)


@pytest.mark.parametrize("document", OWNER_DOCUMENTS)
def test_every_m80_status_list_names_all_five_statuses(document: str) -> None:
    short = []
    for hit in re.finditer(r"Connected(, | / )Authentication Required", _read(document)):
        window = _read(document)[hit.start() : hit.start() + 120]
        if not all(status in window for status in M80):
            short.append(window[:90])
    assert short == []


def test_the_agy_row_of_gl_1_2_uses_only_flags_of_the_shipped_argv() -> None:
    row = _row("GLOSSARY.md", "| `agy_cli` |")
    form_a = row.split("|")[3]
    flags = re.findall(r"--[a-z][a-z-]*", form_a)
    assert flags
    assert set(flags) <= set(AGY_ARGV)
    assert "--sandbox" not in row


@pytest.mark.parametrize("document", OWNER_DOCUMENTS)
def test_the_status_probe_accepts_only_the_methods_b5_accepts(document: str) -> None:
    named = re.findall(r"`authMethod`(?: must be| must show)? `([a-z_.]+)`", _read(document))
    assert set(named) <= ACCEPTED_AUTH_METHODS


def test_gl_brain_terms_keep_the_canary_repair_and_seat_rules() -> None:
    text = _read("GLOSSARY.md")
    canary = next(t for t in text.splitlines() if t.startswith("- canary:"))
    assert CANARY in canary
    seat = next(t for t in text.splitlines() if t.startswith("- seat fallback:"))
    assert "ever decides alone" in seat
    assert "may decide alone" not in seat
    for document in ("GLOSSARY.md", "AI_PROVIDERS.md"):
        body = _read(document)
        assert "at most one repair call" in body
        assert not re.search(r"at most (?:two|three|\d+) repair", body)


def test_rules_precedence_is_dated_2026_10_10_in_the_alignment_notes() -> None:
    for document in OWNER_DOCUMENTS:
        for line in _read(document).splitlines():
            for hit in re.finditer(r"[Ss]ince (20\d\d-\d\d-\d\d) the PRB-nn", line):
                assert hit.group(1) == "2026-10-10", document
