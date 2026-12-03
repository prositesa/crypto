"""FN15 original prompt/config guard and retained scanner comparison controls.

The retained scanner comparison never replaces the original configuration guard.
Original synthetic canaries must be refused by that bound guard; original public
prompt constructors and copied text retain their expected outcomes. No provider
or native authority is created. Historical misses remain in the pre-change Git
source and phase evidence.
"""

import ast
from collections.abc import Callable, Sequence
from dataclasses import replace
from pathlib import Path
from typing import Any, Final, cast

import pytest

from tests.conftest import PROJECT_ROOT
from tests.security.native_prompt_canaries import native_prompt_canaries
from tests.security.test_secret_sinks import CANARIES, VENUE_SECRETS
from tests.unit.brain import pack_builders
from tests.unit.brain import record_builders as old
from tests.unit.brain.management_builders import DEADLINE_NS, management_pack
from tests.unit.brain.test_budget import P, policy
from tests.unit.brain.test_runtime import TREE, probe
from trader.admin.vault.vaultkey import VaultKey
from trader.agent.brain.journal import BrainJournal
from trader.agent.brain.prompts import CANDIDATE_ROLE_PROMPTS
from trader.agent.brain.providers_state import provider_state_digest
from trader.agent.brain.runtime import BrainRuntime, RuntimeRefusedError
from trader.config.secret_scan import looks_like_secret, redact_name, tree_has_secret
from trader.obs import prompt_guard
from trader.obs.sink_scanner import SecretFinding, SecretKind, scan_text
from trader.sys.service.recovered_management import recovered_management_job
from trader_domain.brain_catalog import Role
from trader_domain.brain_pack import EvidencePack, SelfReview, pack_bytes, pack_sha256
from trader_domain.brain_records import AiDispatchRecord, SecurityEventKind, SecurityEventRecord
from trader_domain.brain_specs import CLAUDE_SPEC
from trader_domain.brain_wire import BrainCallRequest
from trader_domain.clock import ManualClock
from trader_domain.portal_devices import (
    device_token_from_bytes,
    parse_device_token,
    set_cookie_header,
)

_CANARY_TEXTS: Final = tuple(canary for _, canary in CANARIES)
_VENUE_TEXTS: Final = tuple(text for _, text, _ in VENUE_SECRETS)
_NATIVE_CANARIES: Final = native_prompt_canaries()


def _in_prompt(secret: str) -> str:
    """A secret inside prompt-shaped text: prose before it, an instruction after it."""
    return f"Evidence for BTCUSDT at 67000.5, risk 0.25R.\n{secret}\nReturn only the closed JSON."


def _not_refused(texts: Sequence[str]) -> list[int]:
    """Indexes of the texts the bound predicate does not refuse (anything but exactly True)."""
    return [
        index
        for index, text in enumerate(texts)
        if prompt_guard.prompt_has_secret(text) is not True
    ]


def _assert_every_secret_is_refused() -> None:
    for texts in (_CANARY_TEXTS, _VENUE_TEXTS):
        assert _not_refused(texts) == []
        assert _not_refused([_in_prompt(text) for text in texts]) == []


# --- (1) every FN15 canary and venue secret is refused -------------------------------------------


def test_the_canary_tables_are_the_fn15_tables() -> None:
    assert len(_CANARY_TEXTS) == len(CANARIES) >= 19
    assert len(_VENUE_TEXTS) == len(VENUE_SECRETS) >= 16
    assert {kind for kind, _ in CANARIES} >= {
        SecretKind.TVK1,
        SecretKind.PRIVATE_KEY,
        SecretKind.ENCODED_SECRET,
        SecretKind.KEY_ID,
        SecretKind.JWT,
        SecretKind.GITHUB_TOKEN,
        SecretKind.API_TOKEN,
        SecretKind.DEVICE_COOKIE,
        SecretKind.PAIRING_CODE,
        SecretKind.SMTP_APP_PASSWORD,
    }


def test_every_fn15_canary_and_venue_secret_is_refused() -> None:
    _assert_every_secret_is_refused()


def test_the_runtime_refusal_expression_sees_exact_booleans() -> None:
    """BrainRuntime refuses unless ``prompt_guard(text) is not False`` is false."""
    allowed = prompt_guard.prompt_has_secret("Forecast BTCUSDT for the next 4h bar.")
    refused = prompt_guard.prompt_has_secret(_in_prompt(_CANARY_TEXTS[0]))
    assert type(allowed) is bool
    assert type(refused) is bool
    assert (allowed is not False, refused is not False) == (False, True)


