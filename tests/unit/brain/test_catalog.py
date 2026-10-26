"""The brain's provider vocabulary and terms register (brain plan task B0).

Every expectation is typed in here from the brain plan (section 4 and task B0, C23, and its
amendment of 2026-10-23) and from spec/master-prompt.md and spec/readme-answers.md, never read
back from ``trader_domain.brain_catalog``: a renamed value, a dropped register row or a changed
chip fails here.
"""

import hashlib
import json
import re
from collections import Counter
from collections.abc import Mapping
from datetime import date
from itertools import takewhile
from pathlib import Path
from typing import Final

import pytest

import trader.config.vocab
from tests.conftest import PROJECT_ROOT
from tests.unit.scaffold.test_layout import GENERATED_DIRECTORIES
from trader_domain import brain_catalog, brain_specs
from trader_domain.brain_catalog import (
    API_KEY_PROVIDERS,
    FAMILY_OF,
    LOCAL_ROLES,
    NO_ROUTE_PROVIDERS,
    PLANS_OF,
    TERMS_MAX_AGE_DAYS,
    TERMS_REGISTER,
    TERMS_REGISTER_VERSION,
    UID_OF,
    UNAVAILABLE_SENTENCE,
    ProviderFamily,
    ProviderId,
    Role,
    TermsRecord,
    TermsStatus,
    VendorPlan,
    recheck_due,
    terms_of,
)

ALLOWED, UNCLEAR = TermsStatus.ALLOWED, TermsStatus.UNCLEAR
NOT_ALLOWED, UNAVAILABLE = TermsStatus.NOT_ALLOWED, TermsStatus.UNAVAILABLE
CHECKED: Final = date(2026, 10, 15)
# Current official facts were observed on this day; no restriction start date is inferred.
GEMINI_CHECKED: Final = date(2026, 10, 26)
GEMINI_SOURCE: Final = (
    "DOC antigravity.google/docs/faq/; "
    "antigravity.google/docs/cli/headless/; "
    "antigravity.google/schemas/v1/settings.json"
)
GEMINI_CONSUMER_PLANS: Final = (
    VendorPlan.GEMINI_FREE,
    VendorPlan.GEMINI_AI_PLUS,
    VendorPlan.GEMINI_AI_PRO,
    VendorPlan.GEMINI_AI_ULTRA,
)

# GL 2.5 (the Phase 1 values, never renamed) and the four ids of 2026-10-15 that the user's
# decision of 2026-10-23 kept (DeepSeek removed completely), in definition order.
PROVIDER_VALUES: Final = (
    "claude_cli",
    "codex_cli",
    "agy_cli",
    "ollama",
    "anthropic_api",
    "openai_api",
    "gemini_api",
    "grok_cli",
    "copilot_cli",
    "kimi_cli",
    "vibe_cli",
)

# GL 2.5 "Family (M§3 class)" and the GLOSSARY line of 2026-10-15.
FAMILIES: Final[Mapping[str, str]] = {
    "claude_cli": "claude",
    "anthropic_api": "claude",
    "codex_cli": "chatgpt",
    "openai_api": "chatgpt",
    "agy_cli": "gemini",
    "gemini_api": "gemini",
    "grok_cli": "grok",
    "copilot_cli": "copilot",
    "kimi_cli": "kimi",
    "vibe_cli": "mistral",
    "ollama": "local",
}

# Brain plan C23: ai-claude 1101, ai-agy 1102, ai-codex 1103, ai-grok 1104, ai-copilot 1105,
# ai-kimi 1106, ai-vibe 1107, ai-local 1109. The API-key adapters run nowhere. The DeepSeek
# account ai-dsh (1108) was removed on 2026-10-23; no other uid is renumbered.
UIDS: Final[Mapping[str, int]] = {
    "claude_cli": 1101,
    "agy_cli": 1102,
    "codex_cli": 1103,
    "grok_cli": 1104,
    "copilot_cli": 1105,
    "kimi_cli": 1106,
    "vibe_cli": 1107,
    "ollama": 1109,
}
REMOVED_UID: Final = 1108

