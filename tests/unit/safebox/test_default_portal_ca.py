"""Linux synthetic DATA through the real vault and original PortalLeaf.

No native1010/Root/Portal1002, public trust, runtime acceptance or real key input
is claimed. Every generated key belongs only to this isolated test dataset.
"""

from __future__ import annotations

# ruff: noqa: INP001 -- Existing deployment test namespace.
import datetime
import ipaddress
import sys
import threading
from concurrent.futures import ThreadPoolExecutor
from typing import TYPE_CHECKING

import pytest
from cryptography import x509
from tests.safebox.gate.fakes import FakeClock
from tests.safebox.gate.test_web_pins_leaf import make_ca
from tests.safebox.gate.wirepeer import lease_for
from tests.safebox.vault.writer_support import ManualClock
from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.safebox.test_tls_initialization import (
    NS_PER_SECOND,
    image,
    make_store,
    public_csr,
    request,
)

from trader_safebox import sbx
from trader_safebox.gate.peerauth import PinTable
from trader_safebox.gate.portal import ISSUE_EVERY_NS, Leaf, PortalCaUnavailableError, PortalLeaf
from trader_safebox.ledger import Ledger, LedgerKind
from trader_safebox.mail import templates
from trader_safebox.mail.identity import MailIdentity
from trader_safebox.mail.queue import Mailer, Outbox
from trader_safebox.vault.init_owner import BoundState
from trader_safebox.vault.state_binding import read_binding
from trader_safebox.vault.tls_ca import ENTRIES, TlsCa, TlsCaError, validate_public_ca

if TYPE_CHECKING:
    from collections.abc import Mapping
    from pathlib import Path

    from trader_safebox.vault.clock import Clock

pytestmark = pytest.mark.skipif(sys.platform != "linux", reason="real Linux vault IO only")
NOW = int(datetime.datetime(2026, 11, 24, 12, tzinfo=datetime.UTC).timestamp()) * NS_PER_SECOND
WAIT_S = FUNCTIONAL_JOURNAL_WAIT_MS / 1000


def test_existing_ca_issues_original_portal_profile_without_vault_write(tmp_path: Path) -> None:
    clock = ManualClock(NOW)
    store = make_store(tmp_path / "vault", clock)
    owner = TlsCa(store.vault, clock)
    initialized = owner.initialize(request(public_csr()))
    before, generation = image(store), store.vault.generation()
    leaf = owner.issue_portal_leaf(public_csr(), clock.now_utc_ns())
    certificate = x509.load_pem_x509_certificate(leaf.pem.encode("ascii"))
    ca = x509.load_pem_x509_certificate(initialized.ca_pem.encode("ascii"))
    certificate.verify_directly_issued_by(ca)
    assert certificate.subject.rfc4514_string() == "CN=trader-portal"
    san = certificate.extensions.get_extension_for_class(x509.SubjectAlternativeName)
    assert list(san.value) == [x509.IPAddress(ipaddress.ip_address("172.31.0.2"))]
    assert certificate.not_valid_after_utc - certificate.not_valid_before_utc == datetime.timedelta(
        days=365
    )
    assert certificate.not_valid_before_utc == datetime.datetime.fromtimestamp(
        NOW / NS_PER_SECOND, tz=datetime.UTC
    ) - datetime.timedelta(minutes=5)
    assert image(store) == before
    assert store.vault.generation() == generation


@pytest.mark.parametrize("missing", [None, *ENTRIES])
def test_missing_or_partial_ca_never_initializes_or_changes_state(
    tmp_path: Path, missing: str | None
) -> None:
    clock = ManualClock(NOW)
    store = make_store(tmp_path / "vault", clock)
    owner = TlsCa(store.vault, clock)
    if missing is not None:
        owner.initialize(request(public_csr()))
        store.vault.delete(missing)
    before, generation = image(store), store.vault.generation()
    with pytest.raises(PortalCaUnavailableError, match="TLS_CA_UNAVAILABLE"):
        owner.issue_portal_leaf(public_csr(), clock.now_utc_ns())
    assert image(store) == before
    assert store.vault.generation() == generation
    assert tuple(store.vault.exists(name) for name in ENTRIES) == tuple(
        missing is not None and name != missing for name in ENTRIES
    )


def test_portal_renewal_reuses_one_ca_even_after_old_sbweb_leaf_expiry(tmp_path: Path) -> None:
    clock = ManualClock(NOW)
    store = make_store(tmp_path / "vault", clock)
    owner = TlsCa(store.vault, clock)
    first = owner.initialize(request(public_csr()))
    before = image(store)
    clock.advance_ns(366 * 24 * 3600 * NS_PER_SECOND)
    leaf = owner.issue_portal_leaf(public_csr(), clock.now_utc_ns())
    certificate = x509.load_pem_x509_certificate(leaf.pem.encode("ascii"))
    certificate.verify_directly_issued_by(
        x509.load_pem_x509_certificate(first.ca_pem.encode("ascii"))
    )
    assert image(store) == before


