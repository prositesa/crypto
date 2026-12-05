"""P78-2 R8: the final rendered prompt, its PC2-14 size count and the S2 schema binding."""

import hashlib
from dataclasses import replace
from typing import Final

import pytest

from tests.safebox.attestd.test_slots import DATA, profiles
from trader_domain.brain_outputs import schema_bytes
from trader_safebox import wire
from trader_safebox.attestd.protocol import BoundCall, CallBody, CallRun, bind_call
from trader_safebox.attestd.render import (
    MAX_CHARTER_BYTES,
    PromptTooLargeError,
    RenderError,
    digests,
    prompt_binding,
    render_prompt,
)
from trader_safebox.attestd.spawn_profile import (
    ARGV_PROMPT_LIMIT_BYTES,
    ProfileHeldError,
    RunKind,
    load_profiles,
)

CHARTER: Final = "CHARTER CORE v1"
SCHEMA: Final = schema_bytes("brain.decision.v1").decode("ascii")
PEERS: Final = {"claude_cli": 1131, "agy_cli": 1132, "codex_cli": 1133}
MODELS: Final = {"claude_cli": "sonnet", "agy_cli": "gemini-test", "codex_cli": "gpt-test"}


def call(
    provider: str = "claude_cli",
    *,
    system: str = "ROLE CARD",
    user: str = "user text",
    schema: str | None = SCHEMA,
    kind: wire.CallKind | RunKind = wire.CallKind.FINAL,
) -> BoundCall:
    body = (
        CallBody(system, user)
        if schema is None
        else CallBody(system, user, "brain.decision.v1", schema)
    )
    request = CallRun("call1", "episode1", kind, "FINAL", MODELS[provider], body)
    return bind_call(request, peer_uid=PEERS[provider], profiles=profiles())


def test_a_file_provider_gets_the_charter_first_in_its_system_file_and_only_user_text() -> None:
    rendered = render_prompt(call("claude_cli"), CHARTER)
    assert rendered.system_file
    assert rendered.system == b"CHARTER CORE v1\n\nROLE CARD"
    assert rendered.prompt == b"user text"
    assert rendered.prompt_bytes == len(b"user text")
    assert rendered.schema == SCHEMA.encode("ascii")
    assert rendered.charter_core == CHARTER.encode()


@pytest.mark.parametrize("provider", ["agy_cli", "codex_cli"])
def test_a_prompt_provider_gets_charter_role_card_and_user_text_in_one_prompt(
    provider: str,
) -> None:
    rendered = render_prompt(call(provider), CHARTER)
    assert not rendered.system_file
    assert rendered.prompt == b"CHARTER CORE v1\n\nROLE CARD\n\nuser text"
    assert rendered.system == b"CHARTER CORE v1\n\nROLE CARD"


def test_an_empty_role_card_leaves_the_charter_alone_as_the_system_block() -> None:
    rendered = render_prompt(call("agy_cli", system=""), CHARTER)
    assert rendered.system == CHARTER.encode()
    assert rendered.prompt == b"CHARTER CORE v1\n\nuser text"


BIG_CHARTER: Final = "C" * 16_384
BIG_CARD: Final = "S" * 16_384


def argv_case(total: int) -> BoundCall:
    """An agy call whose FINAL rendered prompt with ``BIG_CHARTER`` is ``total`` UTF-8 bytes."""
    fixed = len(BIG_CHARTER) + 2 + len(BIG_CARD) + 2
    user_bytes = total - fixed
    # Two-byte Arabic letters plus ASCII padding, inside the 96 KiB user-text bound.
    letters = 10_000
    user = "ت" * letters + "x" * (user_bytes - 2 * letters)
    return call("agy_cli", system=BIG_CARD, user=user)


@pytest.mark.parametrize(("offset", "refused"), [(-1, False), (0, True), (1, True)])
def test_pc2_14_counts_charter_role_card_and_user_text_at_the_exact_boundary(
    offset: int, refused: bool
) -> None:
    bound = argv_case(ARGV_PROMPT_LIMIT_BYTES + offset)
    assert len(bound.request.body.user_text.encode()) <= 96 * 1024
    if refused:
        with pytest.raises(PromptTooLargeError, match="PROMPT_TOO_LARGE"):
            render_prompt(bound, BIG_CHARTER)
    else:
        assert render_prompt(bound, BIG_CHARTER).prompt_bytes == ARGV_PROMPT_LIMIT_BYTES - 1


