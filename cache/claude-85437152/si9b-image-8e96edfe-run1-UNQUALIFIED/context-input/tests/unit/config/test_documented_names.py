"""The registry names nothing that no document defines (GL 4.1: one definition site).

Review finding F4 (Step 1b): the first registry carried the namespaces ``phase.`` and ``setup.``
and the two ``trigger.session_filter.*`` keys without a row or a definition in any document. The
source strings admitted it ("key name PROPOSED"), the decision-row test cited a document that did
not contain the names, and nothing compared the code with the text. These tests read the
documents themselves (``docs/GLOSSARY.md`` 2.14 and ``docs/MARKET_INTELLIGENCE.md``) and compare
them with the registry in both directions, so a name added to one side only fails here.
"""

import re
from typing import Final

import pytest

from tests.conftest import PROJECT_ROOT
from trader.config.keys import default_registry
from trader.config.registry import NAMESPACE_RULES, NamespaceRule
from trader.config.vocab import AiReach, KeyClass

DOCS: Final = PROJECT_ROOT / "docs"
GL_2_14_HEADING: Final = "### 2.14 Configuration namespaces and AI reach"
PROVIDER_TOKEN: Final = "provider.<provider_id>.*"
# Document ids that a key source may cite: the document that owns the id prefix (GL 0.3).
OWNER_FILE_OF_PREFIX: Final = {
    "AR": "ARCHITECTURE.md",
    "AP": "AI_PROVIDERS.md",
    "AG": "AI_AGENT.md",
    "TL": "TOOLS.md",
    "EX": "EXECUTION.md",
    "RC": "RECONCILIATION.md",
    "RK": "RISK_PORTFOLIO.md",
    "MI": "MARKET_INTELLIGENCE.md",
    "LR": "LEARNING_RESEARCH.md",
    "SC": "SECURITY.md",
    "DP": "DEPLOYMENT_DESKTOP.md",
    "GL": "GLOSSARY.md",
}
CITED_ID_RE: Final = re.compile(
    r"\b(?P<prefix>AR|AP|AG|TL|EX|RC|RK|MI|LR|SC|DP|GL)-[A-Za-z]*[0-9][A-Za-z0-9.-]*"
)
SESSION_FILTER_KEYS: Final = (
    "trigger.session_filter.enabled",
    "trigger.session_filter.windows_utc",
)


def _read(name: str) -> str:
    return (DOCS / name).read_text(encoding="utf-8")


def _gl_2_14_rows() -> dict[str, tuple[str, str, str]]:
    """Namespace token -> (owner cell, class cell, AI reach cell) from the GL 2.14 table."""
    text = _read("GLOSSARY.md")
    start = text.index(GL_2_14_HEADING)
    end = text.index("\n## ", start)
    rows: dict[str, tuple[str, str, str]] = {}
    for line in text[start:end].splitlines():
        if not line.startswith("| `"):
            continue
        cells = [cell.strip() for cell in line.strip().strip("|").split("|", 4)]
        namespace, owner, cls, reach, _content = cells
        for token in re.findall(r"`([^`]+)`", namespace):
            rows[token] = (owner, cls, reach)
    return rows


def _token_of(rule: NamespaceRule) -> str:
    """How GL 2.14 spells the namespace of a rule: ``sec.*`` for ``sec.``, an exact key as is."""
    if rule.prefix == "provider.":
        return PROVIDER_TOKEN
    return f"{rule.prefix}*" if rule.prefix.endswith(".") else rule.prefix


def _prefix_of(token: str) -> str:
    if token == PROVIDER_TOKEN:
        return "provider."
    return token[:-1] if token.endswith(".*") else token


def test_the_gl_2_14_table_was_found_and_is_not_empty() -> None:
    rows = _gl_2_14_rows()
    assert len(rows) >= 25
    assert "sec.*" in rows
    assert "bench.*" in rows


@pytest.mark.parametrize("rule", NAMESPACE_RULES, ids=[rule.prefix for rule in NAMESPACE_RULES])
def test_every_namespace_rule_of_the_registry_is_a_row_of_gl_2_14(rule: NamespaceRule) -> None:
    rows = _gl_2_14_rows()
    token = _token_of(rule)
    assert token in rows, f"GL 2.14 has no row for {token}"
    owner, cls, reach = rows[token]
    assert owner == rule.owner, f"{token}: owner document differs"
    assert cls.split()[0] == rule.cls.value, f"{token}: class differs"
    assert rule.ai_reach.value in reach, f"{token}: AI reach differs"


def test_every_row_of_gl_2_14_is_a_namespace_rule_of_the_registry() -> None:
    documented = {_prefix_of(token) for token in _gl_2_14_rows()}
    coded = {rule.prefix for rule in NAMESPACE_RULES}
    assert documented - coded == set(), "a GL 2.14 row has no rule in the registry"
    assert coded - documented == set(), "a registry rule has no row in GL 2.14"


def test_the_namespaces_that_step_1b_added_to_the_vocabulary_are_class_h_and_never_ai() -> None:
    rows = _gl_2_14_rows()
    for token in ("phase.*", "setup.*"):
        owner, cls, reach = rows[token]
        assert cls == KeyClass.H.value
        assert reach == AiReach.NEVER.value
        assert owner in {"ARCHITECTURE", "DEPLOYMENT_DESKTOP"}


@pytest.mark.parametrize("name", SESSION_FILTER_KEYS)
def test_the_session_filter_keys_are_defined_in_the_market_intelligence_document(
    name: str,
) -> None:
    text = _read("MARKET_INTELLIGENCE.md")
    row = next(line for line in text.splitlines() if line.startswith("| MI-W8 |"))
    assert f"`{name}`" in row
    assert "class H" in row
    assert "AI reach NEVER" in row
    assert name in _read("GLOSSARY.md")  # the trigger.* row of GL 2.14 names them too


@pytest.mark.parametrize("name", SESSION_FILTER_KEYS)
def test_the_session_filter_keys_are_class_h_and_never_ai(name: str) -> None:
    registry = default_registry()
    key = registry.resolve(name)
    rule = registry.rule_for(name)
    assert key.cls is KeyClass.H
    assert rule is not None
    assert rule.ai_reach is AiReach.NEVER


def test_no_registered_key_admits_that_its_name_is_only_proposed() -> None:
    """A name is entered in its owner document before it is registered."""
    proposed = [key.name for key in default_registry().keys if "PROPOSED" in key.source]
    assert proposed == []


def test_every_document_id_that_a_key_source_cites_exists_in_the_owner_document() -> None:
    missing: list[str] = []
    texts: dict[str, str] = {}
    for key in default_registry().keys:
        for match in CITED_ID_RE.finditer(key.source):
            cited = match.group(0).rstrip(".-")
            file_name = OWNER_FILE_OF_PREFIX[match.group("prefix")]
            text = texts.setdefault(file_name, _read(file_name))
            if cited not in text:
                missing.append(f"{key.name}: {cited} not in {file_name}")
    assert missing == []
