"""P17 FN2: the portal's pure pairing-code and device lifecycle policy.

Every control is a function of the module under test: it runs once on the real
``trader_domain.portal_devices`` and once on an executed copy of the real source with one fault,
and the faulty copy must turn it RED (lesson 81). A copy is written under the test's own
temporary directory and loaded through importlib. Every time is a fixed millisecond input and
every code or token is made from fixed test bytes; none of them is a real secret.
"""

import ast
import base64
import hashlib
import hmac
import importlib.util
import inspect
import sys
from collections.abc import Callable
from itertools import count
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest

from tests.conftest import PROJECT_ROOT
from trader_domain import portal_devices
from trader_domain.portal_devices import (
    DEFAULT_DEVICE_POLICY,
    DEVICE_COOKIE_NAME,
    DEVICE_TOKEN_CHARS,
    LOCKOUT_SCOPE,
    MAX_COOKIE_HEADER_CHARS,
    MAX_MS,
    PAIR_CODE_CHARS,
    UNVERIFIED_IOS_FALLBACK_COOKIE_NAME,
    CookieRefusal,
    DeviceCookieError,
    DevicePolicy,
    DeviceRecord,
    DeviceStatus,
    LockoutScope,
    PairingAttempt,
    PairingState,
    PairOutcome,
    admit_new_device,
    attempt,
    code_digest,
    device_cookie_from_header,
    device_status,
    device_token_from_bytes,
    issue_pairing,
    pair_code_from_bytes,
    parse_device_token,
    parse_pair_code,
    set_cookie_header,
    token_digest,
)

SOURCE_PATH = Path(portal_devices.__file__)
REAL = SOURCE_PATH.read_bytes().decode("utf-8")
Check = Callable[[ModuleType], None]
Mutant = Callable[..., ModuleType]

T0 = 1_800_000_000_000
"""A fixed instant (ms); no clock is read anywhere in these tests."""
DAY = 86_400_000
TTL = 600_000
LOCKOUT = 900_000
IDLE = 30 * DAY
MAX_LIFE = 180 * DAY
RFC4648_BASE32 = frozenset("ABCDEFGHIJKLMNOPQRSTUVWXYZ234567")
BASE64URL = frozenset("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_")

CODE_RAW = b"fooba"
CODE = "MZXW6YTB"
"""RFC 4648 section 10: BASE32("fooba") = "MZXW6YTB"."""
OTHER_CODE = "AAAAAAAA"
DIGEST = hashlib.sha256(CODE.encode("ascii")).hexdigest()
OTHER_DIGEST = hashlib.sha256(OTHER_CODE.encode("ascii")).hexdigest()
TOKEN_RAW = bytes(range(32))
CANARY_CODE_RAW = bytes([0xCE, 0x73, 0x9C, 0xE7, 0x39])
CANARY_CODE = "Z" * 8
"""Eight 5-bit groups 11001 (Z): letters no lower case hex digest can hold."""
CANARY_TOKEN_RAW = bytes([0xA5]) * 32
CANARY_TOKEN = "paWl" * 10 + "paU"
"""0xA5 repeated: the 6-bit groups 41, 26, 22, 37 (p, a, W, l); the last 16 bits give p, a, U."""

_serial = count()