def test_the_charter_alone_can_push_an_argv_prompt_over_the_limit() -> None:
    bound = argv_case(ARGV_PROMPT_LIMIT_BYTES - 1)
    assert render_prompt(bound, BIG_CHARTER).prompt_bytes == ARGV_PROMPT_LIMIT_BYTES - 1
    with pytest.raises(PromptTooLargeError):
        render_prompt(bound, BIG_CHARTER + "!")


def test_a_stdin_provider_has_no_argv_limit() -> None:
    user = "x" * (96 * 1024)
    rendered = render_prompt(call("codex_cli", system="s" * (32 * 1024), user=user), "c" * 32768)
    assert rendered.prompt_bytes > ARGV_PROMPT_LIMIT_BYTES


@pytest.mark.parametrize(
    "charter",
    ["", "core\x00", "x" * (MAX_CHARTER_BYTES + 1), "\ud800", b"bytes", None],
    ids=["empty", "nul", "oversize", "surrogate", "bytes", "none"],
)
def test_the_charter_core_is_bounded_text(charter: object) -> None:
    with pytest.raises(RenderError):
        render_prompt(call(), charter)  # type: ignore[arg-type]


def test_every_shipped_template_needs_its_schema_and_never_ignores_one() -> None:
    for provider in PEERS:
        with pytest.raises(RenderError, match="schema"):
            render_prompt(call(provider, schema=None), CHARTER)
    table = profiles()
    claude = table.for_peer(1131)
    no_schema = replace(claude, argv=("-p", "--model", "{model}"))
    bound = BoundCall(no_schema, call("claude_cli").request)
    with pytest.raises(RenderError, match="schema"):
        render_prompt(bound, CHARTER)


@pytest.mark.parametrize("kind", [RunKind.STATUS, RunKind.VERSION])
def test_frozen_command_runs_have_no_prompt(kind: RunKind) -> None:
    bound = call("codex_cli", schema=None, kind=kind)
    with pytest.raises(RenderError, match="frozen command"):
        render_prompt(bound, CHARTER)


def test_a_held_profile_never_renders() -> None:
    held = load_profiles(DATA.read_bytes()).listed_peer(1131)
    with pytest.raises(ProfileHeldError):
        render_prompt(BoundCall(held, call("claude_cli").request), CHARTER)


def test_the_digests_cover_exactly_the_written_bytes_and_bind_the_schema() -> None:
    rendered = render_prompt(call("claude_cli"), CHARTER)
    found = digests(rendered)
    assert found.charter_core_sha256 == hashlib.sha256(b"CHARTER CORE v1").hexdigest()
    assert found.system_sha256 == hashlib.sha256(rendered.system).hexdigest()
    assert found.schema_sha256 == hashlib.sha256(SCHEMA.encode()).hexdigest()
    preimage = (
        b"attestd.prompt.v1\x00"
        + len(rendered.prompt).to_bytes(8, "big")
        + rendered.prompt
        + b"\x01"
        + len(SCHEMA).to_bytes(8, "big")
        + SCHEMA.encode()
    )
    assert prompt_binding(rendered.prompt, rendered.schema) == preimage
    assert found.prompt_sha256 == hashlib.sha256(preimage).hexdigest()
    other = render_prompt(call("claude_cli", schema=SCHEMA.replace("FINAL", "FINAl")), CHARTER)
    assert other.prompt == rendered.prompt
    assert digests(other).prompt_sha256 != found.prompt_sha256


def test_the_binding_is_unambiguous_between_prompt_and_schema_bytes() -> None:
    assert prompt_binding(b"ab", b"c") != prompt_binding(b"a", b"bc")
    assert prompt_binding(b"ab", None) != prompt_binding(b"ab", b"")
    assert prompt_binding(b"", None).endswith(b"\x00")