# Brain plan section 4, "Terms chip per plan", one entry per provider and plan.
SECTION_4: Final[Mapping[tuple[str, str], TermsStatus]] = {
    ("claude_cli", "CLAUDE_TEAM"): ALLOWED,
    ("claude_cli", "CLAUDE_ENTERPRISE"): ALLOWED,
    ("claude_cli", "CLAUDE_PRO"): NOT_ALLOWED,
    ("claude_cli", "CLAUDE_MAX"): NOT_ALLOWED,
    ("claude_cli", "CLAUDE_FREE"): UNAVAILABLE,
    ("agy_cli", "GEMINI_FREE"): NOT_ALLOWED,
    ("agy_cli", "GEMINI_AI_PLUS"): NOT_ALLOWED,
    ("agy_cli", "GEMINI_AI_PRO"): NOT_ALLOWED,
    ("agy_cli", "GEMINI_AI_ULTRA"): NOT_ALLOWED,
    ("codex_cli", "CHATGPT_PLUS"): UNCLEAR,
    ("codex_cli", "CHATGPT_PRO"): UNCLEAR,
    ("codex_cli", "CHATGPT_FREE"): UNAVAILABLE,
    ("codex_cli", "CHATGPT_GO"): UNAVAILABLE,
    ("grok_cli", "GROK_FREE"): UNCLEAR,
    ("grok_cli", "GROK_PLUS"): UNCLEAR,
    ("grok_cli", "GROK_PREMIUM"): UNCLEAR,
    ("copilot_cli", "COPILOT_FREE"): ALLOWED,
    ("copilot_cli", "COPILOT_PRO"): ALLOWED,
    ("copilot_cli", "COPILOT_PRO_PLUS"): ALLOWED,
    ("copilot_cli", "COPILOT_MAX"): ALLOWED,
    # The vendor's terms, still shown (the chip is never a gate); the user approved Kimi on
    # 2026-10-23 with its account risk accepted, which its reason carries.
    ("kimi_cli", "KIMI_PLUS"): NOT_ALLOWED,
    ("ollama", "LOCAL"): ALLOWED,
    # Mistral: shown UNAVAILABLE until the user opts in (C19, B15). Row C2 (DeepSeek) is removed.
    ("vibe_cli", "MISTRAL_FREE"): UNAVAILABLE,
    ("vibe_cli", "MISTRAL_PRO"): UNAVAILABLE,
    # The reserved API-key adapters: the user refuses API keys for AI.
    ("anthropic_api", "API_KEY"): UNAVAILABLE,
    ("openai_api", "API_KEY"): UNAVAILABLE,
    ("gemini_api", "API_KEY"): UNAVAILABLE,
}

# Brain plan section 4, "Re-check" column: a date, an event, or none.
RECHECK_DAYS: Final[Mapping[str, tuple[date, ...]]] = {
    "claude_cli": (date(2026, 11, 12),),
    "codex_cli": (date(2026, 10, 29),),
}
RECHECK_NOTE_WORDS: Final[Mapping[str, str]] = {
    "agy_cli": "FAQ",
    "vibe_cli": "opt-in",
}

# Readme-answers "2026-10-23 - DeepSeek removed completely; Kimi approved and completed".
KIMI_APPROVAL: Final = "approved by the user 2026-10-23, account risk accepted"
# The same decision: no id, family, plan, account, switch or env name of DeepSeek remains in src,
# config or deploy (the router images, where brain plan C23 puts the ai-<provider> accounts). The
# one exemption is the defensive deny-list of API-key environment names
# (brain_specs.ENV_FORBIDDEN_NAMES): its DEEPSEEK_API_KEY entry blocks a key and adds nothing, so
# exactly one occurrence in that one file is allowed. "dsh" counts when no letter or digit comes
# before it and either no letter comes after it ("_dsh_", "~/.dsh/", "dsh0.2") or one of the
# identifier words cli, harness, adapter, provider does ("DSHCLI", "DshHarness"), and as "Dsh"
# before a capital ("makeDshRunner"); "handshake", "HANDSHAKE_ROUNDS" and "dshift" do not count.
REMOVED_PROVIDER: Final = re.compile(
    r"deep[\s_-]?seek"
    r"|(?<![a-z0-9])dsh(?:(?![a-z])|(?=cli|harness|adapter|provider))"
    r"|(?-i:Dsh(?=[A-Z]))",
    re.IGNORECASE,
)
SCANNED_DIRECTORIES: Final = ("src", "config", "deploy")
# The directories that hold no source and are never scanned: the generated ones of test_layout.py
# and the caches of the tools (the Linux gate prunes the same set from its snapshot), and the
# metadata that the editable install writes under src (setuptools' <name>.egg-info).
SKIPPED_DIRECTORIES: Final = GENERATED_DIRECTORIES | {".mypy_cache", ".ruff_cache"}
SKIPPED_SUFFIX: Final = ".egg-info"
DENY_LIST_FILE: Final = "src/trader_domain/brain_specs.py"
DENY_LIST_NAME: Final = "DEEPSEEK_API_KEY"
# GL 2.5: the provider table and the one line that records the removal.
GLOSSARY: Final = PROJECT_ROOT / "docs" / "GLOSSARY.md"
PROVIDERS_DOCUMENT: Final = PROJECT_ROOT / "docs" / "AI_PROVIDERS.md"
GLOSSARY_PROVIDER_HEADER: Final = "| `provider_id` | Family (M§3 class) |"
REMOVAL_NOTE: Final = "was removed completely by the user's decision of 2026-10-23"
REMOVAL_SCOPE: Final = "no id, family, plan, account or `provider.*` switch remains"
NOTES_CELL: Final = 4

