"""Actual owned Linux hash-CSRF mechanics DATA; no native HTTP/UID1002 acceptance."""

from __future__ import annotations

import json
import sys
from contextlib import contextmanager
from dataclasses import replace
from typing import TYPE_CHECKING

import pytest

from tests.unit.dash import test_devices as native
from tests.unit.domain.test_portal_http_prelude import facts
from trader_dash.devices import DeviceCustody
from trader_dash.security import (
    CSRF_PATH, PAIR_PATH, AdmissionReason, AdmissionRefusedError, PortalSecurity,
)
from trader_domain import portal_security as original
from trader_domain.clock import NS_PER_MS, ManualClock
from trader_domain.portal_devices import token_digest
from trader_domain.portal_http_prelude import WriteMethod

if TYPE_CHECKING:
    from collections.abc import Iterator
    from pathlib import Path

pytestmark = pytest.mark.skipif(sys.platform != "linux", reason="actual ordinary-owned Linux DATA")


@contextmanager
def owners(tmp_path: Path) -> Iterator[tuple[DeviceCustody, PortalSecurity, ManualClock, native.RandomData]]:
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


@pytest.mark.parametrize(("csrf", "cookie", "code"), [
    (None, None, original.RequestRefusal.CSRF_MISSING),
    ("bad-DATA", None, original.RequestRefusal.CSRF_UNPAIRED),
    ("bad-DATA", "malformed-DATA", original.RequestRefusal.CSRF_UNPAIRED),
    ("bad-DATA", "REAL", original.RequestRefusal.CSRF_MISMATCH),
])
def test_missing_unpaired_and_real_hash_mismatch_preserve_first_refusal(
    tmp_path: Path, csrf: str | None, cookie: str | None, code: original.RequestRefusal,
) -> None:
    with owners(tmp_path) as (custody, security, _clock, _entropy):
        real_cookie, real_csrf, token = paired(custody, security)
        before = native._dc_files(tmp_path / "native-custody-DATA")
        selected = real_cookie if cookie == "REAL" else cookie
        with pytest.raises(AdmissionRefusedError) as refused:
            with security.paired_write(facts(csrf=csrf), selected, WriteMethod.POST):
                pytest.fail("rejected write body ran")
        assert refused.value.event.code is code
        assert len(security.events()) == 1
        assert native._dc_files(tmp_path / "native-custody-DATA") == before
        assert real_csrf not in repr(refused.value)
        assert token not in repr(refused.value)


@pytest.mark.parametrize(("field", "value", "code"), [
    ("host", "wrong-DATA", original.RequestRefusal.HOST),
    ("method", "PUT", original.RequestRefusal.METHOD),
    ("origin", None, original.RequestRefusal.ORIGIN),
    ("content_type", "text/plain", original.RequestRefusal.MEDIA_TYPE),
])
def test_metadata_refuses_before_pair_state_or_entropy_changes(
    tmp_path: Path, field: str, value: object, code: original.RequestRefusal,
) -> None:
    with owners(tmp_path) as (custody, security, _clock, entropy):
        issued = custody.issue_pairing()
        before = native._dc_files(tmp_path / "native-custody-DATA"), entropy.counter
        with pytest.raises(AdmissionRefusedError) as refused:
            security.initial_pair(facts(**{field: value}), PAIR_PATH,
                                  json.dumps({"code": issued.code}).encode())
        after = native._dc_files(tmp_path / "native-custody-DATA"), entropy.counter
        assert before == after
        assert refused.value.event.code is code
        assert len(security.events()) == 1


def test_lost_raw_bootstrap_is_csrf_only_and_old_hash_becomes_invalid(tmp_path: Path) -> None:
    with owners(tmp_path) as (custody, security, _clock, _entropy):
        cookie, old_csrf, _token = paired(custody, security)
        response = security.csrf_bootstrap(facts(), CSRF_PATH, cookie, b"{}")
        assert response.set_cookie is None
        assert response.csrf != old_csrf
        assert dict(response.headers)["Cache-Control"] == "no-store"
        with pytest.raises(AdmissionRefusedError) as refused:
            with security.paired_write(facts(csrf=old_csrf), cookie, WriteMethod.POST):
                pytest.fail("old raw hash was admitted")
        assert refused.value.event.code is original.RequestRefusal.CSRF_MISMATCH
        with security.paired_write(facts(csrf=response.csrf), cookie, WriteMethod.POST):
            pass


def test_restart_accepts_existing_browser_raw_without_rotation_or_activity_write(tmp_path: Path) -> None:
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


def test_revocation_inside_actual_scope_is_rechecked_before_private_completion(tmp_path: Path) -> None:
    with owners(tmp_path) as (custody, security, _clock, _entropy):
        cookie, csrf, token = paired(custody, security)
        with pytest.raises(AdmissionRefusedError) as refused:
            with security.paired_write(facts(csrf=csrf), cookie, WriteMethod.POST):
                assert custody.revoke(token_digest(token))
        assert custody.lookup(token) is None
        assert refused.value.event.code is original.RequestRefusal.CSRF_UNPAIRED
        assert len(security.events()) == 1


def test_source_definition_replacement_is_refused_before_foreign_call(tmp_path: Path,
                                                                      monkeypatch: pytest.MonkeyPatch) -> None:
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
            with pytest.raises(AdmissionRefusedError) as refused:
                with security.paired_write(facts(csrf=csrf), cookie, WriteMethod.POST):
                    pytest.fail("source-changed scope ran")
        with security.paired_write(facts(csrf=csrf), cookie, WriteMethod.POST):
            pass
        assert refused.value.event.code is AdmissionReason.OWNER_HELD
        assert calls == []
        assert native._dc_files(tmp_path / "native-custody-DATA") == before


@pytest.mark.parametrize("presented", [None, 3, 1.25, "wrong-DATA", []])
def test_malformed_bounded_code_values_reach_original_global_attempt_counter(
    tmp_path: Path, presented: object,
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
