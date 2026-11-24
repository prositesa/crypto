"""Actual owned Linux hash-CSRF mechanics DATA; no native HTTP/UID1002 acceptance."""

from __future__ import annotations

import json
import sys
from contextlib import contextmanager
from typing import TYPE_CHECKING

import pytest

from tests.unit.dash import test_devices as native
from tests.unit.domain.test_portal_http_prelude import facts
from trader_dash.devices import DeviceCustody
from trader_dash.security import (
    CSRF_PATH,
    PAIR_PATH,
    AdmissionReason,
    AdmissionRefusedError,
    PortalSecurity,
)
from trader_domain import portal_security as original
from trader_domain.clock import NS_PER_MS, ManualClock
from trader_domain.portal_devices import token_digest
from trader_domain.portal_http_prelude import WriteMethod
from trader_domain.portal_security import RequestRefusal

if TYPE_CHECKING:
    from collections.abc import Iterator
    from pathlib import Path
    from types import FrameType

pytestmark = pytest.mark.skipif(sys.platform != "linux", reason="actual ordinary-owned Linux DATA")


@contextmanager
def owners(
    tmp_path: Path,
) -> Iterator[tuple[DeviceCustody, PortalSecurity, ManualClock, native.RandomData]]:
    root = tmp_path / "native-custody-DATA"
    root.mkdir(mode=native.PRIVATE_DIRECTORY)
    root.chmod(native.PRIVATE_DIRECTORY)
    clock = ManualClock(native.START_MS * NS_PER_MS)
    entropy = native.RandomData()
    with DeviceCustody.create_owned(root, clock, random_bytes=entropy) as custody:
        yield custody, PortalSecurity(custody), clock, entropy


def paired(custody: DeviceCustody, security: PortalSecurity) -> tuple[str, str, str]:
    issued = custody.issue_pairing()  # Existing operator fixture DATA, not HTTP authority.
    response = security.initial_pair(facts(), PAIR_PATH, json.dumps({"code": issued.code}).encode())
    assert response.set_cookie is not None
    cookie = response.set_cookie.split(";", 1)[0]
    token = cookie.split("=", 1)[1]
    assert "Cache-Control" in dict(response.headers)
    assert dict(response.headers)["Cache-Control"] == "no-store"
    assert response.csrf not in repr(response)
    assert token not in repr(response)
    return cookie, response.csrf, token


def test_actual_pair_hash_and_ordinary_write_scope_without_persistent_seen(tmp_path: Path) -> None:
    with owners(tmp_path) as (custody, security, _clock, _entropy):
        cookie, csrf, token = paired(custody, security)
        root = tmp_path / "native-custody-DATA"
        before = native._dc_files(root)
        with security.paired_write(facts(csrf=csrf), cookie, WriteMethod.POST) as grant:
            assert grant is None
        assert native._dc_files(root) == before
        raw = (root / "devices.json").read_bytes()
        assert token.encode() not in raw
        assert csrf.encode() not in raw
        assert security.events() == ()


@pytest.mark.parametrize(
    ("csrf", "cookie", "code"),
    [
        (None, None, original.RequestRefusal.CSRF_MISSING),
        ("bad-DATA", None, original.RequestRefusal.CSRF_UNPAIRED),
        ("bad-DATA", "malformed-DATA", original.RequestRefusal.CSRF_UNPAIRED),
        ("bad-DATA", "REAL", original.RequestRefusal.CSRF_MISMATCH),
    ],
)
def test_missing_unpaired_and_real_hash_mismatch_preserve_first_refusal(
    tmp_path: Path,
    csrf: str | None,
    cookie: str | None,
    code: original.RequestRefusal,
) -> None:
    with owners(tmp_path) as (custody, security, _clock, _entropy):
        real_cookie, real_csrf, token = paired(custody, security)
        before = native._dc_files(tmp_path / "native-custody-DATA")
        selected = real_cookie if cookie == "REAL" else cookie
        with (
            pytest.raises(AdmissionRefusedError) as refused,
            security.paired_write(facts(csrf=csrf), selected, WriteMethod.POST),
        ):
            pytest.fail("rejected write body ran")
        assert refused.value.event.code is code
        assert len(security.events()) == 1
        assert native._dc_files(tmp_path / "native-custody-DATA") == before
        assert real_csrf not in repr(refused.value)
        assert token not in repr(refused.value)


