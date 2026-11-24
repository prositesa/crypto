"""Differential metadata progress only, never a complete authenticated result."""

from __future__ import annotations

from dataclasses import replace
from typing import TYPE_CHECKING, cast

import pytest

from trader_domain import portal_security as original
from trader_domain.portal_http_prelude import PreludeStage, WriteMethod, write_prelude

if TYPE_CHECKING:
    from collections.abc import Callable


def facts(**changes: object) -> original.RequestFacts:
    values: dict[str, object] = {
        "method": "POST",
        "kind": original.RequestKind.WRITE,
        "host": "172.31.0.2:8443",
        "origin": "https://172.31.0.2:8443",
        "sec_fetch_site": "same-origin",
        "content_type": "application/json",
        "csrf": None,
        "client_ip": "192.168.0.100",
    }
    values.update(changes)
    return cast("Callable[..., original.RequestFacts]", original.RequestFacts)(**values)


@pytest.mark.parametrize("csrf", [None, "synthetic-header-DATA"])
def test_original_missing_or_unpaired_is_pending_never_an_accepted_flag(csrf: str | None) -> None:
    selected = facts(csrf=csrf)
    native = original.check_request(selected, original.DEFAULT_REQUEST_POLICY, None)
    partial = write_prelude(selected, original.DEFAULT_REQUEST_POLICY, WriteMethod.POST)
    assert partial.stage is PreludeStage.PENDING_CSRF
    assert partial.reason is native.reason
    assert not hasattr(partial, "accepted")
    assert not hasattr(partial, "authenticated")


@pytest.mark.parametrize(
    ("field", "value", "reason"),
    [
        ("host", "wrong-DATA", original.RequestRefusal.HOST),
        ("host", "172.31.0.2:8443\n", original.RequestRefusal.MALFORMED),
        ("client_ip", "192.168.0.101", original.RequestRefusal.CLIENT),
        ("origin", "https://untrusted.invalid", original.RequestRefusal.ORIGIN),
        ("origin", None, original.RequestRefusal.ORIGIN),
        ("sec_fetch_site", "cross-site", original.RequestRefusal.SEC_FETCH_SITE),
        ("content_type", "text/plain", original.RequestRefusal.MEDIA_TYPE),
        ("csrf", "forbidden\nDATA", original.RequestRefusal.MALFORMED),
    ],
)
def test_original_grammar_and_first_refusal_are_delegated(
    field: str,
    value: object,
    reason: original.RequestRefusal,
) -> None:
    selected = facts(**{field: value})
    native = original.check_request(selected, original.DEFAULT_REQUEST_POLICY, None)
    partial = write_prelude(selected, original.DEFAULT_REQUEST_POLICY, WriteMethod.POST)
    assert native.reason is reason
    assert partial.stage is PreludeStage.REJECT
    assert partial.reason is reason


@pytest.mark.parametrize("actual", ["PUT", "DELETE", "PATCH", "post", "GET", "HEAD"])
def test_exact_route_method_precedes_origin_after_host_client(actual: str) -> None:
    selected = facts(method=actual, origin=None)
    partial = write_prelude(selected, original.DEFAULT_REQUEST_POLICY, WriteMethod.POST)
    assert partial.stage is PreludeStage.REJECT
    assert partial.reason is original.RequestRefusal.METHOD
    host_first = write_prelude(
        replace(selected, host="wrong-DATA"), original.DEFAULT_REQUEST_POLICY, WriteMethod.POST
    )
    assert host_first.reason is original.RequestRefusal.HOST
    client_first = write_prelude(
        replace(selected, client_ip="untrusted-DATA"),
        original.DEFAULT_REQUEST_POLICY,
        WriteMethod.POST,
    )
    assert client_first.reason is original.RequestRefusal.CLIENT


@pytest.mark.parametrize("method", [WriteMethod.POST, WriteMethod.PUT, WriteMethod.DELETE])
def test_each_closed_write_method_still_waits_for_actual_csrf(method: WriteMethod) -> None:
    partial = write_prelude(facts(method=method.value), original.DEFAULT_REQUEST_POLICY, method)
    assert partial.stage is PreludeStage.PENDING_CSRF
    assert partial.reason is original.RequestRefusal.CSRF_MISSING


@pytest.mark.parametrize(
    "kind",
    [
        original.RequestKind.READ,
        original.RequestKind.HEALTHZ,
        original.RequestKind.STREAM,
        original.RequestKind.STATIC,
    ],
)
def test_no_read_or_health_kind_can_bypass_the_write_only_boundary(
    kind: original.RequestKind,
) -> None:
    partial = write_prelude(facts(kind=kind), original.DEFAULT_REQUEST_POLICY, WriteMethod.POST)
    assert partial.stage is PreludeStage.REJECT
    assert partial.reason is original.RequestRefusal.MALFORMED


def test_original_full_plaintext_policy_remains_unchanged_and_refuses_none() -> None:
    selected = facts(csrf="native-csrf-DATA")
    before = original.check_request(selected, original.DEFAULT_REQUEST_POLICY, None)
    write_prelude(selected, original.DEFAULT_REQUEST_POLICY, WriteMethod.POST)
    after = original.check_request(selected, original.DEFAULT_REQUEST_POLICY, None)
    assert before == after
    assert not after.accepted
    assert after.reason is original.RequestRefusal.CSRF_UNPAIRED


def test_portal_http_prelude_pins_its_subject_constants() -> None:
    assert WriteMethod.DELETE.value == "DELETE"
    assert WriteMethod.POST.value == "POST"
    assert WriteMethod.PUT.value == "PUT"
    assert original.RequestKind.HEALTHZ.value == "HEALTHZ"
    assert original.RequestKind.READ.value == "READ"
    assert original.RequestKind.STATIC.value == "STATIC"
    assert original.RequestKind.STREAM.value == "STREAM"
    assert original.RequestKind.WRITE.value == "WRITE"