# M§4 of spec/master-prompt.md, byte for byte.
SENTENCE_BYTES: Final = (
    b"Subscription integration unavailable through an officially supported mechanism."
)


def _record(provider: str, plan: str) -> TermsRecord:
    record = terms_of(ProviderId(provider), VendorPlan(plan))
    assert record is not None, (provider, plan)
    return record


def removed_provider_traces(root: Path) -> list[str]:
    """Every ``path: match`` of the removed provider in the files under ``root``/src, /config and
    /deploy, the directories that hold no source skipped.

    Every other file is read whatever its type: bytes that are not UTF-8 (an image, an archive)
    are replaced instead of failing the read, and a name written in ASCII among them still counts.
    """
    traces: list[str] = []
    for top in SCANNED_DIRECTORIES:
        for directory, subdirectories, files in (root / top).walk():
            subdirectories[:] = sorted(
                name
                for name in subdirectories
                if name not in SKIPPED_DIRECTORIES and not name.endswith(SKIPPED_SUFFIX)
            )
            for name in sorted(files):
                relative = (directory / name).relative_to(root).as_posix()
                text = (directory / name).read_bytes().decode("utf-8", errors="replace")
                if relative == DENY_LIST_FILE:
                    text = text.replace(DENY_LIST_NAME, "", 1)
                traces.extend(
                    f"{relative}: {hit.group()}" for hit in REMOVED_PROVIDER.finditer(text)
                )
    return traces


def glossary_provider_rows(text: str) -> list[list[str]]:
    """The cells of each row of the GL 2.5 provider table, header and rule line skipped."""
    lines = text.splitlines()
    start = next(n for n, line in enumerate(lines) if line.startswith(GLOSSARY_PROVIDER_HEADER))
    rows = takewhile(lambda line: line.startswith("|"), lines[start + 2 :])
    return [[cell.strip() for cell in row.strip().strip("|").split("|")] for row in rows]


def glossary_provider_findings(text: str) -> list[str]:
    """What the GL 2.5 provider table gets wrong: its id column must name every ProviderId once,
    in definition order, and nothing else, and its family column the family of each id in the
    row (the M§3 class names in backticks aside)."""
    findings: list[str] = []
    listed: list[str] = []
    for cells in glossary_provider_rows(text):
        ids = re.findall(r"`([a-z_]+)`", cells[0])
        families = re.findall(r"[a-z]+", re.sub(r"`[^`]*`", "", cells[1]))
        if families != [FAMILIES.get(provider, "?") for provider in ids]:
            findings.append(f"families {families} for ids {ids}")
        listed += ids
    if listed != list(PROVIDER_VALUES):
        findings.append(f"ids {listed}")
    return findings


