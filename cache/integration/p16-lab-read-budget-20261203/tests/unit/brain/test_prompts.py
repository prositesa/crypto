"""Golden candidate DATA only; no provider, charter, activation or quality-gain proof.

The seven hashes and byte lengths come from the frozen BP2/PORTFOLIO inventory,
not from the implementation under test. No ignored cache artifact is needed in
an isolated Linux test archive.
"""

import ast
import builtins
import hashlib
import os
from collections.abc import Callable
from dataclasses import FrozenInstanceError
from enum import StrEnum
from operator import setitem
from pathlib import Path
from typing import Final, cast

import pytest

from tests.conftest import PROJECT_ROOT
from trader.agent.brain.prompts import (
    BP2_COMMON_CANDIDATE,
    CANDIDATE_ROLE_PROMPTS,
    CandidateRolePrompt,
    candidate_prompt_for,
    render_candidate_prompt,
)
from trader_domain.brain_catalog import Role
from trader_domain.brain_outputs import OutputSchemaId

COMMON_SHA: Final = "5c96737dcda5e6efa3944db1d325444932eaddea28bfba6702050755a18e0b97"
BASE_SHA: Final = "b2c7140afd5612ec983a2efad4d819c45804e7d4effcaa7442f9d6d5ff94b92f"
OVERLAY_SHA: Final = "f6439402a12019307b867c432b690deba13b49dbbe226fd1f4ea53bcdfd65a16"
BASE_ARTIFACT: Final = (
    ".cache/brain-design/quality-uplift-20261022/role-cards-bp2-quality-candidate.json"
)
OVERLAY_ARTIFACT: Final = (
    ".cache/brain-design/quality-uplift-20261022/"
    "portfolio-role-card-bp2-addendum-root-20261022.json"
)
GOLDENS: Final[dict[Role, tuple[OutputSchemaId, str, str, int, str]]] = {
    Role.FORECASTER: (
        OutputSchemaId.FORECAST,
        "8150e8e3e2d03ba98420ec31e9adaec3f2b86e695d795814e10583b341dd2349",
        "e07653316b106bc714c109a872e4cd32b1e8766306746d70ad78504dbb24d2f6",
        1696,
        "/role_cards/FORECASTER",
    ),
    Role.BULL: (
        OutputSchemaId.ADVISOR,
        "99f05fd9311504ba49309dcfb882b9fbf23a723804626b29a827eca1d4c11f40",
        "34060ab7c1da2e296653d31ddeb3a9d650bc97e3f2ac881a3feabcaad8f28669",
        1697,
        "/role_cards/BULL",
    ),
    Role.BEAR: (
        OutputSchemaId.ADVISOR,
        "dfb39c53c5861616adfc8f2bc07ee6965f5208b47a15f68700efe3788a85f47f",
        "9a003109ef82d3463ba2a917a6645415f069b8dab37ebdb81da03cae0382bb08",
        1879,
        "/role_cards/BEAR",
    ),
    Role.RISK: (
        OutputSchemaId.ADVISOR,
        "8d503b29ef6c20589d17aabe9cce09a4226bb43448e541b16b5f73bfe4a7e7da",
        "e4a1382fba897af11bf908df1e07625fbd115c00c4024c377837cfa4439fd1ba",
        1908,
        "/role_cards/RISK",
    ),
    Role.PORTFOLIO: (
        OutputSchemaId.ADVISOR,
        "94ee33319deb3303a789cd94520a300f5468adcc1c14d49a938dbce8c10aaa0a",
        "c01e6d65b9cb7555eb64249471fc01e0869ac0d7d59616ed272743d09332ffd9",
        2254,
        "/append_role_cards/PORTFOLIO",
    ),
    Role.FINAL: (
        OutputSchemaId.DECISION,
        "5951770c336218459fb8153ecbe232844cb9eb641a5d047d484d6dbd65cd121f",
        "46752fbe07996d7bfef0d27c4c68dc45985aec2e06ce20736f230bb91e7b3e40",
        2386,
        "/role_cards/FINAL",
    ),
    Role.SCREENER: (
        OutputSchemaId.FORECAST,
        "f990cce0a8df993ec4bde989f016b41a32c1377e3ef64bdb70e0e2f903431f3c",
        "dcfb023beeb5f56d87ca63a2b334b5d07744a5275b8cc6e582b45ecad54b9940",
        1604,
        "/role_cards/SCREENER",
    ),
}


@pytest.mark.parametrize("role", tuple(GOLDENS))
def test_exact_seven_candidate_role_bytes_hashes_and_metadata(role: Role) -> None:
    schema, card_hash, rendered_hash, size, pointer = GOLDENS[role]
    candidate = candidate_prompt_for(role)
    assert type(candidate) is CandidateRolePrompt
    assert candidate.role is role
    assert candidate.schema_id is schema
    assert candidate.candidate_version == "bp2-quality-candidate-20261022"
    assert candidate.state == "UNMEASURED_NOT_ACTIVATED"
    assert candidate.card_pointer == pointer
    assert candidate.common_sha256 == COMMON_SHA
    assert candidate.card_sha256 == card_hash
    assert hashlib.sha256(candidate.card_text.encode("utf-8")).hexdigest() == card_hash
    rendered = render_candidate_prompt(role)
    assert rendered == candidate.text == BP2_COMMON_CANDIDATE + "\n\n" + candidate.card_text
    assert hashlib.sha256(rendered.encode("utf-8")).hexdigest() == rendered_hash
    assert candidate.rendered_sha256 == rendered_hash
    assert len(rendered.encode("utf-8")) == candidate.utf8_bytes == size
    assert candidate_prompt_for(role) is candidate
    assert candidate.common_source.artifact == BASE_ARTIFACT
    assert candidate.common_source.revision == 3
    assert candidate.common_source.sha256 == BASE_SHA
    assert candidate.common_source.source_status == (
        "REVIEWABLE_PROMPT_CANDIDATE_NO_MEASURED_QUALITY_GAIN_OR_ACTUAL_ADOPTION"
    )
    if role is Role.PORTFOLIO:
        assert candidate.card_source.artifact == OVERLAY_ARTIFACT
        assert candidate.card_source.revision == 2
        assert candidate.card_source.sha256 == OVERLAY_SHA
        assert candidate.card_source.source_status == (
            "REVIEWABLE_PROSE_ADDITIVE_PORTFOLIO_CARD_NO_ACTUAL_PROMPT_ADOPTION_OR_MEASURED_GAIN"
        )
    else:
        assert candidate.card_source is candidate.common_source