@pytest.fixture
def mutant(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Mutant:
    """Load a copy of the real portal_devices text with each (old, new) applied exactly once."""

    def build(*changes: tuple[str, str]) -> ModuleType:
        source = REAL
        for old, new in changes:
            assert source.count(old) == 1, f"mutant anchor is not unique: {old!r}"
            source = source.replace(old, new)
        stem = f"p17_portal_devices_mutant_{next(_serial)}"
        path = tmp_path / f"{stem}.py"
        path.write_text(source, encoding="utf-8")
        name = f"trader_domain.{stem}"
        spec = importlib.util.spec_from_file_location(name, path)
        assert spec is not None
        assert spec.loader is not None
        module = importlib.util.module_from_spec(spec)
        monkeypatch.setitem(sys.modules, name, module)
        spec.loader.exec_module(module)
        return module

    return build


def _bites(check: Check, module: ModuleType) -> None:
    """The control fails on the faulty copy: an assertion, or pytest.raises seeing no refusal."""
    try:
        check(module)
    except (AssertionError, pytest.fail.Exception):
        return
    raise AssertionError(f"the mutant survived {check.__name__}")


def _issued(m: ModuleType, code: str = CODE, at: int = T0) -> Any:
    return m.issue_pairing(m.code_digest(code), at)


def _five_wrong(m: ModuleType, state: Any, start: int) -> Any:
    for step in range(5):
        result = m.attempt(state, OTHER_CODE, start + step)
        assert result.outcome is m.PairOutcome.WRONG
        state = result.state
    return state


# --- controls: each runs its subject on concrete inputs; FAULTS below turns each RED -------------


def check_lockout_holds(m: ModuleType) -> None:
    """The fifth wrong code starts a 900 s lockout that refuses even the right code."""
    state = _five_wrong(m, _issued(m), T0 + 1)
    assert state.lockout_until_ms == T0 + 5 + LOCKOUT
    assert state.failures == 0
    refused = m.attempt(state, CODE, T0 + 6)
    assert refused.outcome is m.PairOutcome.LOCKED_OUT
    assert refused.state == state
    assert refused.security_event


def check_lockout_lifts_at_boundary(m: ModuleType) -> None:
    """The lockout refuses up to its last millisecond and lifts exactly at its end."""
    locked = _five_wrong(m, _issued(m), T0 + 1)
    until = locked.lockout_until_ms
    before = m.issue_pairing(m.code_digest(CODE), until - 1, locked)
    assert m.attempt(before, CODE, until - 1).outcome is m.PairOutcome.LOCKED_OUT
    at_end = m.issue_pairing(m.code_digest(CODE), until, locked)
    assert m.attempt(at_end, CODE, until).outcome is m.PairOutcome.ACCEPTED


def check_single_use(m: ModuleType) -> None:
    """A code is consumed by its first acceptance; presenting it again is a replay."""
    first = m.attempt(_issued(m), CODE, T0 + 1)
    assert first.outcome is m.PairOutcome.ACCEPTED
    assert first.state.consumed
    again = m.attempt(first.state, CODE, T0 + 2)
    assert again.outcome is m.PairOutcome.REPLAYED
    assert again.state == first.state
    assert again.security_event


def check_same_site_strict(m: ModuleType) -> None:
    """The device cookie is exactly the FN2 form: __Host-, HttpOnly, Secure, Strict, Path=/."""
    token = m.device_token_from_bytes(TOKEN_RAW)
    expected = f"__Host-trader_dev={token}; HttpOnly; Secure; SameSite=Strict; Path=/"
    assert m.set_cookie_header(token) == expected


def check_constant_time_compare(m: ModuleType) -> None:
    """The digests (never the codes) go through hmac.compare_digest, once per judged code."""
    calls: list[tuple[str, str]] = []
    original = hmac.compare_digest

    def spy(left: str, right: str) -> bool:
        calls.append((left, right))
        return original(left, right)

    state = _issued(m)
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(m.hmac, "compare_digest", spy)
        right = m.attempt(state, CODE.lower(), T0 + 1)
        wrong = m.attempt(state, OTHER_CODE, T0 + 1)
    assert right.outcome is m.PairOutcome.ACCEPTED
    assert wrong.outcome is m.PairOutcome.WRONG
    assert calls == [(DIGEST, DIGEST), (OTHER_DIGEST, DIGEST)]


def check_idle_expiry(m: ModuleType) -> None:
    """A device unseen for 30 days is IDLE_EXPIRED from that exact millisecond."""
    record = m.DeviceRecord(m.token_digest(m.device_token_from_bytes(TOKEN_RAW)), T0, T0 + 10)
    assert m.device_status(record, T0 + 10 + IDLE - 1) is m.DeviceStatus.ACTIVE
    assert m.device_status(record, T0 + 10 + IDLE) is m.DeviceStatus.IDLE_EXPIRED


def check_max_life(m: ModuleType) -> None:
    """A device paired 180 days ago is MAX_EXPIRED from that exact millisecond, even if seen."""
    seen = T0 + MAX_LIFE - 1
    record = m.DeviceRecord(m.token_digest(m.device_token_from_bytes(TOKEN_RAW)), T0, seen)
    assert m.device_status(record, seen) is m.DeviceStatus.ACTIVE
    assert m.device_status(record, T0 + MAX_LIFE) is m.DeviceStatus.MAX_EXPIRED


def check_ttl_boundary(m: ModuleType) -> None:
    """A code is good up to its last millisecond and EXPIRED at issued_ms + 600 s."""
    assert m.attempt(_issued(m), CODE, T0 + TTL - 1).outcome is m.PairOutcome.ACCEPTED
    expired = m.attempt(_issued(m), CODE, T0 + TTL)
    assert expired.outcome is m.PairOutcome.EXPIRED
    assert expired.security_event


def check_device_cap(m: ModuleType) -> None:
    """The fourth device is admitted, the fifth is refused."""
    assert m.admit_new_device(3)
    assert not m.admit_new_device(4)


def check_non_ascii_refused(m: ModuleType) -> None:
    """A dotless i or a long s is refused although its upper case is an ASCII letter."""
    for text in ("MZXW6YT\u0131", "MZXW6YT\u017f"):
        with pytest.raises(ValueError, match=r"grammar"):
            m.parse_pair_code(text)


def check_duplicate_cookie_refused(m: ModuleType) -> None:
    """Two device cookies in one header (a tossed cookie beside the real one) are refused."""
    token = m.device_token_from_bytes(TOKEN_RAW)
    header = f"{m.DEVICE_COOKIE_NAME}={token}; {m.DEVICE_COOKIE_NAME}={token}"
    with pytest.raises(m.DeviceCookieError) as caught:
        m.device_cookie_from_header(header)
    assert caught.value.reason is m.CookieRefusal.DUPLICATE


def check_reissue_keeps_lockout(m: ModuleType) -> None:
    """GLOBAL scope: a code issued during the lockout is refused until the lockout ends."""
    locked = _five_wrong(m, _issued(m), T0 + 1)
    fresh = m.issue_pairing(m.code_digest(OTHER_CODE), T0 + 10, locked)
    assert fresh.lockout_until_ms == locked.lockout_until_ms
    assert m.attempt(fresh, OTHER_CODE, T0 + 11).outcome is m.PairOutcome.LOCKED_OUT


def check_reissue_keeps_failures(m: ModuleType) -> None:
    """GLOBAL scope: four failures on one code and one on the next start the lockout."""
    state = _issued(m)
    for step in range(4):
        state = m.attempt(state, OTHER_CODE, T0 + 1 + step).state
    assert state.failures == 4
    fresh = m.issue_pairing(m.code_digest(CODE), T0 + 10, state)
    assert fresh.failures == 4
    fifth = m.attempt(fresh, OTHER_CODE, T0 + 11)
    assert fifth.outcome is m.PairOutcome.WRONG
    assert fifth.state.lockout_until_ms == T0 + 11 + LOCKOUT


CHECKS: tuple[Check, ...] = (
    check_lockout_holds,
    check_lockout_lifts_at_boundary,
    check_single_use,
    check_same_site_strict,
    check_constant_time_compare,
    check_idle_expiry,
    check_max_life,
    check_ttl_boundary,
    check_device_cap,
    check_non_ascii_refused,
    check_duplicate_cookie_refused,
    check_reissue_keeps_lockout,
    check_reissue_keeps_failures,
)

FAULTS: tuple[tuple[str, Check, tuple[tuple[str, str], ...]], ...] = (
    (
        "lockout check removed",
        check_lockout_holds,
        (("if now_ms < state.lockout_until_ms:", "if now_ms < 0:"),),
    ),
    (
        "lockout never started",
        check_lockout_holds,
        (("lockout_until_ms=until", "lockout_until_ms=state.lockout_until_ms"),),
    ),
    (
        "lockout lifts one millisecond late",
        check_lockout_lifts_at_boundary,
        (("if now_ms < state.lockout_until_ms:", "if now_ms <= state.lockout_until_ms:"),),
    ),
    (
        "single use removed: the code is never consumed",
        check_single_use,
        (("consumed=True, failures=0", "consumed=False, failures=0"),),
    ),
    (
        "single use removed: the replay check is gone",
        check_single_use,
        (("if state.consumed:", "if state.consumed and False:"),),
    ),
    (
        "SameSite downgraded to Lax",
        check_same_site_strict,
        (('SameSite=Strict; Path=/"', 'SameSite=Lax; Path=/"'),),
    ),
    (
        "compare_digest replaced by ==",
        check_constant_time_compare,
        (
            (
                "hmac.compare_digest(_sha256_hex(canonical), stored_digest)",
                "_sha256_hex(canonical) == stored_digest",
            ),
        ),
    ),
    (
        "idle expiry ignored",
        check_idle_expiry,
        (("if idle >= checked.device_idle_ms:", "if False:"),),
    ),
    (
        "maximum life ignored",
        check_max_life,
        (("if now_ms - record.paired_ms >= checked.device_max_ms:", "if False:"),),
    ),
    (
        "TTL boundary one millisecond late",
        check_ttl_boundary,
        (("if age >= checked.pair_code_ttl_ms:", "if age > checked.pair_code_ttl_ms:"),),
    ),
    (
        "the fifth device admitted",
        check_device_cap,
        (("< checked.max_devices", "<= checked.max_devices"),),
    ),
    (
        "non-ASCII letters folded before the grammar",
        check_non_ascii_refused,
        (("_PAIR_CODE.fullmatch(text) is None", "_PAIR_CODE.fullmatch(text.upper()) is None"),),
    ),
    (
        "a duplicate device cookie taken",
        check_duplicate_cookie_refused,
        (("if len(values) > 1:", "if len(values) > len(values):"),),
    ),
    (
        "a new code lifts the lockout",
        check_reissue_keeps_lockout,
        (("lockout_until_ms=previous.lockout_until_ms", "lockout_until_ms=0"),),
    ),
    (
        "a new code forgives the failures",
        check_reissue_keeps_failures,
        (("failures=previous.failures", "failures=0"),),
    ),
)


@pytest.mark.parametrize("check", CHECKS, ids=lambda check: check.__name__)
def test_the_real_module_passes(check: Check) -> None:
    check(portal_devices)


def test_an_unchanged_copy_of_the_source_passes_every_check(mutant: Mutant) -> None:
    """The positive control of the mutant rig: a loaded copy with no fault is GREEN."""
    copy = mutant()
    assert copy is not portal_devices
    for check in CHECKS:
        check(copy)


@pytest.mark.parametrize(
    ("label", "check", "changes"), FAULTS, ids=[label for label, _, _ in FAULTS]
)
def test_a_fault_turns_its_control_red(
    mutant: Mutant, label: str, check: Check, changes: tuple[tuple[str, str], ...]
) -> None:
    assert label
    _bites(check, mutant(*changes))


def test_every_check_has_a_fault() -> None:
    assert {check for _, check, _ in FAULTS} == set(CHECKS)


# --- the pairing code -----------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("raw", "code"),
    [
        (CODE_RAW, CODE),
        (bytes(5), "AAAAAAAA"),
        (b"\xff" * 5, "77777777"),
        (CANARY_CODE_RAW, CANARY_CODE),
    ],
)
def test_a_pair_code_is_eight_rfc4648_base32_characters(raw: bytes, code: str) -> None:
    made = pair_code_from_bytes(raw)
    assert made == code
    assert len(made) == PAIR_CODE_CHARS == 8
    assert set(made) <= RFC4648_BASE32
    assert base64.b32decode(made) == raw
    assert parse_pair_code(made) == made


