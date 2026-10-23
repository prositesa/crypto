"""The brain's provider vocabulary and terms register (brain plan task B0).

Every expectation is typed in here from the brain plan (section 4 and task B0, C23, and its
amendment of 2026-10-23) and from spec/master-prompt.md and spec/readme-answers.md, never read
back from ``trader_domain.brain_catalog``: a renamed value, a dropped register row or a changed
chip fails here.
"""

import re
from collections import Counter
from collections.abc import Mapping
from datetime import date
from pathlib import Path
from typing import Final

import pytest

import trader.config.vocab
from tests.conftest import PROJECT_ROOT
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
    ("agy_cli", "GEMINI_FREE"): UNCLEAR,
    ("agy_cli", "GEMINI_AI_PLUS"): UNCLEAR,
    ("agy_cli", "GEMINI_AI_PRO"): UNCLEAR,
    ("agy_cli", "GEMINI_AI_ULTRA"): UNCLEAR,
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
# The same decision: no id, family, plan, account, switch or env name of DeepSeek remains in src
# or config. The one exemption is the defensive deny-list of API-key environment names
# (brain_specs.ENV_FORBIDDEN_NAMES): its DEEPSEEK_API_KEY entry blocks a key and adds nothing, so
# exactly one occurrence in that one file is allowed. "dsh" counts as a word between any two
# characters that are not letters or digits (so "_dsh_" and "~/.dsh/" count, "handshake" does not).
REMOVED_PROVIDER: Final = re.compile(r"deep[\s_-]?seek|(?<![a-z0-9])dsh(?![a-z0-9])", re.IGNORECASE)
DENY_LIST_FILE: Final = "src/trader_domain/brain_specs.py"
DENY_LIST_NAME: Final = "DEEPSEEK_API_KEY"

# M§4 of spec/master-prompt.md, byte for byte.
SENTENCE_BYTES: Final = (
    b"Subscription integration unavailable through an officially supported mechanism."
)


def _record(provider: str, plan: str) -> TermsRecord:
    record = terms_of(ProviderId(provider), VendorPlan(plan))
    assert record is not None, (provider, plan)
    return record


def removed_provider_traces(root: Path) -> list[str]:
    """Every ``path: match`` of the removed provider in the files under ``root``/src and /config."""
    traces: list[str] = []
    for top in ("src", "config"):
        for path in sorted((root / top).rglob("*")):
            if not path.is_file() or "__pycache__" in path.parts:
                continue
            relative = path.relative_to(root).as_posix()
            text = path.read_text(encoding="utf-8")
            if relative == DENY_LIST_FILE:
                text = text.replace(DENY_LIST_NAME, "", 1)
            traces.extend(f"{relative}: {hit.group()}" for hit in REMOVED_PROVIDER.finditer(text))
    return traces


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
    assert record.checked_utc == CHECKED
    if record.provider in API_KEY_PROVIDERS:
        assert "No API keys for AI" in record.source
    else:
        assert record.source.startswith("research/ai-providers.md")


def test_the_reasons_that_the_plan_names_are_carried() -> None:
    assert "B15" in _record("vibe_cli", "MISTRAL_PRO").reason
    assert "API key" in _record("vibe_cli", "MISTRAL_FREE").reason
    assert "never FINAL" in _record("copilot_cli", "COPILOT_FREE").reason
    assert "never FINAL" not in _record("copilot_cli", "COPILOT_PRO").reason
    assert "leaning NOT ALLOWED" in _record("agy_cli", "GEMINI_AI_PRO").reason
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
    # Version 2: the user's decision of 2026-10-23 removed the DeepSeek row and changed Kimi's.
    assert type(TERMS_REGISTER_VERSION) is int
    assert TERMS_REGISTER_VERSION == 2


# --- the removed provider (readme-answers 2026-10-23) --------------------------------------------
def test_no_trace_of_the_removed_provider_remains_in_src_or_config() -> None:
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
        (DENY_LIST_FILE, "DEEPSEEK_API_KEY DEEPSEEK_API_KEY"),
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
    other.write_text("# handshake HANDSHAKE_ROUNDS thresholds dashboard dshift\n", encoding="utf-8")
    cached = tmp_path / "src" / "__pycache__" / "x.py"
    cached.parent.mkdir(parents=True)
    cached.write_text("DSH_CLI\n", encoding="utf-8")
    assert removed_provider_traces(tmp_path) == []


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