def test_default_bound_composes_only_opaque_vault_issuer_without_new_ca(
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
    before = image(store)
    assert sbx.bootstrap_bound(bound) == 78
    (seams,) = captured
    assert seams.portal_ca is None
    assert seams.portal_issuer is not None
    assert image(store) == before
    with pytest.raises(PortalCaUnavailableError):
        seams.portal_issuer(public_csr(), clock.now_utc_ns())
    assert image(store) == before


def test_lost_reply_recovered_from_same_csr_after_ledger_reopen_without_issuance(
    tmp_path: Path,
) -> None:
    clock = ManualClock(NOW)
    store = make_store(tmp_path / "vault", clock)
    owner = TlsCa(store.vault, clock)
    owner.initialize(request(public_csr()))
    ledger = Ledger(tmp_path / "public.db", clock=clock)
    peer, lease = lease_for("sbox.sock", "root")
    try:
        handler = PortalLeaf(None, ledger, clock, issuer=owner.issue_portal_leaf)
        csr = public_csr()
        first = handler(lease, {"csr_pem": csr})
        assert first is not None
        assert "leaf_pem" in first
        ledger.close()
        ledger = Ledger(tmp_path / "public.db", clock=clock, create=False)

        def forbidden(_csr: str, _now: int) -> Leaf:
            pytest.fail("same-CSR recovery must never sign again")

        resumed = PortalLeaf(None, ledger, clock, issuer=forbidden)
        assert resumed(lease, {"csr_pem": csr}) == first
        assert resumed(lease, {"csr_pem": public_csr()}) == {"refused": "RATE"}
        assert len(ledger.rows(LedgerKind.PORTAL_LEAF)) == 1
    finally:
        lease.close()
        peer.close()
        ledger.close()


def test_real_handler_threads_issue_once_per_24h_and_preserve_due_watch(tmp_path: Path) -> None:
    clock = ManualClock(NOW)
    store = make_store(tmp_path / "vault", clock)
    owner = TlsCa(store.vault, clock)
    owner.initialize(request(public_csr()))
    ledger = Ledger(tmp_path / "public.db", clock=clock)
    peer, lease = lease_for("sbox.sock", "root")
    start = threading.Barrier(3)
    handler = PortalLeaf(None, ledger, clock, issuer=owner.issue_portal_leaf)

    def issue(csr: str) -> Mapping[str, object] | None:
        start.wait(timeout=WAIT_S)
        return handler(lease, {"csr_pem": csr})

    try:
        with ThreadPoolExecutor(max_workers=2) as pool:
            calls = [pool.submit(issue, public_csr()) for _ in range(2)]
            start.wait(timeout=WAIT_S)
            replies = [call.result(timeout=WAIT_S) for call in calls]
        assert sum(reply is not None and "leaf_pem" in reply for reply in replies) == 1
        assert sum(reply == {"refused": "RATE"} for reply in replies) == 1
        assert len(ledger.rows(LedgerKind.PORTAL_LEAF)) == 1
        clock.advance_ns(ISSUE_EVERY_NS)
        assert handler(lease, {"csr_pem": public_csr()}) != {"refused": "RATE"}
        assert len(ledger.rows(LedgerKind.PORTAL_LEAF)) == 2
        assert not handler.due()
        clock.advance_ns(345 * 24 * 3600 * NS_PER_SECOND)
        assert handler.due()
        assert handler.due()
        assert len(ledger.rows(LedgerKind.PORTAL_LEAF_DUE)) == 1
    finally:
        lease.close()
        peer.close()
        ledger.close()


def test_receipt_and_due_are_real_atomic_outbox_rows_waiting_for_identity(tmp_path: Path) -> None:
    clock = ManualClock(NOW)
    store = make_store(tmp_path / "vault", clock)
    owner = TlsCa(store.vault, clock)
    owner.initialize(request(public_csr()))
    ledger = Ledger(tmp_path / "public.db", clock=clock)
    outbox = Outbox(ledger, clock, templates.load())
    peer, lease = lease_for("sbox.sock", "root")
    try:
        handler = PortalLeaf(None, ledger, clock, issuer=owner.issue_portal_leaf, outbox=outbox)
        csr = public_csr()
        first = handler(lease, {"csr_pem": csr})
        assert first is not None
        assert handler(lease, {"csr_pem": csr}) == first
        (receipt,) = outbox.rows()
        assert receipt.template_id == "RECEIPT_PORTAL_LEAF"
        assert receipt.fields["sha256"] == first["sha256"]
        clock.advance_ns(345 * 24 * 3600 * NS_PER_SECOND)
        assert handler.due()
        assert handler.due()
        receipt, urgent = outbox.rows()
        assert urgent.template_id == "PORTAL_LEAF_DUE"
        assert urgent.urgent
        assert len(ledger.rows(LedgerKind.PORTAL_LEAF_DUE)) == 1

        def forbidden_transport(*_args: object) -> None:
            pytest.fail("no user identity or actual mail request belongs to synthetic DATA")

        mailer = Mailer(
            outbox,
            MailIdentity(ledger, clock),
            phrase=lambda: None,
            transport=forbidden_transport,
            ledger=ledger,
            clock=clock,
        )
        assert mailer.drain() == 0
        assert len(outbox.rows()) == 2
    finally:
        lease.close()
        peer.close()
        ledger.close()


def test_failed_receipt_rolls_back_public_issuance_and_preserves_primary(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    clock = ManualClock(NOW)
    store = make_store(tmp_path / "vault", clock)
    owner = TlsCa(store.vault, clock)
    owner.initialize(request(public_csr()))
    ledger = Ledger(tmp_path / "public.db", clock=clock)
    outbox = Outbox(ledger, clock, templates.load())
    peer, lease = lease_for("sbox.sock", "root")
    primary = OSError("synthetic outbox IO uncertainty DATA")

    def failed_queue(*_args: object, **_kwargs: object) -> int:
        raise primary

    monkeypatch.setattr(outbox, "queue", failed_queue)
    try:
        handler = PortalLeaf(None, ledger, clock, issuer=owner.issue_portal_leaf, outbox=outbox)
        with pytest.raises(OSError, match="synthetic outbox IO uncertainty DATA") as caught:
            handler(lease, {"csr_pem": public_csr()})
        assert caught.value is primary
        assert ledger.rows(LedgerKind.PORTAL_LEAF) == []
        assert outbox.rows() == []
    finally:
        lease.close()
        peer.close()
        ledger.close()


def test_original_root_verb_public_ca_read_is_closed_without_issuance_or_vault_write(
    tmp_path: Path,
) -> None:
    clock = ManualClock(NOW)
    store = make_store(tmp_path / "vault", clock)
    owner = TlsCa(store.vault, clock)
    initialized = owner.initialize(request(public_csr()))
    ledger = Ledger(tmp_path / "public.db", clock=clock)
    peer, lease = lease_for("sbox.sock", "root")
    try:
        handler = PortalLeaf(
            None, ledger, clock, issuer=owner.issue_portal_leaf, public_ca=owner.public_certificate
        )
        before, generation = image(store), store.vault.generation()
        lease.require_verb("tls.portal_leaf")
        public = handler(lease, {"operation": "public_ca"})
        assert public == {"ca_pem": initialized.ca_pem, "ca_sha256": initialized.ca_sha256}
        assert handler(lease, {"operation": "public_ca", "csr_pem": public_csr()}) is None
        assert image(store) == before
        assert store.vault.generation() == generation
        assert ledger.rows(LedgerKind.PORTAL_LEAF) == []
        reply = handler(lease, {"csr_pem": public_csr()})
        assert reply is not None
        assert reply["ca_pem"] == initialized.ca_pem
        assert reply["ca_sha256"] == initialized.ca_sha256
    finally:
        lease.close()
        peer.close()
        ledger.close()


def test_public_ca_missing_and_expired_never_recreates_or_signs(tmp_path: Path) -> None:
    clock = ManualClock(NOW)
    store = make_store(tmp_path / "vault", clock)
    owner = TlsCa(store.vault, clock)
    before = image(store)
    with pytest.raises(PortalCaUnavailableError, match="TLS_CA_UNAVAILABLE"):
        owner.public_certificate()
    assert image(store) == before
    initialized = owner.initialize(request(public_csr()))
    before = image(store)
    clock.advance_ns(21 * 366 * 24 * 3600 * NS_PER_SECOND)
    with pytest.raises(PortalCaUnavailableError, match="TLS_CA_UNAVAILABLE"):
        owner.public_certificate()
    with pytest.raises(TlsCaError, match="TLS_CA_REFUSED"):
        validate_public_ca(initialized.ca_pem, clock.now_utc_ns())
    assert image(store) == before


BASELINE_NOW = 1_798_761_600_000_000_000


def test_actual_bound_default_has_a_vault_owned_portal_issuer(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    clock = ManualClock(BASELINE_NOW)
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
    clock = FakeClock(utc_ns=BASELINE_NOW)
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