@pytest.mark.parametrize(
    "raw", [b"", bytes(4), bytes(6), bytearray(5), memoryview(bytes(5)), "AAAAA", None]
)
def test_a_pair_code_needs_exactly_five_bytes(raw: object) -> None:
    with pytest.raises(ValueError, match=r"exactly 5 bytes"):
        pair_code_from_bytes(raw)  # type: ignore[arg-type]


def test_lower_case_is_folded_to_upper_case_the_recorded_choice() -> None:
    """RFC 4648 section 6: base32 is case insensitive; the plan is silent, the module folds."""
    assert parse_pair_code("mzxw6ytb") == CODE
    assert parse_pair_code("MzXw6YtB") == CODE
    assert code_digest("mzxw6ytb") == code_digest(CODE) == DIGEST


@pytest.mark.parametrize(
    "text",
    [
        "",
        "MZXW6YT",
        "MZXW6YTBA",
        "MZXW6YT=",
        "MZXW-6YT",
        "MZX W6YT",
        " MZXW6YT",
        "MZXW6YT\n",
        "MZXW6YTB\n",
        "MZXW6YT0",
        "MZXW6YT1",
        "MZXW6YT8",
        "MZXW6YT9",
        "MZXW6YT\u0131",
        "MZXW6YT\u017f",
        "MZXW6YT\uff22",
        "MZXW6YT00e9",
    ],
)
def test_a_pair_code_outside_the_grammar_is_refused_never_repaired(text: str) -> None:
    with pytest.raises(ValueError, match=r"grammar"):
        parse_pair_code(text)
    with pytest.raises(ValueError, match=r"grammar"):
        code_digest(text)


