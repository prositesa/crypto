"""Component checks only: slot DATA here is synthetic, never native Root authority."""

from __future__ import annotations

import hashlib
from contextlib import contextmanager
from typing import TYPE_CHECKING

import pytest

from tests.safebox.attestd.test_export import manifest_for, tar_for
from tests.safebox.gate.wirepeer import lease_for
from tests.safebox.test_charter import BASELINE, State, seed_baseline
from tests.safebox.test_charter import state as state_fixture  # noqa: F401 -- pytest fixture
from trader_safebox.attestd import export
from trader_safebox.attestd.export_owner import ConfirmedSlot
from trader_safebox.consent import confirmed_charter
from trader_safebox.consent.charter import CharterError, CharterGet
from trader_safebox.consent.confirmed_charter import ConfirmedCharter

if TYPE_CHECKING:
    from collections.abc import Iterator


def _slot(core: bytes) -> ConfirmedSlot:
    files = {export.TABLE_PATH: b"fixture table", confirmed_charter._ARTIFACT: core}
    manifest = manifest_for(files)
    archive = tar_for({**files, export.MANIFEST_PATH: manifest})
    return ConfirmedSlot(
        "fixture", archive, manifest, hashlib.sha256(archive).hexdigest(), "b" * 64
    )


def test_confirmed_head_requires_matching_archive_and_successful_slot_retirement(
    request: pytest.FixtureRequest,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    charter_state: State = request.getfixturevalue("state_fixture")
    seed_baseline(charter_state)
    owner = ConfirmedCharter(charter_state.store)
    root, root_lease = lease_for("root.sock", "root")
    core, core_lease = lease_for("sbox.sock", "core")
    payload = {"format": "trader.sbox.charter-confirm-request.v1", "operation_id": "a" * 32}
    found = [_slot(BASELINE)]
    fail_after = [False]
    current = [True]

    class Reader:
        def charter_current(self) -> bool:
            return current[0]

        @contextmanager
        def confirmed_charter(self, *_args: object) -> Iterator[ConfirmedSlot]:
            yield found[0]
            if fail_after[0]:
                raise CharterError

    monkeypatch.setattr(confirmed_charter, "RootConfirmedSlotReader", Reader)
    try:
        assert CharterGet(owner)(core_lease, {}) == {"refused": "CHARTER_UNAVAILABLE"}
        fail_after[0] = True
        with pytest.raises(CharterError):
            owner.confirm(root_lease, payload, ())
        assert CharterGet(owner)(core_lease, {}) == {"refused": "CHARTER_UNAVAILABLE"}
        fail_after[0] = False
        pending = owner.confirm(root_lease, payload, ())
        assert CharterGet(owner)(core_lease, {}) == {"refused": "CHARTER_UNAVAILABLE"}
        assert owner.complete(pending) == {
            "format": "trader.sbox.charter-confirmed.v1",
            "operation_id": "a" * 32,
            "sv": "fixture",
            "state": "READY",
            "reason": "CONFIRMED_SLOT",
        }
        answer = CharterGet(owner)(core_lease, {})
        assert answer is not None
        assert answer["core_sha256"] == hashlib.sha256(BASELINE).hexdigest()
        assert owner.read_core() == BASELINE
        with pytest.raises(CharterError):
            owner.confirm(root_lease, payload, ())

        def completed_approval(*_args: object) -> dict[str, object]:
            current[0] = False
            return {"type": "charter.receipt", "revision": 2}

        monkeypatch.setattr(type(charter_state.store), "approve", completed_approval)
        receipt = owner.approve(root_lease, "cookie", {})
        assert receipt == {"type": "charter.receipt", "revision": 2}
        assert owner.status() == {"state": "HELD", "reason": "SLOT_CHANGED"}
        assert CharterGet(owner)(core_lease, {}) == {"refused": "CHARTER_UNAVAILABLE"}
    finally:
        root_lease.close()
        root.close()
        core_lease.close()
        core.close()