def test_common_bytes_and_role_coverage_are_independently_pinned() -> None:
    assert hashlib.sha256(BP2_COMMON_CANDIDATE.encode("utf-8")).hexdigest() == COMMON_SHA
    assert {role.value for role in Role} == {
        "FORECASTER",
        "BULL",
        "BEAR",
        "RISK",
        "PORTFOLIO",
        "FINAL",
        "SCREENER",
    }
    assert set(CANDIDATE_ROLE_PROMPTS) == set(GOLDENS) == set(Role)


class OtherRole(StrEnum):
    FINAL = "FINAL"


@pytest.mark.parametrize(
    "value", ["FINAL", "FORECASTER", "unknown", 1, True, None, OtherRole.FINAL]
)
@pytest.mark.parametrize("operation", [candidate_prompt_for, render_candidate_prompt])
def test_only_a_native_role_is_accepted(
    value: object, operation: Callable[[Role], CandidateRolePrompt | str]
) -> None:
    with pytest.raises(TypeError, match="native Role"):
        operation(cast("Role", value))


def test_registry_cannot_be_mutated() -> None:
    original = candidate_prompt_for(Role.FINAL)
    with pytest.raises(TypeError):
        setitem(
            cast("dict[Role, CandidateRolePrompt]", CANDIDATE_ROLE_PROMPTS),
            Role.FINAL,
            original,
        )
    assert candidate_prompt_for(Role.FINAL) is original


def _attempt_metadata_mutation(target: object, field: str, value: object) -> None:
    setattr(target, field, value)


@pytest.mark.parametrize("role", [Role.FORECASTER, Role.PORTFOLIO])
def test_candidate_and_nested_provenance_are_frozen(role: Role) -> None:
    candidate = candidate_prompt_for(role)
    with pytest.raises(FrozenInstanceError):
        _attempt_metadata_mutation(candidate, "text", "replacement")
    with pytest.raises(FrozenInstanceError):
        _attempt_metadata_mutation(candidate.card_source, "revision", 999)
    assert candidate.state == "UNMEASURED_NOT_ACTIVATED"


def _external_source_forbidden(*_args: object, **_kwargs: object) -> None:
    pytest.fail("candidate lookup must use frozen DATA only")


def test_lookup_and_render_do_not_read_an_external_source(monkeypatch: pytest.MonkeyPatch) -> None:
    with monkeypatch.context() as guarded:
        guarded.setattr(builtins, "open", _external_source_forbidden)
        guarded.setattr(os, "open", _external_source_forbidden)
        guarded.setattr(os, "getenv", _external_source_forbidden)
        guarded.setattr(Path, "read_text", _external_source_forbidden)
        guarded.setattr(Path, "read_bytes", _external_source_forbidden)
        output = tuple(render_candidate_prompt(role) for role in GOLDENS)
    assert len(output) == 7


def test_portfolio_card_retains_the_reviewed_missing_holdings_constraint() -> None:
    card = candidate_prompt_for(Role.PORTFOLIO).card_text
    assert "For the current brain.pack.v1, account is None" in card
    assert "no portfolio holdings book" in card
    assert "set portfolio_effect to NOT_APPLICABLE" in card
    assert "Never call an absent portfolio check passed" in card


def test_module_surface_is_pure_data_and_existing_l0_types_only() -> None:
    path = PROJECT_ROOT / "src/trader/agent/brain/prompts.py"
    tree = ast.parse(path.read_bytes())
    imports = {
        alias.name
        for node in ast.walk(tree)
        if isinstance(node, ast.Import)
        for alias in node.names
    } | {
        node.module
        for node in ast.walk(tree)
        if isinstance(node, ast.ImportFrom) and node.module is not None
    }
    assert imports == {
        "hashlib",
        "collections.abc",
        "dataclasses",
        "types",
        "typing",
        "trader_domain.brain_catalog",
        "trader_domain.brain_outputs",
        "trader_domain.risk_intent",  # L0 RiskBook for the non-LIVE V2 instruction.
    }
    names = {
        node.func.id if isinstance(node.func, ast.Name) else node.func.attr
        for node in ast.walk(tree)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name | ast.Attribute)
    }
    assert names <= {
        "dataclass",
        "sha256",
        "encode",
        "hexdigest",
        "_sha256",
        "len",
        "type",
        "CandidateSource",
        "CandidateRolePrompt",
        "_candidate",
        "MappingProxyType",
        "candidate_prompt_for",
        "TypeError",
        "ValueError",  # The V2 instruction rejects books other than PAPER/SIMULATION.
    }