def test_the_non_ascii_refusals_are_load_bearing() -> None:
    """Their upper case is a valid code, so only the ASCII grammar keeps them out."""
    assert "MZXW6YT\u0131".upper() == "MZXW6YTI"
    assert "MZXW6YT\u017f".upper() == "MZXW6YTS"


@pytest.mark.parametrize("value", [None, b"MZXW6YTB", 12345678, ["MZXW6YTB"]])
def test_a_pair_code_must_be_text(value: object) -> None:
    with pytest.raises(ValueError, match=r"grammar"):
        parse_pair_code(value)


def test_a_code_digest_is_the_sha256_hex_of_the_upper_case_code() -> None:
    assert code_digest(CODE) == DIGEST
    assert len(DIGEST) == 64
    assert set(DIGEST) <= set("0123456789abcdef")


# --- the pairing state ----------------------------------------------------------------------------


def test_a_new_endpoint_holds_the_digest_and_nothing_else() -> None:
    state = issue_pairing(DIGEST, T0)
    assert state == PairingState(DIGEST, T0)
    assert (state.consumed, state.failures, state.lockout_until_ms) == (False, 0, 0)


def test_the_right_code_is_accepted_once_and_raises_no_security_event() -> None:
    result = attempt(issue_pairing(DIGEST, T0), CODE, T0 + 1)
    assert result.outcome is PairOutcome.ACCEPTED
    assert not result.security_event
    assert result.state == PairingState(DIGEST, T0, consumed=True)


def test_acceptance_restarts_the_failure_count() -> None:
    state = issue_pairing(DIGEST, T0)
    for step in range(3):
        state = attempt(state, OTHER_CODE, T0 + 1 + step).state
    assert state.failures == 3
    accepted = attempt(state, CODE, T0 + 10)
    assert accepted.outcome is PairOutcome.ACCEPTED
    assert accepted.state.failures == 0


@pytest.mark.parametrize(
    "presented", [None, b"MZXW6YTB", "MZXW6YT", "MZXW6YTB ", "MZXW-6YTB", 0, CODE + CODE]
)
def test_a_malformed_presentation_is_a_counted_wrong_attempt(presented: object) -> None:
    result = attempt(issue_pairing(DIGEST, T0), presented, T0 + 1)
    assert result.outcome is PairOutcome.WRONG
    assert result.state.failures == 1
    assert result.security_event


def test_four_failures_do_not_lock_and_the_fifth_does() -> None:
    state = issue_pairing(DIGEST, T0)
    for step in range(1, 5):
        result = attempt(state, OTHER_CODE, T0 + step)
        assert result.outcome is PairOutcome.WRONG
        assert result.state.failures == step
        assert result.state.lockout_until_ms == 0
        state = result.state
    assert attempt(state, CODE, T0 + 5).outcome is PairOutcome.ACCEPTED
    fifth = attempt(state, OTHER_CODE, T0 + 5)
    assert fifth.outcome is PairOutcome.WRONG
    assert fifth.state.lockout_until_ms == T0 + 5 + LOCKOUT
    assert fifth.state.failures == 0


def test_the_lockout_holds_for_900_s_and_lifts_exactly_at_its_end() -> None:
    state = issue_pairing(DIGEST, T0)
    for step in range(1, 6):
        state = attempt(state, OTHER_CODE, T0 + step).state
    until = T0 + 5 + LOCKOUT
    assert state.lockout_until_ms == until
    for instant in (T0 + 6, T0 + 5 + TTL - 1, until - 1):
        refused = attempt(state, CODE, instant)
        assert refused.outcome is PairOutcome.LOCKED_OUT
        assert refused.state == state
    # At its end the lockout no longer answers, and the original code has expired by then.
    assert attempt(state, CODE, until).outcome is PairOutcome.EXPIRED
    renewed = issue_pairing(DIGEST, until, state)
    accepted = attempt(renewed, CODE, until)
    assert accepted.outcome is PairOutcome.ACCEPTED
    assert accepted.state.lockout_until_ms == until


def test_failures_after_a_lifted_lockout_count_from_zero() -> None:
    state = issue_pairing(DIGEST, T0)
    for step in range(1, 6):
        state = attempt(state, OTHER_CODE, T0 + step).state
    renewed = issue_pairing(DIGEST, state.lockout_until_ms, state)
    again = attempt(renewed, OTHER_CODE, renewed.issued_ms)
    assert again.outcome is PairOutcome.WRONG
    assert again.state.failures == 1
    assert again.state.lockout_until_ms == state.lockout_until_ms


def test_the_lockout_end_saturates_at_the_largest_instant() -> None:
    start = MAX_MS - 100
    state = issue_pairing(DIGEST, start)
    for step in range(1, 6):
        state = attempt(state, OTHER_CODE, start + step).state
    assert state.lockout_until_ms == MAX_MS