def removed_provider_document_findings(providers_document: str, glossary: str) -> list[str]:
    """Where the provider documents name the removed provider outside its removal note: never in
    AI_PROVIDERS.md, and in the glossary on one line only, in the Notes cell of the GL 2.5 row that
    records the removal and its scope (names are append-only, so the note stays)."""
    findings = [
        f"AI_PROVIDERS.md: {hit.group()}" for hit in REMOVED_PROVIDER.finditer(providers_document)
    ]
    lines = [line for line in glossary.splitlines() if REMOVED_PROVIDER.search(line)]
    if len(lines) != 1:
        return [*findings, f"GLOSSARY.md: {len(lines)} lines name it"]
    cells = [cell.strip() for cell in lines[0].strip().strip("|").split("|")]
    if cells not in glossary_provider_rows(glossary):
        findings.append("GLOSSARY.md: the line is not a row of the GL 2.5 provider table")
    named = [n for n, cell in enumerate(cells) if REMOVED_PROVIDER.search(cell)]
    if named != [NOTES_CELL]:
        findings.append(f"GLOSSARY.md: named in cells {named}")
    notes = cells[NOTES_CELL] if len(cells) > NOTES_CELL else ""
    findings += [
        f"GLOSSARY.md: no {part!r}" for part in (REMOVAL_NOTE, REMOVAL_SCOPE) if part not in notes
    ]
    return findings


# --- ProviderId -------------------------------------------------------------------------------
def test_the_provider_ids_are_the_phase_1_values_and_the_four_kept_of_2026_10_15() -> None:
    assert tuple(member.value for member in ProviderId) == PROVIDER_VALUES


def test_the_configuration_vocabulary_names_the_same_class() -> None:
    assert trader.config.vocab.ProviderId is brain_catalog.ProviderId
    assert trader.config.vocab.ProviderId("agy_cli") is ProviderId.AGY_CLI


def test_every_provider_has_its_family() -> None:
    assert {provider.value: family.value for provider, family in FAMILY_OF.items()} == FAMILIES
    assert set(FAMILY_OF) == set(ProviderId)
    assert set(FAMILY_OF.values()) == set(ProviderFamily)


def test_every_provider_except_the_api_key_adapters_has_its_own_uid() -> None:
    assert {provider.value: uid for provider, uid in UID_OF.items()} == UIDS
    assert set(UID_OF) == set(ProviderId) - API_KEY_PROVIDERS
    assert {provider.value for provider in API_KEY_PROVIDERS} == {
        "anthropic_api",
        "openai_api",
        "gemini_api",
    }
    assert len(set(UID_OF.values())) == len(UID_OF)
    assert REMOVED_UID not in UID_OF.values()


# --- roles ------------------------------------------------------------------------------------
def test_the_roles_are_the_seven_of_the_brain_plan() -> None:
    assert [role.value for role in Role] == [
        "FORECASTER",
        "BULL",
        "BEAR",
        "RISK",
        "PORTFOLIO",
        "FINAL",
        "SCREENER",
    ]


def test_the_local_model_fills_screening_roles_only() -> None:
    assert frozenset({Role.FORECASTER, Role.SCREENER}) == LOCAL_ROLES
    assert not LOCAL_ROLES & {Role.BULL, Role.BEAR, Role.RISK, Role.PORTFOLIO, Role.FINAL}


# --- plans and the terms register ----------------------------------------------------------------
def test_the_terms_statuses_are_the_four_chips() -> None:
    assert [status.value for status in TermsStatus] == [
        "ALLOWED",
        "UNCLEAR",
        "NOT_ALLOWED",
        "UNAVAILABLE",
    ]


def test_every_provider_has_a_closed_list_of_plans_and_every_plan_belongs_somewhere() -> None:
    assert set(PLANS_OF) == set(ProviderId)
    owners = Counter(plan for plans in PLANS_OF.values() for plan in plans)
    assert set(owners) == set(VendorPlan)
    # Only the plan of the three API-key adapters is shared; every other plan has one provider.
    assert {plan for plan, count in owners.items() if count != 1} == {VendorPlan.API_KEY}
    assert owners[VendorPlan.API_KEY] == len(API_KEY_PROVIDERS)
    for plans in PLANS_OF.values():
        assert plans
        assert len(set(plans)) == len(plans)


def test_every_plan_of_every_provider_has_exactly_one_terms_record() -> None:
    pairs = [(record.provider, record.plan) for record in TERMS_REGISTER]
    assert len(set(pairs)) == len(pairs)
    expected = {(provider, plan) for provider, plans in PLANS_OF.items() for plan in plans}
    assert set(pairs) == expected
    for provider, plan in expected:
        found = terms_of(provider, plan)
        assert found is not None, (provider, plan)
        assert (found.provider, found.plan) == (provider, plan)


def test_the_register_rows_equal_section_4_of_the_brain_plan() -> None:
    register = {
        (record.provider.value, record.plan.value): record.status for record in TERMS_REGISTER
    }
    assert register == SECTION_4


