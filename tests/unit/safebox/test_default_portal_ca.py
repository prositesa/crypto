"""First actual missing default issuer and lost-public-reply boundaries.

All vault/key inputs are isolated synthetic DATA. This is not native1010/Root,
production trust, actual Portal1002 or default graph acceptance.
"""

from __future__ import annotations

# ruff: noqa: INP001 -- Existing standalone safebox test namespace.
import sys
from typing import TYPE_CHECKING

import pytest
from tests.safebox.gate.fakes import FakeClock
from tests.safebox.gate.test_web_pins_leaf import make_ca
from tests.safebox.gate.wirepeer import lease_for
from tests.safebox.vault.writer_support import ManualClock
from tests.unit.safebox.test_tls_initialization import make_store, public_csr

from trader_safebox import sbx
from trader_safebox.gate.peerauth import PinTable
from trader_safebox.gate.portal import PortalLeaf
from trader_safebox.ledger import Ledger, LedgerKind
from trader_safebox.vault.init_owner import BoundState
from trader_safebox.vault.state_binding import read_binding

if TYPE_CHECKING:
    from pathlib import Path

    from trader_safebox.vault.clock import Clock

pytestmark = pytest.mark.skipif(sys.platform != "linux", reason="actual Linux vault and ledger IO")
NOW = 1_798_761_600_000_000_000


def test_actual_bound_default_has_a_vault_owned_portal_issuer(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    clock = ManualClock(NOW)
    store = make_store(tmp_path / "vault", clock)
    binding = read_binding(store.vault)
    assert binding is not None
    bound = BoundState(store.vault, binding, PinTable({}, 0))
    captured: list[sbx.Seams] = []

    def serve(_layout: sbx.Layout, _clock: Clock, seams: sbx.Seams) -> int:
        captured.append(seams)
        return 78

    monkeypatch.setattr(sbx, "production_seams", sbx.default_seams)
    monkeypatch.setattr(sbx, "_serve_main", serve)
    monkeypatch.setattr(sbx, "SystemClock", lambda: clock)
    assert sbx.bootstrap_bound(bound) == 78
    (seams,) = captured
    assert seams.portal_ca is None
    assert callable(getattr(seams, "portal_issuer", None)), "actual bound default has no CA issuer"


def test_same_csr_recovers_one_already_issued_public_leaf_after_lost_reply(tmp_path: Path) -> None:
    clock = FakeClock(utc_ns=NOW)
    ledger = Ledger(tmp_path / "public.db", clock=clock)
    peer, lease = lease_for("sbox.sock", "root")
    try:
        handler = PortalLeaf(make_ca(), ledger, clock)
        csr = public_csr()
        first = handler(lease, {"csr_pem": csr})
        assert first is not None
        assert "leaf_pem" in first
        assert handler(lease, {"csr_pem": csr}) == first
        assert len(ledger.rows(LedgerKind.PORTAL_LEAF)) == 1
    finally:
        lease.close()
        peer.close()
        ledger.close()