# --- (4) MS-01: the scanner removed turns the canary test RED ------------------------------------


def test_ms01_a_constant_false_predicate_turns_the_canary_test_red(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def constant_false(_text: str) -> bool:
        return False

    monkeypatch.setattr(prompt_guard, "prompt_has_secret", constant_false)
    assert _not_refused(_CANARY_TEXTS) == list(range(len(_CANARY_TEXTS)))
    assert _not_refused(_VENUE_TEXTS) == list(range(len(_VENUE_TEXTS)))
    with pytest.raises(AssertionError):
        test_every_fn15_canary_and_venue_secret_is_refused()


def test_ms01_a_scanner_that_finds_nothing_turns_the_canary_test_red(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def finds_nothing(_text: str) -> tuple[SecretFinding, ...]:
        return ()

    monkeypatch.setattr(prompt_guard, "scan_text", finds_nothing)
    assert _not_refused(_CANARY_TEXTS) == list(range(len(_CANARY_TEXTS)))
    with pytest.raises(AssertionError):
        test_every_fn15_canary_and_venue_secret_is_refused()


# --- (2) the original configuration guard covers the retained canaries ---------------------------


@pytest.mark.parametrize("texts", [_CANARY_TEXTS, _VENUE_TEXTS, _NATIVE_CANARIES])
def test_original_configuration_guard_refuses_bare_embedded_and_copied_canaries(
    texts: tuple[str, ...],
) -> None:
    for text in texts:
        for supplied in (text, _in_prompt(text)):
            copied = supplied.encode("utf-8").decode("utf-8")
            assert looks_like_secret(supplied) is True
            assert looks_like_secret(copied) is True
            assert tree_has_secret({"evidence": [copied]}) is True
            assert tree_has_secret({copied: "ordinary"}) is True
            shown = redact_name(copied)
            assert copied not in shown
            assert looks_like_secret(shown) is False


def test_the_original_encoded_alphabet_miss_is_refused_without_a_new_guard() -> None:
    # This retained seed lacks a 40-character alphanumeric run.
    plus_slash = "ab+/" * 11
    assert looks_like_secret(plus_slash) is True
    assert prompt_guard.prompt_has_secret(plus_slash) is True


# The other direction: bare markers the configuration guard refuses and the scanner does not.
# Binding the scanner predicate INSTEAD of looks_like_secret would stop refusing these.
_CONFIG_ONLY_REFUSALS: Final = (
    "-----BEGIN " + "CERTIFICATE-----",
    "-----BEGIN " + "PUBLIC KEY-----",
    "AKIA" + "ABCDEFGHIJKLMNOP",
    "x-mbx-" + "apikey",
    "token=" + "UNKNOWN",
    "password: " + "none given",
)


@pytest.mark.parametrize("text", _CONFIG_ONLY_REFUSALS)
def test_markers_only_the_configuration_guard_refuses_are_pinned(text: str) -> None:
    assert looks_like_secret(text) is True
    assert scan_text(text) == ()
    assert prompt_guard.prompt_has_secret(text) is False


# --- (3) legitimate prompt-shaped text and its measured outcome ----------------------------------


def _pack() -> EvidencePack:
    return pack_builders.evidence_pack()


def _review_pack() -> EvidencePack:
    pack = _pack()
    return EvidencePack.seal(
        as_of_exch_ms=pack.as_of_exch_ms,
        symbols=pack.symbols,
        self_review=SelfReview(
            invalid_outputs="INSUFFICIENT_DATA",
            late_answers="INSUFFICIENT_DATA",
            calibration="INSUFFICIENT_DATA",
            confident_misses="INSUFFICIENT_DATA",
            lessons="INSUFFICIENT_DATA",
        ),
    )


def _pack_text() -> str:
    """What a prompt embeds: the canonical bytes of the whole pack (brain_pack.pack_bytes)."""
    return pack_bytes(_pack()).decode("utf-8")


def _answer(schema_id: str) -> Callable[[], str]:
    return lambda: pack_builders.text(pack_builders.valid_answer(_pack(), schema_id))


def _card(role: Role) -> Callable[[], str]:
    return lambda: CANDIDATE_ROLE_PROMPTS[role].text


def _request_field(name: str) -> Callable[[], str]:
    return lambda: str(getattr(pack_builders.call_request(_pack()), name))


def _const(text: str) -> Callable[[], str]:
    return lambda: text


_NONE: Final[tuple[SecretKind, ...]] = ()
_KEY_ID: Final = (SecretKind.KEY_ID,)
_ENCODED: Final = (SecretKind.ENCODED_SECRET,)
_ASSIGNMENT: Final = (SecretKind.SECRET_ASSIGNMENT,)

# (label, text producer, scanner kinds, does looks_like_secret refuse it today)
LEGITIMATE: Final[tuple[tuple[str, Callable[[], str], tuple[SecretKind, ...], bool], ...]] = (
    # Real rendering shapes: allowed by both predicates.
    ("evidence pack canonical JSON", _pack_text, _NONE, False),
    (
        "evidence pack with self-review",
        lambda: pack_bytes(_review_pack()).decode("utf-8"),
        _NONE,
        False,
    ),
    *((f"role card {role.value}", _card(role), _NONE, False) for role in Role),
    ("forecast answer JSON", _answer(pack_builders.FORECAST), _NONE, False),
    ("advisor answer JSON", _answer(pack_builders.ADVISOR), _NONE, False),
    ("decision answer JSON", _answer(pack_builders.DECISION), _NONE, False),
    ("request id", _request_field("request_id"), _NONE, False),
    ("cycle id", _request_field("cycle_id"), _NONE, False),
    ("account id", _request_field("account_id"), _NONE, False),
    ("pack reference pk_<16 hex>", _request_field("pack_ref"), _NONE, False),
    ("model id", _request_field("model_id"), _NONE, False),
    ("output schema id", _request_field("output_schema_id"), _NONE, False),
    ("symbol", _const("1000SHIBUSDT"), _NONE, False),
    ("section id", _const("BTCUSDT.bars15m"), _NONE, False),
    ("decimals", _const("67000.5 0.000000001 -0.0125"), _NONE, False),
    ("R multiples", _const("risk 0.25R, target 2R, stop -1R"), _NONE, False),
    ("ISO timestamp", _const("2026-10-15T12:00:00.123456+00:00"), _NONE, False),
    ("exchange milliseconds", _const("as_of_exch_ms=1792000800000"), _NONE, False),
    ("usage counter", _const("tokens used: 4096"), _NONE, False),
    ("39-character run", _const("Q" * 39), _NONE, False),
    # Legitimate shapes the scanner refuses: WIRING BLOCKERS (see the test below).
    ("pack sha256", lambda: pack_sha256(_pack()), _KEY_ID, True),
    ("request pack_sha256 field", _request_field("pack_sha256"), _KEY_ID, True),
    (
        "role card rendered sha256",
        lambda: CANDIDATE_ROLE_PROMPTS[Role.FINAL].rendered_sha256,
        _KEY_ID,
        True,
    ),
    (
        "pack sha256 named in prose",
        lambda: "Pack " + pack_sha256(_pack()) + " is the evidence for this cycle.",
        _KEY_ID,
        True,
    ),
    (
        "40-character reason code",
        _const("ACCOUNT_OPERATION_RETIREMENT_UNCONFIRMED"),
        _ENCODED,
        False,
    ),
    (
        "role card source status",
        lambda: CANDIDATE_ROLE_PROMPTS[Role.FINAL].card_source.source_status,
        _ENCODED,
        False,
    ),
    (
        "role card source artifact path",
        lambda: CANDIDATE_ROLE_PROMPTS[Role.FINAL].card_source.artifact,
        _ENCODED,
        False,
    ),
    ("40-character alphanumeric run", _const("Q" * 40), _ENCODED, True),
    ("prose with 'token:'", _const("The token: BTC is listed on the venue."), _ASSIGNMENT, True),
    (
        "prose with 'secret:'",
        _const("secret: the bull case has no hidden assumption"),
        _ASSIGNMENT,
        True,
    ),
)

# The labels of LEGITIMATE the scanner predicate refuses, with the exact sink_scanner rule.
WIRING_BLOCKERS: Final = {
    "pack sha256": SecretKind.KEY_ID,
    "request pack_sha256 field": SecretKind.KEY_ID,
    "role card rendered sha256": SecretKind.KEY_ID,
    "pack sha256 named in prose": SecretKind.KEY_ID,
    "40-character reason code": SecretKind.ENCODED_SECRET,
    "role card source status": SecretKind.ENCODED_SECRET,
    "role card source artifact path": SecretKind.ENCODED_SECRET,
    "40-character alphanumeric run": SecretKind.ENCODED_SECRET,
    "prose with 'token:'": SecretKind.SECRET_ASSIGNMENT,
    "prose with 'secret:'": SecretKind.SECRET_ASSIGNMENT,
}
# Of those, the shapes the configuration guard bound today lets through: NEW refusals at wiring.
NEW_REFUSALS_AT_WIRING: Final = frozenset(
    {
        "40-character reason code",
        "role card source status",
        "role card source artifact path",
    }
)


@pytest.mark.parametrize(
    ("label", "produce", "kinds", "config_refuses"),
    LEGITIMATE,
    ids=[row[0] for row in LEGITIMATE],
)
def test_legitimate_prompt_text_has_its_measured_outcome(
    label: str,
    produce: Callable[[], str],
    kinds: tuple[SecretKind, ...],
    config_refuses: bool,
) -> None:
    text = produce()
    assert type(text) is str
    assert text
    assert tuple(finding.kind for finding in scan_text(text)) == kinds, label
    assert prompt_guard.prompt_has_secret(text) is bool(kinds)
    assert looks_like_secret(text) is config_refuses
    copied = text.encode("utf-8").decode("utf-8")
    assert looks_like_secret(copied) is config_refuses
    assert tree_has_secret({"evidence": [copied]}) is config_refuses
    if not config_refuses:
        assert redact_name(copied) == copied


def test_the_wiring_blockers_are_exactly_the_refused_legitimate_shapes() -> None:
    refused = {
        label: scan_text(produce())[0].kind
        for label, produce, _, _ in LEGITIMATE
        if prompt_guard.prompt_has_secret(produce())
    }
    assert refused == WIRING_BLOCKERS
    assert {
        label
        for label, produce, _, _ in LEGITIMATE
        if prompt_guard.prompt_has_secret(produce()) and not looks_like_secret(produce())
    } == NEW_REFUSALS_AT_WIRING
    assert len(LEGITIMATE) - len(refused) == 26


def test_the_real_pack_text_carries_the_short_reference_not_the_full_hash() -> None:
    """Why the pack itself passes: it embeds pk_<16 hex>, never the 64-hex pack_sha256."""
    pack = _pack()
    text = _pack_text()
    assert pack.pack_ref in text
    assert pack_sha256(pack) not in text
    assert prompt_guard.prompt_has_secret(text) is False
    assert prompt_guard.prompt_has_secret(text + pack_sha256(pack)) is True


# --- fail-closed --------------------------------------------------------------------------------


class _Text(str):
    __slots__ = ()


@pytest.mark.parametrize(
    "bad", [b"bytes", bytearray(b"x"), 1, None, object(), ("BTCUSDT",), _Text("BTCUSDT")]
)
def test_non_native_text_is_refused_without_raising(bad: object) -> None:
    assert prompt_guard.prompt_has_secret(cast("Any", bad)) is True


@pytest.mark.parametrize(
    "error", [RuntimeError, ValueError, TypeError, RecursionError, MemoryError]
)
def test_a_scanner_error_is_refused_and_never_carries_the_text(
    monkeypatch: pytest.MonkeyPatch, error: type[Exception]
) -> None:
    seen: list[str] = []

    def failing(text: str) -> tuple[SecretFinding, ...]:
        seen.append(text)
        raise error(text)

    monkeypatch.setattr(prompt_guard, "scan_text", failing)
    assert prompt_guard.prompt_has_secret("Forecast BTCUSDT.") is True
    assert seen == ["Forecast BTCUSDT."]


@pytest.mark.parametrize("answer", [None, [], False, 0, "", [SecretKind.JWT]])
def test_a_scanner_answer_that_is_not_a_tuple_is_refused(
    monkeypatch: pytest.MonkeyPatch, answer: object
) -> None:
    monkeypatch.setattr(prompt_guard, "scan_text", lambda _text: answer)
    assert prompt_guard.prompt_has_secret("Forecast BTCUSDT.") is True


def test_the_healthy_scanner_path_is_the_real_scanner() -> None:
    """The controls above replace scan_text; unreplaced, the module binds the real one."""
    assert vars(prompt_guard)["scan_text"] is scan_text
    assert prompt_guard.prompt_has_secret("Forecast BTCUSDT.") is False


# --- static: stdlib-only, no I/O, not wired ------------------------------------------------------


def test_prompt_guard_imports_only_the_scanner_and_does_no_io() -> None:
    path = PROJECT_ROOT / "src" / "trader" / "obs" / "prompt_guard.py"
    tree = ast.parse(path.read_bytes(), filename=str(path))
    imported: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            imported.add(node.module or "")
    assert imported == {"typing", "trader.obs.sink_scanner"}
    banned = {"open", "print", "eval", "exec", "__import__", "getenv", "repr", "str", "format"}
    assert not any(
        isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in banned
        for node in ast.walk(tree)
    )
    assert not any(isinstance(node, (ast.Raise, ast.JoinedStr)) for node in ast.walk(tree))


def test_the_brain_service_still_binds_the_configuration_guard() -> None:
    """No wiring in this slice: the binding is a separate, blocked task."""
    path = PROJECT_ROOT / "src" / "trader" / "sys" / "service" / "brain.py"
    source = path.read_text(encoding="utf-8")
    assert source.count("prompt_guard=looks_like_secret") == 1
    assert "prompt_has_secret" not in source


def test_actual_management_prompt_constructor_and_copies_remain_allowed() -> None:
    pack = management_pack()
    job = recovered_management_job(
        pack,
        provider_id=P,
        account_id=pack_builders.ACCOUNT,
        model_id=old.MODEL,
        original_request_ref="recover:17:review:1",
        deadline_utc_ns=DEADLINE_NS,
    )
    assert job.management is not None
    assert job.management.request == job.request
    assert job.request.user_text == pack.document.decode("ascii")
    for text in (job.request.system_text, job.request.user_text):
        copied = text.encode("utf-8").decode("utf-8")
        assert looks_like_secret(text) is False
        assert looks_like_secret(copied) is False


@pytest.mark.parametrize("field", ["system_text", "user_text"])
@pytest.mark.parametrize("text", _CANARY_TEXTS + _VENUE_TEXTS + _NATIVE_CANARIES)
def test_original_runtime_checker_records_fixed_refusal_before_dispatch(
    tmp_path: Path, field: str, text: str
) -> None:
    # Actual BrainJournal/checker; no runner session, HUMAN act or provider is fabricated.
    clock = ManualClock(old.AT_NS)
    with BrainJournal.open(tmp_path, clock, state_digest=provider_state_digest) as journal:
        runtime = BrainRuntime(
            journal,
            clock,
            policy(),
            {P: replace(CLAUDE_SPEC, tree_sha256=TREE)},
            {(P, "forecaster"): old.MODEL},
            prompt_guard=looks_like_secret,
            charter_hash=None,
        )
        original = probe(clock)
        unchanged = journal.replay()
        runtime._check_prompt(original)  # Original valid constructor reaches the same guard.
        assert journal.replay() == unchanged
        copied = _in_prompt(text).encode("utf-8").decode("utf-8")
        request = BrainCallRequest.model_validate(
            {**original.request.model_dump(), field: copied}, strict=True
        )
        before = journal.replay()
        with pytest.raises(RuntimeRefusedError, match=r"^PROMPT_REFUSED$") as caught:
            runtime._check_prompt(
                replace(original, request=request)
            )  # Original checker; no delivery claim.
        assert caught.value.args == ("PROMPT_REFUSED",)
        added = journal.replay()[len(before) :]
        assert len(added) == 1
        record = added[0].record
        assert type(record) is SecurityEventRecord
        assert record.event is SecurityEventKind.SECRET_IN_PROMPT
        assert record.request_id == request.request_id
        assert text not in repr(record)
        assert not any(isinstance(entry.record, AiDispatchRecord) for entry in added)


def test_unpadded_canaries_use_original_key_parser_and_cookie_contracts() -> None:
    raw = bytes([255]) * 32
    with VaultKey(raw) as original:
        text = original.render_text()
        with VaultKey.parse(text) as parsed:
            assert parsed == original
            assert parsed.render_text() == text
    assert text in _NATIVE_CANARIES
    token = device_token_from_bytes(raw)
    assert parse_device_token(token) == token
    assert len(token) == 43
    assert "=" not in token
    assert set_cookie_header(token) in _NATIVE_CANARIES