@pytest.mark.parametrize("provider", list(ProviderId), ids=str)
def test_the_recheck_column_equals_section_4(provider: ProviderId) -> None:
    for plan in PLANS_OF[provider]:
        record = terms_of(provider, plan)
        assert record is not None
        assert record.recheck_on == RECHECK_DAYS.get(provider.value, ()), plan
        word = RECHECK_NOTE_WORDS.get(provider.value)
        if word is None:
            assert record.recheck_note == "", plan
        else:
            assert word in record.recheck_note, plan


@pytest.mark.parametrize("record", TERMS_REGISTER, ids=lambda r: f"{r.provider}-{r.plan}")
def test_every_row_is_one_ascii_line_with_a_source_and_the_check_day(record: TermsRecord) -> None:
    for text in (record.reason, record.source, record.recheck_note):
        assert text.isascii()
        assert "\n" not in text
    assert record.reason.strip()
    assert record.checked_utc == (
        GEMINI_CHECKED if record.provider is ProviderId.AGY_CLI else CHECKED
    )
    if record.provider is ProviderId.AGY_CLI:
        assert record.source == GEMINI_SOURCE
    elif record.provider in API_KEY_PROVIDERS:
        assert "No API keys for AI" in record.source
    else:
        assert record.source.startswith("research/ai-providers.md")


def test_the_reasons_that_the_plan_names_are_carried() -> None:
    assert "B15" in _record("vibe_cli", "MISTRAL_PRO").reason
    assert "API key" in _record("vibe_cli", "MISTRAL_FREE").reason
    assert "never FINAL" in _record("copilot_cli", "COPILOT_FREE").reason
    assert "never FINAL" not in _record("copilot_cli", "COPILOT_PRO").reason
    assert "unsupported on consumer plans" in _record("agy_cli", "GEMINI_AI_PRO").reason
    assert "SCREENER" in _record("ollama", "LOCAL").reason
    assert "2026-11-12" in _record("claude_cli", "CLAUDE_TEAM").reason


def test_kimi_carries_the_users_approval_and_is_not_unavailable() -> None:
    """Readme-answers 2026-10-23: the user approved Kimi knowing its guidelines exclude unattended
    automation on a personal subscription. The chip still shows the vendor's terms; the reason
    leads with his approval and the source names his decision."""
    kimi = _record("kimi_cli", "KIMI_PLUS")
    assert kimi.reason.startswith(KIMI_APPROVAL + "; ")
    assert "no non-interactive automation" in kimi.reason
    assert kimi.status is NOT_ALLOWED
    assert kimi.status is not UNAVAILABLE
    assert "spec/readme-answers.md, 2026-10-23" in kimi.source
    assert [record.provider for record in TERMS_REGISTER if KIMI_APPROVAL in record.reason] == [
        ProviderId.KIMI_CLI
    ]


def test_a_plan_of_another_provider_has_no_record() -> None:
    assert terms_of(ProviderId.CLAUDE_CLI, VendorPlan.GEMINI_FREE) is None
    assert terms_of(ProviderId.OLLAMA, VendorPlan.API_KEY) is None


def test_the_rows_without_a_provider_id_are_unavailable() -> None:
    assert [row.name for row in NO_ROUTE_PROVIDERS] == ["Qwen", "Tencent CodeBuddy", "Ollama Cloud"]
    for row in NO_ROUTE_PROVIDERS:
        assert row.status is UNAVAILABLE
        assert row.reason.isascii()
        assert row.checked_utc == CHECKED
    assert not {row.name.lower() for row in NO_ROUTE_PROVIDERS} & set(PROVIDER_VALUES)


def test_the_register_carries_a_version() -> None:
    # Version 3 refreshes only Gemini's current vendor-support facts, observed 2026-10-26.
    assert type(TERMS_REGISTER_VERSION) is int
    assert TERMS_REGISTER_VERSION == 3


# --- the removed provider (readme-answers 2026-10-23) --------------------------------------------
def test_no_trace_of_the_removed_provider_remains_in_src_config_or_deploy() -> None:
    assert removed_provider_traces(PROJECT_ROOT) == []


def test_the_one_exemption_is_the_deny_list_entry_that_blocks_its_key() -> None:
    text = (PROJECT_ROOT / DENY_LIST_FILE).read_text(encoding="utf-8")
    assert text.count(DENY_LIST_NAME) == 1
    assert DENY_LIST_NAME in brain_specs.ENV_FORBIDDEN_NAMES