def test_the_lockout_scope_is_global_and_takes_no_client_identity() -> None:
    """The recorded choice: one count and one lockout for the whole pairing endpoint."""
    assert LOCKOUT_SCOPE is LockoutScope.GLOBAL
    assert list(LockoutScope) == [LockoutScope.GLOBAL]
    assert list(inspect.signature(attempt).parameters) == ["state", "presented", "now_ms", "policy"]
    assert list(inspect.signature(issue_pairing).parameters) == ["digest", "now_ms", "previous"]


def test_the_ttl_boundary_is_expired_and_the_millisecond_before_is_not() -> None:
    assert attempt(issue_pairing(DIGEST, T0), CODE, T0 + TTL - 1).outcome is PairOutcome.ACCEPTED
    expired = attempt(issue_pairing(DIGEST, T0), CODE, T0 + TTL)
    assert expired.outcome is PairOutcome.EXPIRED
    assert attempt(issue_pairing(DIGEST, T0), CODE, T0 + 2 * TTL).outcome is PairOutcome.EXPIRED


@pytest.mark.parametrize("presented", [CODE, OTHER_CODE, None])
def test_expired_locked_and_replayed_answers_count_nothing(presented: object) -> None:
    fresh = issue_pairing(DIGEST, T0)
    expired = attempt(fresh, presented, T0 + TTL)
    assert (expired.outcome, expired.state) == (PairOutcome.EXPIRED, fresh)
    consumed = attempt(fresh, CODE, T0 + 1).state
    replayed = attempt(consumed, presented, T0 + 2)
    assert (replayed.outcome, replayed.state) == (PairOutcome.REPLAYED, consumed)
    locked = PairingState(DIGEST, T0, lockout_until_ms=T0 + LOCKOUT)
    refused = attempt(locked, presented, T0 + 1)
    assert (refused.outcome, refused.state) == (PairOutcome.LOCKED_OUT, locked)


def test_the_lockout_is_judged_before_the_replay_and_the_expiry() -> None:
    consumed_and_locked = PairingState(DIGEST, T0, consumed=True, lockout_until_ms=T0 + LOCKOUT)
    assert attempt(consumed_and_locked, CODE, T0 + TTL).outcome is PairOutcome.LOCKED_OUT
    consumed = PairingState(DIGEST, T0, consumed=True)
    assert attempt(consumed, CODE, T0 + TTL).outcome is PairOutcome.REPLAYED


def test_every_answer_but_accepted_raises_a_security_event() -> None:
    fresh = issue_pairing(DIGEST, T0)
    consumed = attempt(fresh, CODE, T0 + 1).state
    answers = {
        PairOutcome.ACCEPTED: attempt(fresh, CODE, T0 + 1),
        PairOutcome.WRONG: attempt(fresh, OTHER_CODE, T0 + 1),
        PairOutcome.EXPIRED: attempt(fresh, CODE, T0 + TTL),
        PairOutcome.LOCKED_OUT: attempt(
            PairingState(DIGEST, T0, lockout_until_ms=T0 + 2), CODE, T0 + 1
        ),
        PairOutcome.REPLAYED: attempt(consumed, CODE, T0 + 2),
    }
    assert set(answers) == set(PairOutcome)
    for outcome, result in answers.items():
        assert result.outcome is outcome
        assert result.security_event is (outcome is not PairOutcome.ACCEPTED)


def test_a_custom_policy_sets_the_ttl_the_failures_and_the_lockout() -> None:
    policy = DevicePolicy(pair_code_ttl_ms=50, pair_max_failures=2, pair_lockout_ms=7)
    state = issue_pairing(DIGEST, T0)
    assert attempt(state, CODE, T0 + 50, policy).outcome is PairOutcome.EXPIRED
    first = attempt(state, OTHER_CODE, T0 + 1, policy)
    second = attempt(first.state, OTHER_CODE, T0 + 2, policy)
    assert second.state.lockout_until_ms == T0 + 2 + 7
    assert attempt(second.state, CODE, T0 + 8, policy).outcome is PairOutcome.LOCKED_OUT
    assert attempt(second.state, CODE, T0 + 9, policy).outcome is PairOutcome.ACCEPTED


@pytest.mark.parametrize("now_ms", [T0 - 1, -1, True, 1.5, None, MAX_MS + 1])
def test_an_attempt_refuses_an_instant_outside_its_domain(now_ms: object) -> None:
    with pytest.raises(ValueError, match=r"now_ms"):
        attempt(issue_pairing(DIGEST, T0), CODE, now_ms)  # type: ignore[arg-type]


def test_an_attempt_refuses_a_foreign_state_or_policy() -> None:
    record = DeviceRecord(DIGEST, T0, T0)
    with pytest.raises(ValueError, match=r"PairingState"):
        attempt(record, CODE, T0)  # type: ignore[arg-type]
    with pytest.raises(ValueError, match=r"DevicePolicy"):
        attempt(issue_pairing(DIGEST, T0), CODE, T0, object())  # type: ignore[arg-type]


def test_a_new_code_never_precedes_the_previous_one() -> None:
    previous = issue_pairing(DIGEST, T0)
    with pytest.raises(ValueError, match=r"precedes"):
        issue_pairing(OTHER_DIGEST, T0 - 1, previous)
    with pytest.raises(ValueError, match=r"PairingState"):
        issue_pairing(OTHER_DIGEST, T0, object())  # type: ignore[arg-type]
    assert issue_pairing(OTHER_DIGEST, T0, previous) == PairingState(OTHER_DIGEST, T0)


