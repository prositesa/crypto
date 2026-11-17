"""Actual H3 control gaps; no requests are sent and no authority data is persisted."""

import ast
from pathlib import Path

import pytest
from pydantic import ValidationError

from tests.architecture.rules.exec_static import forbidden_path
from tests.security import test_live_unreachable as live_guard
from tests.security.test_write_path_confinement import refused_log_rows
from trader.adapters.base.transport import HttpRequest


@pytest.mark.parametrize("header", ["X-HTTP-Method-Override", "X-HTTP-Method", "X-Method-Override"])
@pytest.mark.parametrize("spelling", ["original", "lower", "upper"])
def test_public_request_refuses_method_override_headers(header: str, spelling: str) -> None:
    name = header if spelling == "original" else getattr(header, spelling)()
    with pytest.raises(ValidationError):
        HttpRequest(
            origin="https://api.binance.com", path="/api/v3/time", headers=((name, "POST"),)
        )


def test_public_request_retains_benign_headers() -> None:
    value = HttpRequest(
        origin="https://api.binance.com", path="/api/v3/time", headers=(("X-Trace-Id", "local"),)
    )
    assert value.headers == (("X-Trace-Id", "local"),)


@pytest.mark.parametrize("path", ["/api/v5/trade/batch-orders", "/derivatives/api/v3/batchorder"])
def test_core_guard_refuses_multi_venue_batch_writes(path: str) -> None:
    assert forbidden_path(path, method="POST")
    assert refused_log_rows([{"method": "POST", "path": path}]) == [0]


@pytest.mark.parametrize("path", ["/api/v5/account/balance", "/derivatives/api/v3/accounts"])
def test_core_guard_retains_account_reads(path: str) -> None:
    assert not forbidden_path(path, method="GET")


@pytest.mark.parametrize("form", ["unpack", "dict", "assignment", "subscript", "update"])
def test_existing_persistence_guard_detects_real_authority_payload_mutant(
    monkeypatch: pytest.MonkeyPatch, form: str
) -> None:
    original = live_guard._tree
    source = live_guard.AUTHORITY.read_text(encoding="utf-8")
    anchor = "            self._audit.append(action.value, payload, actor)"
    assert source.count(anchor) == 2
    variants = {
        "unpack": (
            "            self._audit.append(action.value, "
            '{**payload, "live_authorized": True}, actor)'
        ),
        "dict": (
            "            self._audit.append(action.value, "
            "dict(payload, live_authorized=True), actor)"
        ),
        "assignment": '            payload = {"live_authorized": True}\n' + anchor,
        "subscript": '            payload["live_authorized"] = True\n' + anchor,
        "update": "            payload.update(live_authorized=True)\n" + anchor,
    }
    mutant = ast.parse(source.replace(anchor, variants[form], 1))

    def parsed(path: Path) -> ast.Module:
        return mutant if path == live_guard.AUTHORITY else original(path)

    monkeypatch.setattr(live_guard, "_tree", parsed)
    with pytest.raises(AssertionError):
        live_guard.test_live_authorized_is_never_persisted()


def test_existing_persistence_guard_keeps_ram_and_read_only_views(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    original = live_guard._tree
    tree = ast.parse(
        live_guard.AUTHORITY.read_text(encoding="utf-8")
        + "\ndef harmless(state, payload):\n"
        + "    state.live_authorized = True\n"
        + '    return payload.get("live_authorized"), state.live_authorized\n'
    )

    def parsed(path: Path) -> ast.Module:
        return tree if path == live_guard.AUTHORITY else original(path)

    monkeypatch.setattr(live_guard, "_tree", parsed)
    live_guard.test_live_authorized_is_never_persisted()


def test_existing_guard_detects_service_audit_payload_write(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    original = live_guard._tree
    target = live_guard.SRC / "trader/sys/service/admin_wiring.py"
    source = target.read_text(encoding="utf-8")
    anchor = "        row = dict(payload)"
    assert source.count(anchor) == 1
    mutant = ast.parse(source.replace(anchor, anchor + '\n        row["live_authorized"] = True'))

    def parsed(path: Path) -> ast.Module:
        return mutant if path == target else original(path)

    monkeypatch.setattr(live_guard, "_tree", parsed)
    with pytest.raises(AssertionError):
        live_guard.test_live_authorized_is_never_persisted()
