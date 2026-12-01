"""The actual SafeBox setting is rechecked inside charter's ledger transaction."""

import hashlib
from pathlib import Path

from tests.safebox.consent.support import book
from tests.safebox.gate.wirepeer import lease_for
from tests.safebox.test_charter import BASELINE, COOKIE, State, decision_args, seed_baseline
from trader_safebox.consent.ceilings import document_of, numbers_of
from trader_safebox.consent.charter import CharterStore
from trader_safebox.gate.web import Devices


def test_human_lowering_limit_blocks_pending_oversize_without_damaging_history(
    tmp_path: Path,
) -> None:
    with book(tmp_path) as b:
        devices = Devices(b.path)
        devices.add(COOKIE, "test device", b.clock.now_utc_ns())
        CharterStore.prepare_schema(b.ledger)
        store = CharterStore(b.ledger, devices, b.clock, ceilings=b.consent.ceilings)
        try:
            seed_baseline(State(b.path, b.clock, b.ledger, devices, store))
            pending = store.stage(
                b"x" * 2500,
                approval_id="long",
                expected_revision=1,
                expected_sha256=hashlib.sha256(BASELINE).hexdigest(),
            )
            document = document_of(b.consent.ceilings.numbers())
            document["brain_charter_max_bytes"] = 2048
            b.consent.save_ceilings(numbers_of(document), peer="sbweb")
            peer, lease = lease_for("web.sock", "sbweb")
            try:
                answer = store.approve(lease, COOKIE, decision_args(pending))
            finally:
                lease.close()
                peer.close()
            assert answer == {"type": "charter.refused", "format": 1, "code": "INVALID"}
            assert store.history()[-1].core == BASELINE
            assert b.ledger.read(
                "SELECT state FROM charter_proposal WHERE approval_id = ?", ("long",)
            ) == [("PENDING",)]
        finally:
            devices.close()