@pytest.mark.parametrize(
    ("relative", "planted"),
    [
        ("src/trader_domain/x.py", "ProviderId.DSH_CLI"),
        ("src/trader_domain/x.py", "ProviderFamily.DEEPSEEK"),
        ("src/trader_domain/x.py", "VendorPlan.DEEPSEEK_PREPAID"),
        ("src/trader_domain/x.py", "# ai-dsh 1108"),
        ("src/trader_domain/x.py", "AI_DSH_UID = 1108"),
        ("src/trader_domain/x.py", "env = {'DSH_PERMISSION_MODE': 'read-only'}"),
        ("src/trader_domain/x.py", "'~/.dsh/'"),
        ("src/trader/config/x.py", "# DeepSeek Harness"),
        ("src/trader/config/x.py", "# the Deep-Seek CLI"),
        ("config/settings/x.toml", '"provider.dsh_cli.enabled" = false'),
        ("config/README.md", "Mistral and DeepSeek are opt-in."),
        (DENY_LIST_FILE, "DEEPSEEK_API_KEY DEEPSEEK_API_KEY"),
        # Joined identifiers: no separator after the name.
        ("src/trader/providers/x.py", "class DshCliAdapter:"),
        ("src/trader/providers/x.py", "DSHCLI = 1"),
        ("src/trader/providers/x.py", "binary = 'dshcli'"),
        ("src/trader/providers/x.py", "DshHarnessProfile = None"),
        ("src/trader/providers/x.py", "version = 'dsh0.2'"),
        ("src/trader/providers/x.py", "def makeDshRunner() -> None: ..."),
        # The router images, where brain plan C23 puts the ai-<provider> accounts.
        ("deploy/router/x.sh", "useradd --uid 1108 ai-dsh"),
        ("deploy/router/Dockerfile", "RUN npm install -g @deepseek/cli"),
    ],
)
def test_the_scan_finds_every_kind_of_trace(tmp_path: Path, relative: str, planted: str) -> None:
    path = tmp_path / relative
    path.parent.mkdir(parents=True)
    path.write_text(planted + "\n", encoding="utf-8")
    traces = removed_provider_traces(tmp_path)
    assert len(traces) == 1
    assert traces[0].startswith(relative + ": ")


def test_the_scan_allows_one_deny_list_entry_and_skips_unrelated_words(tmp_path: Path) -> None:
    deny_list = tmp_path / DENY_LIST_FILE
    deny_list.parent.mkdir(parents=True)
    deny_list.write_text('NAMES = {"MISTRAL_API_KEY", "DEEPSEEK_API_KEY"}\n', encoding="utf-8")
    other = tmp_path / "config" / "notes.toml"
    other.parent.mkdir(parents=True)
    other.write_text(
        "# handshake HANDSHAKE_ROUNDS thresholds dashboard dshift Dshift addShape\n",
        encoding="utf-8",
    )
    assert removed_provider_traces(tmp_path) == []


@pytest.mark.parametrize(
    "relative",
    [
        "src/__pycache__/x.py",
        "src/trader/__pycache__/x.cpython-314.pyc",
        "src/.mypy_cache/3.14/x.json",
        "src/.ruff_cache/x",
        "src/.pytest_cache/v/x",
        "src/trader.egg-info/SOURCES.txt",
        "deploy/.hypothesis/x",
    ],
)
def test_the_scan_skips_the_directories_that_hold_no_source(tmp_path: Path, relative: str) -> None:
    """Generated files (the Linux gate's editable install writes src/<name>.egg-info) are no
    product source; the same name in a source file next to them is still found."""
    generated = tmp_path / relative
    generated.parent.mkdir(parents=True)
    generated.write_text("ProviderId.DSH_CLI\n", encoding="utf-8")
    assert removed_provider_traces(tmp_path) == []
    (tmp_path / "src").mkdir(exist_ok=True)
    (tmp_path / "src" / "x.py").write_text("ProviderId.DSH_CLI\n", encoding="utf-8")
    assert removed_provider_traces(tmp_path) == ["src/x.py: DSH"]