@pytest.mark.parametrize(
    "fields",
    [
        {"code_digest": DIGEST.upper()},
        {"code_digest": DIGEST[:-1]},
        {"code_digest": DIGEST + "0"},
        {"code_digest": CODE},
        {"code_digest": None},
        {"issued_ms": -1},
        {"issued_ms": True},
        {"issued_ms": MAX_MS + 1},
        {"consumed": 1},
        {"consumed": None},
        {"failures": -1},
        {"failures": False},
        {"lockout_until_ms": -1},
        {"lockout_until_ms": MAX_MS + 1},
    ],
)
def test_a_pairing_state_refuses_fields_outside_their_domain(fields: dict[str, object]) -> None:
    values: dict[str, Any] = {"code_digest": DIGEST, "issued_ms": T0, **fields}
    with pytest.raises(ValueError, match=r"must be"):
        PairingState(**values)


def test_an_attempt_record_holds_a_real_outcome_and_state() -> None:
    state = issue_pairing(DIGEST, T0)
    with pytest.raises(ValueError, match=r"PairOutcome"):
        PairingAttempt("ACCEPTED", state)  # type: ignore[arg-type]
    with pytest.raises(ValueError, match=r"PairingState"):
        PairingAttempt(PairOutcome.WRONG, None)  # type: ignore[arg-type]


# --- the device token and record ---------------------------------------------------------------


@pytest.mark.parametrize(
    ("raw", "token"),
    [
        (bytes(32), "A" * 43),
        (b"\xff" * 32, "_" * 42 + "8"),
        (CANARY_TOKEN_RAW, CANARY_TOKEN),
    ],
)
def test_a_device_token_is_256_bits_of_unpadded_base64url(raw: bytes, token: str) -> None:
    made = device_token_from_bytes(raw)
    assert made == token
    assert len(made) == DEVICE_TOKEN_CHARS == 43
    assert set(made) <= BASE64URL
    assert base64.urlsafe_b64decode(made + "=") == raw
    assert parse_device_token(made) == made


@pytest.mark.parametrize("raw", [bytes(31), bytes(33), b"", bytearray(32), "A" * 32, None])
def test_a_device_token_needs_exactly_32_bytes(raw: object) -> None:
    with pytest.raises(ValueError, match=r"exactly 32 bytes"):
        device_token_from_bytes(raw)  # type: ignore[arg-type]


def _token_variants() -> list[object]:
    token = device_token_from_bytes(TOKEN_RAW)
    return [
        token[:-1],
        token + "A",
        token + "=",
        token[:-1] + "+",
        token[:-1] + "/",
        " " + token[1:],
        token[:-1] + "\u00e9",
        token.encode("ascii"),
        None,
    ]


@pytest.mark.parametrize("text", _token_variants())
def test_a_device_token_outside_its_grammar_is_refused(text: object) -> None:
    with pytest.raises(ValueError, match=r"grammar"):
        parse_device_token(text)


def test_a_device_token_with_nonzero_padding_bits_is_refused() -> None:
    """The last character carries 2 unused bits; only the canonical (zero) form is accepted."""
    assert CANARY_TOKEN.endswith("U")
    other = CANARY_TOKEN[:-1] + "V"
    assert base64.urlsafe_b64decode(other + "=") == CANARY_TOKEN_RAW
    with pytest.raises(ValueError, match=r"canonical"):
        parse_device_token(other)


def test_a_token_digest_is_the_sha256_hex_of_the_token_text() -> None:
    token = device_token_from_bytes(TOKEN_RAW)
    assert token_digest(token) == hashlib.sha256(token.encode("ascii")).hexdigest()
    with pytest.raises(ValueError, match=r"grammar"):
        token_digest(token + "=")


def _record(paired_ms: int = T0, last_seen_ms: int = T0, *, revoked: bool = False) -> DeviceRecord:
    return DeviceRecord(
        token_digest(device_token_from_bytes(TOKEN_RAW)), paired_ms, last_seen_ms, revoked=revoked
    )


def test_a_device_goes_idle_after_30_days_unseen() -> None:
    record = _record(T0, T0 + DAY)
    assert device_status(record, T0 + DAY) is DeviceStatus.ACTIVE
    assert device_status(record, T0 + DAY + IDLE - 1) is DeviceStatus.ACTIVE
    assert device_status(record, T0 + DAY + IDLE) is DeviceStatus.IDLE_EXPIRED


def test_a_device_ends_180_days_after_pairing_even_when_seen() -> None:
    record = _record(T0, T0 + MAX_LIFE - 1)
    assert device_status(record, T0 + MAX_LIFE - 1) is DeviceStatus.ACTIVE
    assert device_status(record, T0 + MAX_LIFE) is DeviceStatus.MAX_EXPIRED
    stale = _record(T0, T0)
    assert device_status(stale, T0 + MAX_LIFE) is DeviceStatus.MAX_EXPIRED


def test_a_revoked_device_is_revoked_whatever_its_age() -> None:
    for now_ms in (T0, T0 + IDLE, T0 + MAX_LIFE):
        assert device_status(_record(revoked=True), now_ms) is DeviceStatus.REVOKED


def test_a_device_status_refuses_an_instant_before_the_last_sighting() -> None:
    with pytest.raises(ValueError, match=r"precedes"):
        device_status(_record(T0, T0 + 5), T0 + 4)
    with pytest.raises(ValueError, match=r"DeviceRecord"):
        device_status(issue_pairing(DIGEST, T0), T0)  # type: ignore[arg-type]
    with pytest.raises(ValueError, match=r"DevicePolicy"):
        device_status(_record(), T0, object())  # type: ignore[arg-type]