@pytest.mark.parametrize(
    ("field", "value", "code"),
    [
        ("host", "wrong-DATA", original.RequestRefusal.HOST),
        ("method", "PUT", original.RequestRefusal.METHOD),
        ("origin", None, original.RequestRefusal.ORIGIN),
        ("content_type", "text/plain", original.RequestRefusal.MEDIA_TYPE),
    ],
)
def test_metadata_refuses_before_pair_state_or_entropy_changes(
    tmp_path: Path,
    field: str,
    value: object,
    code: original.RequestRefusal,
) -> None:
    with owners(tmp_path) as (custody, security, _clock, entropy):
        issued = custody.issue_pairing()
        before = native._dc_files(tmp_path / "native-custody-DATA"), entropy.counter
        with pytest.raises(AdmissionRefusedError) as refused:
            security.initial_pair(
                facts(**{field: value}), PAIR_PATH, json.dumps({"code": issued.code}).encode()
            )
        after = native._dc_files(tmp_path / "native-custody-DATA"), entropy.counter
        assert before == after
        assert refused.value.event.code is code
        assert len(security.events()) == 1


def test_rotation_requires_old_hash_and_keeps_current_browser_token(tmp_path: Path) -> None:
    with owners(tmp_path) as (custody, security, _clock, entropy):
        cookie, old_csrf, token = paired(custody, security)
        before = custody.revision(), entropy.counter
        response = security.rotate_csrf(facts(csrf=old_csrf), CSRF_PATH, cookie, b"{}")
        assert response.set_cookie is None
        assert custody.revision() == before[0] + 1
        assert entropy.counter == before[1] + 1
        assert custody.lookup(token) is not None
        assert custody.check_csrf(token, response.csrf)
        assert len(custody.records()) == 1
        assert response.csrf != old_csrf
        assert dict(response.headers)["Cache-Control"] == "no-store"
        with (
            pytest.raises(AdmissionRefusedError) as refused,
            security.paired_write(facts(csrf=old_csrf), cookie, WriteMethod.POST),
        ):
            pytest.fail("old raw hash was admitted")
        assert refused.value.event.code is original.RequestRefusal.CSRF_MISMATCH
        with security.paired_write(facts(csrf=response.csrf), cookie, WriteMethod.POST):
            pass


def test_restart_accepts_existing_browser_raw_without_rotation_or_activity_write(
    tmp_path: Path,
) -> None:
    with owners(tmp_path) as (custody, security, clock, entropy):
        cookie, csrf, _token = paired(custody, security)
        root = tmp_path / "native-custody-DATA"
        custody.close()
        with DeviceCustody.open_owned(root, clock, random_bytes=entropy) as restored:
            current = PortalSecurity(restored)
            before = native._dc_files(root)
            with current.paired_write(facts(csrf=csrf), cookie, WriteMethod.POST):
                pass
            assert native._dc_files(root) == before
            assert current.events() == ()


def test_revocation_inside_actual_scope_is_rechecked_before_private_completion(
    tmp_path: Path,
) -> None:
    with owners(tmp_path) as (custody, security, _clock, _entropy):
        cookie, csrf, token = paired(custody, security)
        with (
            pytest.raises(AdmissionRefusedError) as refused,
            security.paired_write(facts(csrf=csrf), cookie, WriteMethod.POST),
        ):
            assert custody.revoke(token_digest(token))
        assert custody.lookup(token) is None
        assert refused.value.event.code is original.RequestRefusal.CSRF_UNPAIRED
        assert len(security.events()) == 1