def test_the_scan_reads_a_file_that_is_not_utf_8_and_still_finds_the_name(tmp_path: Path) -> None:
    image = tmp_path / "deploy" / "router" / "logo.png"
    image.parent.mkdir(parents=True)
    image.write_bytes(b"\x89PNG\r\n\x1a\n\xff\xfe\x00\xc3")
    assert removed_provider_traces(tmp_path) == []
    image.write_bytes(b"\x89PNG\r\n\x1a\n\xff\xfeDeepSeek\x00\xc3")
    assert removed_provider_traces(tmp_path) == ["deploy/router/logo.png: DeepSeek"]


def test_the_glossary_provider_table_lists_exactly_the_provider_ids_and_their_families() -> None:
    """The removed id and family cannot come back into the glossary's list of live providers."""
    assert glossary_provider_findings(GLOSSARY.read_text(encoding="utf-8")) == []


def test_the_provider_documents_name_the_removed_provider_only_in_its_removal_note() -> None:
    """The decision removes the documentation of its switch too."""
    providers_document = PROVIDERS_DOCUMENT.read_text(encoding="utf-8")
    glossary = GLOSSARY.read_text(encoding="utf-8")
    assert removed_provider_document_findings(providers_document, glossary) == []


_NOTE_SENTENCE: Final = (
    "; DeepSeek (`dsh_cli`, family deepseek, DeepSeek Harness), the fifth id of 2026-10-15, "
    f"{REMOVAL_NOTE} (spec/readme-answers.md): {REMOVAL_SCOPE} |"
)


@pytest.mark.parametrize(
    ("document", "changes"),
    [
        (
            PROVIDERS_DOCUMENT,
            (
                (
                    "|---|\n| `provider.<id>.enabled`, `.models`",
                    (
                        "|---|\n| `provider.dsh_cli.enabled` | DeepSeek Harness, B15; false |\n"
                        "| `provider.<id>.enabled`, `.models`"
                    ),
                ),
            ),
        ),
        (GLOSSARY, (("| NEVER | enable flag,", "| NEVER | enable flag (none for DeepSeek),"),)),
        (GLOSSARY, (("`vibe_cli` | grok,", "`vibe_cli` (not dsh_cli) | grok,"),)),
        (GLOSSARY, (("DeepSeek (`dsh_cli`, family deepseek, DeepSeek Harness), the", "the"),)),
        (GLOSSARY, ((REMOVAL_NOTE, "was parked by the user's decision of 2026-10-23"),)),
        (GLOSSARY, ((REMOVAL_SCOPE, "its switch stays false"),)),
        # The whole note moved into the Notes column of another five-column table (GL 2.14).
        (
            GLOSSARY,
            (
                (_NOTE_SENTENCE, " |"),
                ("| NEVER | enable flag,", "| NEVER | " + _NOTE_SENTENCE[2:-2] + "; enable flag,"),
            ),
        ),
    ],
    ids=[
        "switch-documented",
        "second-glossary-line",
        "named-in-the-id-column",
        "note-dropped",
        "note-softened",
        "scope-dropped",
        "note-moved-to-another-table",
    ],
)
def test_the_removal_note_check_fails_on_a_changed_document(
    document: Path, changes: tuple[tuple[str, str], ...]
) -> None:
    texts = {path: path.read_text(encoding="utf-8") for path in (PROVIDERS_DOCUMENT, GLOSSARY)}
    for old, new in changes:
        assert texts[document].count(old) == 1
        texts[document] = texts[document].replace(old, new)
    assert removed_provider_document_findings(texts[PROVIDERS_DOCUMENT], texts[GLOSSARY]) != []


@pytest.mark.parametrize(
    ("old", "new"),
    [
        ("| `grok_cli`, `copilot_cli`", "| `grok_cli`, `dsh_cli`, `copilot_cli`"),
        ("| grok, copilot, kimi, mistral |", "| grok, copilot, kimi, mistral, deepseek |"),
        ("| `claude_cli` | claude (", "| `claude_cli`, `claude_cli` | claude, claude ("),
        ("| `ollama` | local (", "| `ollama` | deepseek ("),
    ],
    ids=["removed-id-back", "removed-family-back", "id-listed-twice", "family-changed"],
)
def test_the_glossary_check_fails_on_a_changed_table(old: str, new: str) -> None:
    text = GLOSSARY.read_text(encoding="utf-8")
    assert text.count(old) == 1
    assert glossary_provider_findings(text.replace(old, new)) != []


# --- the M§4 sentence -------------------------------------------------------------------------
def test_the_unavailable_sentence_is_byte_exact() -> None:
    assert UNAVAILABLE_SENTENCE.encode("ascii") == SENTENCE_BYTES