@pytest.mark.parametrize(
    "fields",
    [
        {"token_digest": DIGEST.upper()},
        {"token_digest": "0" * 63},
        {"paired_ms": -1},
        {"paired_ms": True},
        {"last_seen_ms": T0 - 1},
        {"last_seen_ms": None},
        {"revoked": 0},
    ],
)
def test_a_device_record_refuses_fields_outside_their_domain(fields: dict[str, object]) -> None:
    values: dict[str, Any] = {
        "token_digest": DIGEST,
        "paired_ms": T0,
        "last_seen_ms": T0,
        **fields,
    }
    with pytest.raises(ValueError, match=r"must be|precedes"):
        DeviceRecord(**values)


@pytest.mark.parametrize(("active", "admitted"), [(0, True), (3, True), (4, False), (9, False)])
def test_a_new_device_is_refused_at_four_and_nothing_is_evicted(
    active: int, admitted: bool
) -> None:
    assert admit_new_device(active) is admitted


@pytest.mark.parametrize("active", [-1, True, 1.0, None])
def test_the_active_count_is_a_native_natural_number(active: object) -> None:
    with pytest.raises(ValueError, match=r"active_count"):
        admit_new_device(active)  # type: ignore[arg-type]


# --- the policy -----------------------------------------------------------------------------------


def test_the_default_policy_holds_the_plan_values_in_milliseconds() -> None:
    plan = DevicePolicy(
        pair_code_ttl_ms=600 * 1_000,
        pair_max_failures=5,
        pair_lockout_ms=900 * 1_000,
        device_idle_ms=30 * DAY,
        device_max_ms=180 * DAY,
        max_devices=4,
    )
    assert plan == DEFAULT_DEVICE_POLICY


@pytest.mark.parametrize(
    "fields",
    [
        {"pair_code_ttl_ms": 0},
        {"pair_code_ttl_ms": True},
        {"pair_lockout_ms": -1},
        {"pair_lockout_ms": 1.5},
        {"device_idle_ms": 0},
        {"device_max_ms": MAX_MS + 1},
        {"pair_max_failures": 0},
        {"pair_max_failures": 2**31},
        {"max_devices": 0},
        {"max_devices": None},
    ],
)
def test_a_policy_refuses_values_outside_their_domain(fields: dict[str, Any]) -> None:
    with pytest.raises(ValueError, match=r"must be a native integer"):
        DevicePolicy(**fields)


def test_a_policy_never_idles_a_device_beyond_its_maximum_life() -> None:
    with pytest.raises(ValueError, match=r"device_idle_ms"):
        DevicePolicy(device_idle_ms=MAX_LIFE + 1)
    assert DevicePolicy(device_idle_ms=MAX_LIFE).device_idle_ms == MAX_LIFE


# --- the device cookie -------------------------------------------------------------------------


def test_the_set_cookie_header_is_exactly_the_plan_form_without_max_age() -> None:
    token = device_token_from_bytes(TOKEN_RAW)
    header = set_cookie_header(token)
    assert header == f"__Host-trader_dev={token}; HttpOnly; Secure; SameSite=Strict; Path=/"
    assert "Max-Age" not in header
    assert "Expires" not in header
    assert "Domain" not in header
    with pytest.raises(ValueError, match=r"grammar"):
        set_cookie_header(token + "=")


def test_the_unverified_ios_fallback_is_named_and_never_selected() -> None:
    token = device_token_from_bytes(TOKEN_RAW)
    assert DEVICE_COOKIE_NAME == "__Host-trader_dev"
    assert DEVICE_COOKIE_NAME == "__Host-" + UNVERIFIED_IOS_FALLBACK_COOKIE_NAME
    assert set_cookie_header(token).startswith(DEVICE_COOKIE_NAME + "=")
    with pytest.raises(DeviceCookieError) as caught:
        device_cookie_from_header(f"{UNVERIFIED_IOS_FALLBACK_COOKIE_NAME}={token}")
    assert caught.value.reason is CookieRefusal.MISSING


def _safebox_cookie_names() -> dict[str, str]:
    """The safe-box cookie names, read from the real safe-box page module (never imported)."""
    path = PROJECT_ROOT / "src" / "trader_safebox" / "approve" / "web.py"
    tree = ast.parse(path.read_text(encoding="utf-8"))
    return {
        node.target.id: node.value.value
        for node in tree.body
        if isinstance(node, ast.AnnAssign)
        and isinstance(node.target, ast.Name)
        and node.target.id in {"DEVICE_COOKIE", "PRE_COOKIE"}
        and isinstance(node.value, ast.Constant)
        and isinstance(node.value.value, str)
    }


def test_the_device_cookie_name_differs_from_the_safe_box_cookies() -> None:
    """si-design PLAN 4.8: cookies are not isolated by port, so the names must never meet."""
    names = _safebox_cookie_names()
    assert names == {"DEVICE_COOKIE": "__Host-sb_device", "PRE_COOKIE": "__Host-sb_pre"}
    for name in names.values():
        assert name != DEVICE_COOKIE_NAME
        assert name.removeprefix("__Host-") != UNVERIFIED_IOS_FALLBACK_COOKIE_NAME


def _headers_with_one_device_cookie() -> list[str]:
    token = device_token_from_bytes(TOKEN_RAW)
    pair = f"{DEVICE_COOKIE_NAME}={token}"
    return [
        pair,
        f"theme=light; {pair}; lang=ar",
        f"{pair};lang=ar",
        f'{pair}; quoted="x"',
        f"a=; {pair}",
        f"  {pair}  ",
        f"trader_dev={token}; {pair}",
    ]


@pytest.mark.parametrize("header", _headers_with_one_device_cookie())
def test_the_one_device_cookie_is_read_from_the_header(header: str) -> None:
    assert device_cookie_from_header(header) == device_token_from_bytes(TOKEN_RAW)