def test_source_definition_replacement_is_refused_before_foreign_call(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with owners(tmp_path) as (custody, security, _clock, _entropy):
        cookie, csrf, _token = paired(custody, security)
        original_lookup = DeviceCustody.lookup
        calls: list[str] = []

        def substituted(owner: DeviceCustody, token: str) -> object:
            calls.append("SUBSTITUTED_DATA")
            return original_lookup(owner, token)

        before = native._dc_files(tmp_path / "native-custody-DATA")
        with monkeypatch.context() as changed:
            changed.setattr(DeviceCustody, "lookup", substituted)
            with (
                pytest.raises(AdmissionRefusedError) as refused,
                security.paired_write(facts(csrf=csrf), cookie, WriteMethod.POST),
            ):
                pytest.fail("source-changed scope ran")
        with security.paired_write(facts(csrf=csrf), cookie, WriteMethod.POST):
            pass
        assert refused.value.event.code is AdmissionReason.OWNER_HELD
        assert calls == []
        assert native._dc_files(tmp_path / "native-custody-DATA") == before


@pytest.mark.parametrize("presented", [None, 3, 1.25, "wrong-DATA", []])
def test_malformed_bounded_code_values_reach_original_global_attempt_counter(
    tmp_path: Path,
    presented: object,
) -> None:
    with owners(tmp_path) as (custody, security, _clock, _entropy):
        custody.issue_pairing()
        before = native._dc_files(tmp_path / "native-custody-DATA")
        with pytest.raises(AdmissionRefusedError) as refused:
            security.initial_pair(facts(), PAIR_PATH, json.dumps({"code": presented}).encode())
        after = native._dc_files(tmp_path / "native-custody-DATA")
        assert before != after
        assert refused.value.event.code is AdmissionReason.PAIR_WRONG
        assert len(security.events()) == 1


def test_http_failures_keep_original_global_lockout_across_code_reissue(tmp_path: Path) -> None:
    with owners(tmp_path) as (custody, security, clock, _entropy):
        custody.issue_pairing()
        for _ in range(5):
            with pytest.raises(AdmissionRefusedError) as wrong:
                security.initial_pair(facts(), PAIR_PATH, b'{"code":"wrong-DATA"}')
            assert wrong.value.event.code is AdmissionReason.PAIR_WRONG
        fresh = custody.issue_pairing()
        with pytest.raises(AdmissionRefusedError) as locked:
            security.initial_pair(facts(), PAIR_PATH, json.dumps({"code": fresh.code}).encode())
        assert locked.value.event.code is AdmissionReason.PAIR_LOCKED_OUT
        assert custody.records() == ()
        assert len(security.events()) == 6
        clock.advance_ns(900_000 * NS_PER_MS)
        cookie, csrf, token = paired(custody, security)
        with security.paired_write(facts(csrf=csrf), cookie, WriteMethod.POST):
            assert custody.lookup(token) is not None
        assert len(security.events()) == 6


@pytest.mark.parametrize("consumed", [False, True])
def test_pair_expiry_and_replay_remain_original_one_use_policy(
    tmp_path: Path, consumed: bool
) -> None:
    with owners(tmp_path) as (custody, security, clock, _entropy):
        issued = custody.issue_pairing()
        body = json.dumps({"code": issued.code}).encode()
        if consumed:
            reply = security.initial_pair(facts(), PAIR_PATH, body)
            assert reply.set_cookie is not None
            expected = AdmissionReason.PAIR_REPLAYED
        else:
            clock.advance_ns(600_000 * NS_PER_MS)
            expected = AdmissionReason.PAIR_EXPIRED
        with pytest.raises(AdmissionRefusedError) as refused:
            security.initial_pair(facts(), PAIR_PATH, body)
        assert refused.value.event.code is expected
        assert len(security.events()) == 1
        assert issued.code not in repr(refused.value)


@pytest.mark.parametrize(
    ("route", "method", "body", "expected"),
    [
        (CSRF_PATH, "GET", b"{}", original.RequestRefusal.METHOD),
        (CSRF_PATH, "PUT", b"{}", original.RequestRefusal.METHOD),
        (PAIR_PATH, "POST", b"{}", AdmissionReason.ROUTE),
        ("/api/v1/accounts/activate", "POST", b"{}", AdmissionReason.ROUTE),
        (CSRF_PATH, "POST", b'{"code":"private-DATA"}', original.RequestRefusal.MALFORMED),
        (CSRF_PATH, "POST", b'{"unused":1}', original.RequestRefusal.MALFORMED),
        (CSRF_PATH, "POST", b'{"a":1,"a":2}', original.RequestRefusal.MALFORMED),
        (CSRF_PATH, "POST", b"", original.RequestRefusal.MALFORMED),
    ],
)
def test_rotation_has_no_general_write_route_or_body_exemption(
    tmp_path: Path,
    route: str,
    method: str,
    body: bytes,
    expected: original.RequestRefusal | AdmissionReason,
) -> None:
    with owners(tmp_path) as (custody, security, _clock, entropy):
        cookie, csrf, token = paired(custody, security)
        before = native._dc_files(tmp_path / "native-custody-DATA"), entropy.counter
        with pytest.raises(AdmissionRefusedError) as refused:
            security.rotate_csrf(facts(method=method, csrf=csrf), route, cookie, body)
        assert refused.value.event.code is expected
        assert len(security.events()) == 1
        assert (native._dc_files(tmp_path / "native-custody-DATA"), entropy.counter) == before
        assert custody.check_csrf(token, csrf)


@pytest.mark.parametrize(
    "body",
    [
        b"{}",
        b'{"code":"private-DATA","extra":1}',
        b'{"code":"x","code":"y"}',
        b'{"code":NaN}',
        b"[]",
        b"\xff",
        b" " * 1025,
    ],
)
def test_invalid_pair_envelope_never_reaches_original_attempt_state(
    tmp_path: Path, body: bytes
) -> None:
    with owners(tmp_path) as (custody, security, _clock, entropy):
        custody.issue_pairing()
        before = native._dc_files(tmp_path / "native-custody-DATA"), entropy.counter
        with pytest.raises(AdmissionRefusedError) as refused:
            security.initial_pair(facts(), PAIR_PATH, body)
        assert refused.value.event.code is original.RequestRefusal.MALFORMED
        assert len(security.events()) == 1
        assert (native._dc_files(tmp_path / "native-custody-DATA"), entropy.counter) == before


@pytest.mark.parametrize("inactive", ["expired", "revoked"])
def test_rotation_and_ordinary_write_reject_actual_inactive_device(
    tmp_path: Path,
    inactive: str,
) -> None:
    with owners(tmp_path) as (custody, security, clock, entropy):
        cookie, csrf, token = paired(custody, security)
        if inactive == "revoked":
            assert custody.revoke(token_digest(token))
        else:
            clock.advance_ns(30 * 86_400_000 * NS_PER_MS)
        before = native._dc_files(tmp_path / "native-custody-DATA"), entropy.counter
        with pytest.raises(AdmissionRefusedError) as rotation:
            security.rotate_csrf(facts(csrf=csrf), CSRF_PATH, cookie, b"{}")
        with (
            pytest.raises(AdmissionRefusedError) as ordinary,
            security.paired_write(facts(csrf=csrf), cookie, WriteMethod.POST),
        ):
            pytest.fail("inactive device effect ran")
        assert rotation.value.event.code is original.RequestRefusal.CSRF_UNPAIRED
        assert ordinary.value.event.code is original.RequestRefusal.CSRF_UNPAIRED
        assert len(security.events()) == 2
        assert (native._dc_files(tmp_path / "native-custody-DATA"), entropy.counter) == before


def test_revoke_is_protected_and_only_original_target_is_committed(tmp_path: Path) -> None:
    with owners(tmp_path) as (custody, security, _clock, _entropy):
        cookie, csrf, token = paired(custody, security)
        _other_cookie, _other_csrf, other_token = paired(custody, security)
        digest = token_digest(other_token)
        with pytest.raises(AdmissionRefusedError) as refused:
            security.revoke_device(facts(), cookie, WriteMethod.POST, digest)
        assert refused.value.event.code is original.RequestRefusal.CSRF_MISSING
        assert custody.lookup(other_token) is not None
        assert security.revoke_device(facts(csrf=csrf), cookie, WriteMethod.POST, digest)
        assert custody.lookup(other_token) is None
        assert custody.lookup(token) is not None
        assert len(security.events()) == 1


def test_self_revoke_commits_and_refuses_stale_completion_without_replay(tmp_path: Path) -> None:
    with owners(tmp_path) as (custody, security, _clock, _entropy):
        cookie, csrf, token = paired(custody, security)
        with pytest.raises(AdmissionRefusedError) as refused:
            security.revoke_device(facts(csrf=csrf), cookie, WriteMethod.POST, token_digest(token))
        assert custody.lookup(token) is None
        assert refused.value.event.code is original.RequestRefusal.CSRF_UNPAIRED
        assert len(security.events()) == 1
        assert not custody.revoke(token_digest(token))


@pytest.mark.parametrize("source_changed", [False, True])
def test_unknown_effect_primary_is_preserved_after_currentness_refusal(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    source_changed: bool,
) -> None:
    with owners(tmp_path) as (custody, security, _clock, _entropy):
        cookie, csrf, token = paired(custody, security)
        primary = RuntimeError("ORIGINAL_EFFECT_DATA")
        calls: list[str] = []

        def substituted(_owner: DeviceCustody, supplied: str) -> object:
            calls.append(supplied)
            return None

        with monkeypatch.context() as changed:

            def effect() -> None:
                with security.paired_write(facts(csrf=csrf), cookie, WriteMethod.POST):
                    if source_changed:
                        changed.setattr(DeviceCustody, "lookup", substituted)
                    else:
                        assert custody.revoke(token_digest(token))
                    raise primary

            with pytest.raises(RuntimeError) as captured:
                effect()
        assert captured.value is primary
        assert calls == []
        assert len(security.events()) == 1
        if source_changed:
            assert security.events()[0].code is AdmissionReason.OWNER_HELD
            with security.paired_write(facts(csrf=csrf), cookie, WriteMethod.POST):
                pass
        else:
            assert security.events()[0].code is original.RequestRefusal.CSRF_UNPAIRED
            assert custody.lookup(token) is None
        assert any(note.startswith("PORTAL_ADMISSION_") for note in primary.__notes__)


def test_instance_operation_shadow_refuses_before_foreign_call_and_restores(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    with owners(tmp_path) as (custody, security, _clock, _entropy):
        cookie, csrf, _token = paired(custody, security)
        calls: list[object] = []

        def substituted(token: object) -> None:
            calls.append(token)

        before = native._dc_files(tmp_path / "native-custody-DATA")
        with monkeypatch.context() as changed:
            changed.setitem(vars(custody), "lookup", substituted)
            with (
                pytest.raises(AdmissionRefusedError) as refused,
                security.paired_write(facts(csrf=csrf), cookie, WriteMethod.POST),
            ):
                pytest.fail("shadowed operation admitted")
        with security.paired_write(facts(csrf=csrf), cookie, WriteMethod.POST):
            pass
        assert refused.value.event.code is AdmissionReason.OWNER_HELD
        assert calls == []
        assert native._dc_files(tmp_path / "native-custody-DATA") == before


def test_redacted_event_backlog_has_explicit_loss_accounting_and_no_private_payload(
    tmp_path: Path,
) -> None:
    with owners(tmp_path) as (_custody, security, _clock, _entropy):
        for _ in range(129):
            with (
                pytest.raises(AdmissionRefusedError) as refused,
                security.paired_write(facts(), "private-cookie-DATA", WriteMethod.POST),
            ):
                pytest.fail("missing CSRF admitted")
            assert refused.value.event.code is original.RequestRefusal.CSRF_MISSING
            assert "private-cookie-DATA" not in repr(refused.value)
        records = security.drain_events()
        assert len(records) == 128
        assert security.dropped_events == 1
        assert security.events() == ()
        assert all(record.kind == "SECURITY_EVENT" for record in records)
        assert "private-cookie-DATA" not in repr(records)


@pytest.mark.parametrize("rotation", [False, True])
def test_actual_revocation_at_private_encoding_refuses_committed_reply_without_replay(
    tmp_path: Path,
    rotation: bool,
) -> None:
    with owners(tmp_path) as (custody, security, _clock, entropy):
        issued = custody.issue_pairing()
        body = json.dumps({"code": issued.code}).encode()
        old_csrf = ""
        if rotation:
            first = security.initial_pair(facts(), PAIR_PATH, body)
            assert first.set_cookie is not None
            cookie = first.set_cookie.split(";", 1)[0]
            old_csrf = first.csrf
        else:
            cookie = ""
        before = custody.revision(), entropy.counter
        original_headers = original.response_headers.__code__
        private_code = PortalSecurity._private.__code__
        observed: list[str] = []

        def revoke_at_native_return(frame: FrameType, event: str, _arg: object) -> None:
            if event != "return" or frame.f_code is not original_headers or observed:
                return
            caller = frame.f_back
            if (
                caller is None
                or caller.f_code is not private_code
                or caller.f_locals["self"] is not security
            ):
                return
            token = caller.f_locals["token"]
            assert type(token) is str
            observed.append(token)
            assert custody.revoke(token_digest(token))

        def invoke_once() -> None:
            if rotation:
                security.rotate_csrf(facts(csrf=old_csrf), CSRF_PATH, cookie, b"{}")
            else:
                security.initial_pair(facts(), PAIR_PATH, body)

        previous = sys.getprofile()
        try:
            sys.setprofile(revoke_at_native_return)
            with pytest.raises(AdmissionRefusedError) as refused:
                invoke_once()
        finally:
            sys.setprofile(previous)
        assert len(observed) == 1
        assert custody.lookup(observed[0]) is None
        assert custody.revision() == before[0] + 2
        assert entropy.counter == before[1] + (1 if rotation else 2)
        assert refused.value.event.code is original.RequestRefusal.CSRF_UNPAIRED
        assert len(security.events()) == 1
        assert observed[0] not in repr(refused.value)
        assert sys.getprofile() is previous


def test_actual_revoked_row_active_shadow_is_refused_before_foreign_delegate_and_effect(
    tmp_path: Path,
) -> None:
    with owners(tmp_path) as (custody, security, _clock, _entropy):
        cookie, csrf, token = paired(custody, security)
        healthy_cookie, healthy_csrf, healthy_token = paired(custody, security)
        assert custody.revoke(token_digest(token))
        with custody._guard():
            stored = next(
                row
                for row in custody._load().state.devices
                if row.record.token_digest == token_digest(token)
            )
        assert stored.record.revoked
        with (
            pytest.raises(AdmissionRefusedError) as original_revoked,
            security.paired_write(facts(csrf=csrf), cookie, WriteMethod.POST),
        ):
            pytest.fail("original revoked row admitted")
        assert original_revoked.value.event.code is original.RequestRefusal.CSRF_UNPAIRED
        prior_events = len(security.events())
        before = native._dc_files(tmp_path / "native-custody-DATA")
        foreign: list[str] = []

        def shadow(_state: object, _digest: str, _now: int) -> object:
            foreign.append("ORIGINAL_REVOKED_ROW_DELEGATE_DATA")
            return stored

        namespace = vars(custody)
        saved = namespace.copy()
        refused: AdmissionRefusedError | None = None
        effects = 0
        try:
            namespace["_active"] = shadow
            try:
                with security.paired_write(facts(csrf=csrf), cookie, WriteMethod.POST):
                    effects += 1
            except AdmissionRefusedError as error:
                refused = error
            observed = tuple(foreign), effects, len(security.events()) - prior_events
            after = native._dc_files(tmp_path / "native-custody-DATA")
        finally:
            namespace.clear()
            namespace.update(saved)
        assert namespace.keys() == saved.keys()
        assert all(namespace[key] is value for key, value in saved.items())
        with (
            pytest.raises(AdmissionRefusedError) as restored_revoked,
            security.paired_write(facts(csrf=csrf), cookie, WriteMethod.POST),
        ):
            pytest.fail("restored revoked row admitted")
        with security.paired_write(facts(csrf=healthy_csrf), healthy_cookie, WriteMethod.POST):
            assert custody.lookup(healthy_token) is not None
        assert restored_revoked.value.event.code is original.RequestRefusal.CSRF_UNPAIRED
        assert custody.lookup(token) is None
        assert before == after
        assert refused is not None
        assert refused.event.code is AdmissionReason.OWNER_HELD
        assert observed == ((), 0, 1)


@pytest.mark.parametrize(
    ("field", "value", "expected"),
    [
        ("origin", "https://wrong-DATA.invalid", original.RequestRefusal.ORIGIN),
        ("host", "wrong-DATA", original.RequestRefusal.HOST),
    ],
)
def test_same_original_first_refusal_code_is_checked_before_foreign_grammar_and_effect(
    tmp_path: Path,
    field: str,
    value: str,
    expected: original.RequestRefusal,
) -> None:
    with owners(tmp_path) as (custody, security, _clock, _entropy):
        cookie, csrf, _token = paired(custody, security)
        selected = facts(csrf=csrf, **{field: value})
        helper = original._first_refusal
        helper_code = helper.__code__
        original_check = original.check_request
        original_check_code = original_check.__code__

        def pending(_facts: object, _policy: object, _expected: object) -> RequestRefusal:
            return RequestRefusal.CSRF_UNPAIRED

        assert pending.__closure__ is None
        foreign: list[str] = []

        def observe(frame: FrameType, event: str, _argument: object) -> None:
            if event == "call" and frame.f_code is pending.__code__:
                foreign.append("SAME_ORIGINAL_HELPER_FOREIGN_CODE_DATA")

        before = native._dc_files(tmp_path / "native-custody-DATA")
        previous = sys.getprofile()
        refused: AdmissionRefusedError | None = None
        effects = 0
        try:
            helper.__code__ = pending.__code__
            sys.setprofile(observe)
            try:
                with security.paired_write(selected, cookie, WriteMethod.POST):
                    effects += 1
            except AdmissionRefusedError as error:
                refused = error
            observed = tuple(foreign), effects, len(security.events())
            after = native._dc_files(tmp_path / "native-custody-DATA")
        finally:
            sys.setprofile(previous)
            helper.__code__ = helper_code
        assert original._first_refusal is helper
        assert helper.__code__ is helper_code
        assert original.check_request is original_check
        assert original_check.__code__ is original_check_code
        assert sys.getprofile() is previous
        with (
            pytest.raises(AdmissionRefusedError) as restored_malformed,
            security.paired_write(selected, cookie, WriteMethod.POST),
        ):
            pytest.fail("restored original malformed metadata admitted")
        with security.paired_write(facts(csrf=csrf), cookie, WriteMethod.POST):
            pass
        assert restored_malformed.value.event.code is expected
        assert before == after
        assert refused is not None
        assert refused.event.code is AdmissionReason.OWNER_HELD
        assert observed == ((), 0, 1)


@pytest.mark.parametrize(
    ("presented", "expected"),
    [
        (None, original.RequestRefusal.CSRF_MISSING),
        ("wrong-old-csrf-DATA", original.RequestRefusal.CSRF_MISMATCH),
    ],
)
def test_rotation_requires_actual_old_csrf_before_entropy_hash_revision_or_private_reply(
    tmp_path: Path,
    presented: str | None,
    expected: original.RequestRefusal,
) -> None:
    with owners(tmp_path) as (custody, security, _clock, entropy):
        cookie, csrf, token = paired(custody, security)
        before = (
            native._dc_files(tmp_path / "native-custody-DATA"),
            custody.revision(),
            entropy.counter,
        )
        reply = None
        refused: AdmissionRefusedError | None = None
        try:
            reply = security.rotate_csrf(facts(csrf=presented), CSRF_PATH, cookie, b"{}")
        except AdmissionRefusedError as error:
            refused = error
        after = (
            native._dc_files(tmp_path / "native-custody-DATA"),
            custody.revision(),
            entropy.counter,
        )
        old_hash_current = custody.check_csrf(token, csrf)
        assert reply is None
        assert refused is not None
        assert refused.event.code is expected
        assert len(security.events()) == 1
        assert after == before
        assert old_hash_current


def test_lost_raw_recovery_requires_genuine_operator_one_use_repair_without_cookie_bypass(
    tmp_path: Path,
) -> None:
    with owners(tmp_path) as (custody, security, _clock, entropy):
        lost_cookie, _lost_csrf, lost_token = paired(custody, security)
        before = custody.revision(), entropy.counter
        with pytest.raises(AdmissionRefusedError) as missing:
            security.rotate_csrf(facts(), CSRF_PATH, lost_cookie, b"{}")
        assert missing.value.event.code is original.RequestRefusal.CSRF_MISSING
        assert (custody.revision(), entropy.counter) == before
        # A new genuine operator-issued code is required. This fixture does not
        # impersonate the future UID1003 operator transport or native HTTP peer.
        issued = custody.issue_pairing()
        response = security.initial_pair(
            facts(), PAIR_PATH, json.dumps({"code": issued.code}).encode()
        )
        assert response.set_cookie is not None
        new_cookie = response.set_cookie.split(";", 1)[0]
        new_token = new_cookie.split("=", 1)[1]
        assert new_token != lost_token
        assert custody.lookup(lost_token) is not None
        assert len(custody.records()) == 2
        with security.paired_write(facts(csrf=response.csrf), new_cookie, WriteMethod.POST):
            assert custody.lookup(new_token) is not None
        with pytest.raises(AdmissionRefusedError) as replayed:
            security.initial_pair(facts(), PAIR_PATH, json.dumps({"code": issued.code}).encode())
        assert replayed.value.event.code is AdmissionReason.PAIR_REPLAYED
        assert security.revoke_device(
            facts(csrf=response.csrf), new_cookie, WriteMethod.POST, token_digest(lost_token)
        )
        assert custody.lookup(lost_token) is None
        assert custody.lookup(new_token) is not None
        assert len(security.events()) == 2