def test_the_unavailable_sentence_is_quoted_in_the_master_prompt() -> None:
    text = (PROJECT_ROOT / "docs" / "spec" / "master-prompt.md").read_bytes()
    assert b'"' + SENTENCE_BYTES + b'"' in text


# --- the WARN chip (brain plan Q13) -----------------------------------------------------------
def test_the_chip_warns_after_thirty_days() -> None:
    assert TERMS_MAX_AGE_DAYS == 30
    grok = _record("grok_cli", "GROK_PLUS")
    assert recheck_due(grok, CHECKED) is False
    assert recheck_due(grok, date(2026, 11, 14)) is False  # 30 days
    assert recheck_due(grok, date(2026, 11, 15)) is True  # 31 days


def test_the_chip_warns_from_a_recheck_day() -> None:
    team = _record("claude_cli", "CLAUDE_TEAM")
    assert recheck_due(team, date(2026, 11, 11)) is False
    assert recheck_due(team, date(2026, 11, 12)) is True
    plus = _record("codex_cli", "CHATGPT_PLUS")
    assert recheck_due(plus, date(2026, 10, 28)) is False
    assert recheck_due(plus, date(2026, 10, 29)) is True


@pytest.mark.parametrize("plan", GEMINI_CONSUMER_PLANS, ids=str)
def test_gemini_facts_distinguish_official_cli_from_consumer_application_wrapping(
    plan: VendorPlan,
) -> None:
    record = terms_of(ProviderId.AGY_CLI, plan)
    assert record is not None
    assert record.status is NOT_ALLOWED
    assert record.status is not UNAVAILABLE
    assert record.source == GEMINI_SOURCE
    assert record.checked_utc == date(2026, 10, 26)
    assert (
        "Official Google agy supports account sign-in and direct headless scripts" in record.reason
    )
    assert "third-party applications is unsupported on consumer plans" in record.reason
    assert "Vendor-support fact; user accepts terms risk (2026-10-15)" in record.reason
    assert "not the restriction's start" in record.recheck_note


@pytest.mark.parametrize("plan", GEMINI_CONSUMER_PLANS, ids=str)
def test_gemini_current_telemetry_note_does_not_qualify_the_pinned_cli(plan: VendorPlan) -> None:
    record = terms_of(ProviderId.AGY_CLI, plan)
    assert record is not None
    assert "Current schema ignores enableTelemetry in settings.json" in record.recheck_note
    assert "1.3.5 behavior is unverified" in record.recheck_note
    assert "antigravity.google/schemas/v1/settings.json" in record.source


def test_gemini_refresh_keeps_all_other_terms_records_and_their_order() -> None:
    # Independent pre-change snapshot: 23 non-Gemini and 3 no-route records, every field.
    records = [
        (
            record.provider.value,
            record.plan.value,
            record.status.value,
            record.reason,
            record.source,
            record.checked_utc.isoformat(),
            tuple(day.isoformat() for day in record.recheck_on),
            record.recheck_note,
        )
        for record in TERMS_REGISTER
        if record.provider is not ProviderId.AGY_CLI
    ]
    no_route = [
        (row.name, row.status.value, row.reason, row.source, row.checked_utc.isoformat())
        for row in NO_ROUTE_PROVIDERS
    ]
    encoded = json.dumps((records, no_route), ensure_ascii=True, separators=(",", ":")).encode(
        "ascii"
    )
    assert hashlib.sha256(encoded).hexdigest() == (
        "b5933d2f9188bb9ff2c60fada3a8b8e5e7ff3c4e7096ee7516f0ae00391c83de"
    )


def test_gemini_freshness_warning_uses_only_its_new_observation_day() -> None:
    record = _record("agy_cli", "GEMINI_AI_PLUS")
    assert recheck_due(record, date(2026, 11, 25)) is False  # 30 days after observation
    assert recheck_due(record, date(2026, 11, 26)) is True  # 31 days after observation


def test_gemini_source_citations_keep_the_three_exact_official_urls() -> None:
    assert tuple(re.findall(r"https?://[^\s]+", brain_catalog.__doc__ or "")) == (
        "https://antigravity.google/docs/faq/",
        "https://antigravity.google/docs/cli/headless/",
        "https://antigravity.google/schemas/v1/settings.json",
    )