def _refused_headers() -> list[tuple[object, CookieRefusal]]:
    token = device_token_from_bytes(TOKEN_RAW)
    other = device_token_from_bytes(bytes(32))
    pair = f"{DEVICE_COOKIE_NAME}={token}"
    return [
        ("theme=light", CookieRefusal.MISSING),
        (f"__host-trader_dev={token}", CookieRefusal.MISSING),
        (f"{DEVICE_COOKIE_NAME}x={token}", CookieRefusal.MISSING),
        (f"{pair}; {pair}", CookieRefusal.DUPLICATE),
        (f"{pair}; {DEVICE_COOKIE_NAME}={other}", CookieRefusal.DUPLICATE),
        ("", CookieRefusal.MALFORMED),
        (f"{pair};", CookieRefusal.MALFORMED),
        (f"{pair}; ; a=b", CookieRefusal.MALFORMED),
        (DEVICE_COOKIE_NAME, CookieRefusal.MALFORMED),
        (f"{pair}\r\nX: y", CookieRefusal.MALFORMED),
        (f"{pair}; bad name=1", CookieRefusal.MALFORMED),
        (f"{pair}=", CookieRefusal.MALFORMED),
        (f'{DEVICE_COOKIE_NAME}="{token}"', CookieRefusal.MALFORMED),
        (f"{DEVICE_COOKIE_NAME}= {token}", CookieRefusal.MALFORMED),
        (pair[:-1], CookieRefusal.MALFORMED),
        (pair + "\u00e9", CookieRefusal.MALFORMED),
        (f"{pair}; " + "a=" + "b" * MAX_COOKIE_HEADER_CHARS, CookieRefusal.MALFORMED),
        (pair.encode("ascii"), CookieRefusal.MALFORMED),
        (None, CookieRefusal.MALFORMED),
    ]


@pytest.mark.parametrize(("header", "reason"), _refused_headers())
def test_a_missing_repeated_or_malformed_device_cookie_is_refused(
    header: object, reason: CookieRefusal
) -> None:
    with pytest.raises(DeviceCookieError) as caught:
        device_cookie_from_header(header)
    assert caught.value.reason is reason
    assert isinstance(caught.value, ValueError)
    assert device_token_from_bytes(TOKEN_RAW) not in str(caught.value)


def test_a_header_at_the_size_bound_is_read() -> None:
    pair = f"{DEVICE_COOKIE_NAME}={device_token_from_bytes(TOKEN_RAW)}"
    filler = "a=" + "b" * (MAX_COOKIE_HEADER_CHARS - len(pair) - 4)
    header = f"{pair}; {filler}"
    assert len(header) == MAX_COOKIE_HEADER_CHARS
    assert device_cookie_from_header(header) == device_token_from_bytes(TOKEN_RAW)


# --- no raw code or token in any text ------------------------------------------------------------


def _error_texts(code: str, token: str) -> list[str]:
    """The str and repr of every refusal that was handed the canary code or token."""
    pair = f"{DEVICE_COOKIE_NAME}={token}"
    texts: list[str] = []
    calls: list[Callable[[], object]] = [
        lambda: parse_pair_code(code + "A"),
        lambda: parse_pair_code(code[:-1] + "1"),
        lambda: parse_device_token(token + "="),
        lambda: parse_device_token(token[:-1] + "V"),
        lambda: set_cookie_header(token + "A"),
        lambda: device_cookie_from_header(f"{pair}; {pair}"),
        lambda: device_cookie_from_header(f"{pair}x"),
        lambda: device_cookie_from_header(f"{pair};"),
    ]
    for call in calls:
        with pytest.raises(ValueError, match=r"grammar|canonical|refused") as caught:
            call()
        texts.extend((str(caught.value), repr(caught.value)))
    return texts


def test_no_repr_str_or_error_text_holds_a_raw_code_or_token() -> None:
    code = pair_code_from_bytes(CANARY_CODE_RAW)
    token = device_token_from_bytes(CANARY_TOKEN_RAW)
    assert (code, token) == (CANARY_CODE, CANARY_TOKEN)
    state = issue_pairing(code_digest(code), T0)
    accepted = attempt(state, code.lower(), T0 + 1)
    objects: list[object] = [
        state,
        accepted,
        accepted.state,
        attempt(accepted.state, code, T0 + 2),
        attempt(state, OTHER_CODE, T0 + 1),
        attempt(state, code, T0 + TTL),
        DeviceRecord(token_digest(token), T0, T0),
        DEFAULT_DEVICE_POLICY,
        PairOutcome.ACCEPTED,
        DeviceStatus.ACTIVE,
    ]
    texts = [text for item in objects for text in (repr(item), str(item))]
    texts += _error_texts(code, token)
    for text in texts:
        for secret in (code, code.lower(), token):
            assert secret not in text, text
    assert code_digest(code) in repr(state)
    assert token_digest(token) in repr(objects[6])


def test_portal_devices_pins_its_subject_constants() -> None:
    assert DeviceStatus.ACTIVE.value == "ACTIVE"
    assert LockoutScope.GLOBAL.value == "GLOBAL"
    assert LOCKOUT_SCOPE == "GLOBAL"
    assert MAX_COOKIE_HEADER_CHARS == 8192
    assert MAX_MS == 9223372036854775807
    assert PairOutcome.ACCEPTED.value == "ACCEPTED"
    assert PairOutcome.EXPIRED.value == "EXPIRED"
    assert PairOutcome.LOCKED_OUT.value == "LOCKED_OUT"
    assert PairOutcome.REPLAYED.value == "REPLAYED"
    assert PairOutcome.WRONG.value == "WRONG"
    assert UNVERIFIED_IOS_FALLBACK_COOKIE_NAME == "trader_dev"
