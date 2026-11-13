"""web.sock's device check and protective acts, tls.portal_leaf, PA-2 pins and PEER_PINS, and the
incremental decoder (si-design 4.4; PC2-04, PC2-08, PC2-12, PC2-13; task SI5)."""

import datetime
import gc
import hashlib
import ipaddress
import json
import os
import socket
import stat
import sys
import threading
import time
from collections.abc import Iterator
from pathlib import Path

import pytest
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec, ed25519
from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID

from tests.safebox.gate.fakes import FakeClock
from tests.safebox.gate.wirepeer import lease_for, served
from trader_safebox import fsio
from trader_safebox.gate import bench, decoder, peerauth
from trader_safebox.gate.admission import Admission, AdmissionError
from trader_safebox.gate.peers import socket_policy
from trader_safebox.gate.portal import ISSUE_EVERY_NS, PortalCa, PortalLeaf, build_leaf
from trader_safebox.gate.stops import Stops, UnstableLatch
from trader_safebox.gate.web import Devices, WebActs, serve_web
from trader_safebox.ledger import Ledger, LedgerKind
from trader_safebox.vault.clock import SystemClock
from trader_safebox.wire import Venue

COOKIE = "device-cookie-0123456789abcdef"
CLOCK = SystemClock()
LINUX = pytest.mark.skipif(not hasattr(os, "O_NOFOLLOW") or os.name != "posix", reason="SF-1")


@pytest.fixture
def ledger(tmp_path: Path) -> Iterator[Ledger]:
    found = Ledger(tmp_path / "sbox.db", clock=FakeClock())
    yield found
    found.close()


# --- web.sock --------------------------------------------------------------------------------


def web(tmp_path: Path, ledger: Ledger) -> tuple[Stops, Devices, object]:
    clock = FakeClock()
    stops = Stops(ledger, clock)
    devices = Devices(tmp_path / "sbox.db")
    devices.add(COOKIE, "iphone", clock.now_utc_ns())
    frozen: list[bool] = []
    acts = WebActs(stops, UnstableLatch(None, clock), pass_freeze=lambda: frozen.append(True))
    return stops, devices, serve_web(acts.handlers(), devices, ledger, clock)


def test_no_section_and_no_act_without_a_paired_device(tmp_path: Path, ledger: Ledger) -> None:
    stops, devices, handler = web(tmp_path, ledger)
    with served("web.sock", "sbweb", handler) as sbweb:  # type: ignore[arg-type]
        for verb, args in (("view", {"section": "header"}), ("halt", {})):
            answer = sbweb.ask(verb, {"args": args, "cookie": "a-stolen-or-stale-cookie"})
            assert answer == {"refused": "DEVICE"}
    assert not stops.halted
    reasons = [fields["reason"] for _, fields in ledger.rows(LedgerKind.SECURITY_EVENT)]
    assert reasons == ["DEVICE_MISMATCH", "DEVICE_MISMATCH"]
    devices.close()


def test_his_acts_from_web_sock_with_a_device(tmp_path: Path, ledger: Ledger) -> None:
    stops, devices, handler = web(tmp_path, ledger)
    with served("web.sock", "sbweb", handler) as sbweb:  # type: ignore[arg-type]
        view = sbweb.ask("view", {"args": {"section": "venue", "v": "KRAKEN"}, "cookie": COOKIE})
        assert view is not None
        assert view["venue_switch"] == "STARTED"
        assert sbweb.ask("venue.stop", {"args": {"v": "KRAKEN"}, "cookie": COOKIE}) == {
            "switch": "STOPPED", "v": "KRAKEN",
        }  # fmt: skip
        assert sbweb.ask("halt", {"args": {}, "cookie": COOKIE}) == {"halted": True}
        assert sbweb.ask("si.freeze", {"args": {}, "cookie": COOKIE}) == {"frozen": True}
        rollback = {"args": {"release_id": "rel-9"}, "cookie": COOKIE}
        assert sbweb.ask("release.rollback_parent", rollback) == {
            "release_suspect": "rel-9", "trigger": "R3",
        }  # fmt: skip
        header = sbweb.ask("view", {"args": {"section": "header"}, "cookie": COOKIE})
        assert header == {"available": False, "section": "header"}
        assert sbweb.ask("golive", {"args": {}, "cookie": COOKIE}) is None  # not this task's
    assert stops.halted
    assert stops.frozen
    assert stops.switch(Venue.KRAKEN).value == "STOPPED"
    halt = [fields for _, fields in ledger.rows(LedgerKind.HALT)]
    assert halt == [{"actor": "HUMAN_SAFEBOX", "peer": "sbweb", "verb": "halt"}]
    devices.close()


def test_web_sock_admits_only_sbweb_with_a_pid_in_the_namespace() -> None:
    policy = socket_policy("web.sock")
    assert {peer.uid for peer in policy.peers.values()} == {1012}
    assert all(peer.pid_in_namespace for peer in policy.peers.values())
    admission = Admission("web.sock", peer_auth="uid")
    widening = {"golive", "key.submit", "si.unfreeze", "device.add", "manual.open"}
    assert not widening & socket_policy("sbox.sock").peers[1001].verbs
    assert not widening & socket_policy("sbox.sock").peers[1002].verbs
    assert admission.policy.total_connections == 0  # outside the sbox.sock quotas


# --- tls.portal_leaf -------------------------------------------------------------------------


def make_ca() -> PortalCa:
    key = ec.generate_private_key(ec.SECP256R1())
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "trader-safebox-ca")])
    now = datetime.datetime(2026, 12, 1, tzinfo=datetime.UTC)
    certificate = (
        x509.CertificateBuilder()
        .subject_name(name)
        .issuer_name(name)
        .public_key(key.public_key())
        .serial_number(1)
        .not_valid_before(now)
        .not_valid_after(now + datetime.timedelta(days=3650))
        .add_extension(x509.BasicConstraints(ca=True, path_length=0), critical=True)
        .add_extension(
            x509.NameConstraints(
                permitted_subtrees=[x509.IPAddress(ipaddress.ip_network("172.31.0.2/32"))],
                excluded_subtrees=None,
            ),
            critical=True,
        )
        .sign(key, hashes.SHA256())
    )
    return PortalCa(key, certificate)


def csr(
    key: ec.EllipticCurvePrivateKey | ed25519.Ed25519PrivateKey, cn: str = "evil.example"
) -> str:
    builder = (
        x509.CertificateSigningRequestBuilder()
        .subject_name(x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, cn)]))
        .add_extension(x509.BasicConstraints(ca=True, path_length=None), critical=True)
    )
    algorithm = None if isinstance(key, ed25519.Ed25519PrivateKey) else hashes.SHA256()
    return builder.sign(key, algorithm).public_bytes(serialization.Encoding.PEM).decode()


def test_the_leaf_ignores_the_csr_and_is_built_by_sbox() -> None:
    ca = make_ca()
    now_ns = 1_798_761_600_000_000_000
    leaf = build_leaf(csr(ec.generate_private_key(ec.SECP256R1())), ca, now_ns)
    certificate = x509.load_pem_x509_certificate(leaf.pem.encode())
    assert certificate.subject.rfc4514_string() == "CN=trader-portal"
    san = certificate.extensions.get_extension_for_class(x509.SubjectAlternativeName)
    assert san.value.get_values_for_type(x509.IPAddress) == [ipaddress.ip_address("172.31.0.2")]
    basic = certificate.extensions.get_extension_for_class(x509.BasicConstraints)
    assert basic.critical
    assert basic.value.ca is False
    usage = certificate.extensions.get_extension_for_class(x509.KeyUsage)
    assert usage.critical
    assert usage.value.digital_signature
    assert not usage.value.key_cert_sign
    eku = certificate.extensions.get_extension_for_class(x509.ExtendedKeyUsage)
    assert list(eku.value) == [ExtendedKeyUsageOID.SERVER_AUTH]
    valid = certificate.not_valid_after_utc - certificate.not_valid_before_utc
    assert valid == datetime.timedelta(days=365)
    issued = datetime.datetime.fromtimestamp(now_ns / 1e9, tz=datetime.UTC)
    assert issued - certificate.not_valid_before_utc == datetime.timedelta(minutes=5)
    assert certificate.issuer == ca.certificate.subject
    certificate.verify_directly_issued_by(ca.certificate)


@pytest.mark.parametrize(
    "key", [ec.generate_private_key(ec.SECP384R1()), ed25519.Ed25519PrivateKey.generate()]
)
def test_only_an_ec_p256_key_is_accepted(key: ec.EllipticCurvePrivateKey) -> None:
    ledger = Ledger(Path(":memory:"), clock=FakeClock())
    handler = PortalLeaf(make_ca(), ledger, FakeClock())
    peer, lease = lease_for("sbox.sock", "root")
    assert handler(lease, {"csr_pem": csr(key)}) == {"refused": "CSR"}
    lease.close()
    peer.close()
    ledger.close()


def test_portal_core_and_deploy_are_refused_and_root_once_a_day(ledger: Ledger) -> None:
    for role in ("portal", "core", "deploy"):
        peer, lease = lease_for("sbox.sock", role)
        with pytest.raises(AdmissionError):
            lease.require_verb("tls.portal_leaf")
        lease.close()
        peer.close()
    clock = FakeClock(utc_ns=1_798_761_600_000_000_000)
    handler = PortalLeaf(make_ca(), ledger, clock)
    peer, lease = lease_for("sbox.sock", "root")
    lease.require_verb("tls.portal_leaf")
    first = handler(lease, {"csr_pem": csr(ec.generate_private_key(ec.SECP256R1()))})
    assert first is not None
    assert "leaf_pem" in first
    clock.advance(ISSUE_EVERY_NS - 1)
    again = handler(lease, {"csr_pem": csr(ec.generate_private_key(ec.SECP256R1()))})
    assert again == {"refused": "RATE"}
    (row,) = [fields for _, fields in ledger.rows(LedgerKind.PORTAL_LEAF)]
    assert row["sha256"] == first["sha256"]
    assert not handler.due()
    clock.advance(345 * 24 * 3_600 * 1_000_000_000)
    assert handler.due()
    assert handler.due()
    assert len(ledger.rows(LedgerKind.PORTAL_LEAF_DUE)) == 1
    lease.close()
    peer.close()


# --- PA-2 ------------------------------------------------------------------------------------


def offer(folder: Path, container: str, keys: dict[str, str]) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    data = peerauth._canonical({"container": container, "entries": keys, "format": 1})
    (folder / peerauth.OFFER_NAME).write_bytes(data)


def public_hex(key: ed25519.Ed25519PrivateKey) -> str:
    return (
        key.public_key()
        .public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
        .hex()
    )


@LINUX
def test_offers_are_pinned_once_and_a_changed_key_is_refused_and_freezes_si(
    tmp_path: Path, ledger: Ledger
) -> None:
    trust = tmp_path / "trust"
    trust.mkdir()
    core, attestd = ed25519.Ed25519PrivateKey.generate(), ed25519.Ed25519PrivateKey.generate()
    offer(tmp_path / "vps", "trader-vps", {"core": public_hex(core)})
    offer(tmp_path / "brain", "trader-brain", {"attestd": public_hex(attestd)})
    events: list[str] = []
    table = peerauth.pin_offers(
        trust, [tmp_path / "vps", tmp_path / "brain"], record=ledger.record,
        security_event=events.append,
    )  # fmt: skip
    assert table.key("core") == public_hex(core)
    assert table.seq == 1
    assert stat.S_IMODE((trust / peerauth.PINS_NAME).stat().st_mode) == 0o600
    pinned = [fields["peer_id"] for _, fields in ledger.rows(LedgerKind.PEER_PINNED)]
    assert pinned == ["core", "attestd"]
    other = ed25519.Ed25519PrivateKey.generate()
    offer(tmp_path / "vps", "trader-vps", {"core": public_hex(other)})
    again = peerauth.pin_offers(
        trust, [tmp_path / "vps"], record=ledger.record, security_event=events.append
    )
    assert again.key("core") is None
    assert again.pins["core"].key == public_hex(core)
    assert ledger.rows(LedgerKind.PEER_KEY_CHANGED)
    assert ledger.rows(LedgerKind.SI_FREEZE)
    # A peer of another container in an offer is refused whole.
    offer(tmp_path / "bad", "trader-brain", {"core": public_hex(other)})
    with pytest.raises(fsio.FsioRefusedError):  # SF-1's verifier refuses the copy
        peerauth.pin_offers(
            trust, [tmp_path / "bad"], record=ledger.record, security_event=events.append
        )


@LINUX
def test_the_entrypoint_writes_owner_only_keys_and_a_0644_offer(tmp_path: Path) -> None:
    homes = {"core": tmp_path / "home-core", "portal": tmp_path / "home-portal"}
    for home in homes.values():
        home.mkdir(mode=0o700)
    folder = tmp_path / "offer"
    folder.mkdir(mode=0o755)
    made = peerauth.write_offer("trader-vps", homes, folder, security_event=lambda _c: None)
    assert set(made.entries) == {"core", "portal"}
    offer_stat = (folder / peerauth.OFFER_NAME).stat()
    assert stat.S_IMODE(offer_stat.st_mode) == 0o644  # no peer uid can write it
    for home in homes.values():
        info = (home / peerauth.KEY_NAME).stat()
        assert stat.S_IMODE(info.st_mode) == 0o600
        assert stat.S_IMODE(home.stat().st_mode) == 0o700  # core cannot write another's home
    assert peerauth.parse_offer((folder / peerauth.OFFER_NAME).read_bytes()) == made


def test_the_handshake_binds_a_connection_to_its_pinned_peer_id() -> None:
    core = ed25519.Ed25519PrivateKey.generate()
    table = peerauth.PinTable({"core": peerauth.Pin("trader-vps", public_hex(core))}, 1)
    path = "/run/trader-sbox/sbox.sock"
    nonce = peerauth.new_nonce()
    raw = core.private_bytes_raw()
    good = peerauth.hello(raw, nonce, path, "core")
    assert peerauth.verify_hello(table, nonce, path, good) == "core"
    for bad in (
        peerauth.hello(raw, peerauth.new_nonce(), path, "core"),  # another nonce
        peerauth.hello(raw, nonce, "/run/trader-attest/attest.sock", "core"),  # another socket
        peerauth.hello(
            ed25519.Ed25519PrivateKey.generate().private_bytes_raw(), nonce, path, "core"
        ),
        peerauth.hello(raw, nonce, path, "portal"),  # an unpinned peer id
    ):
        with pytest.raises(peerauth.PeerAuthError):
            peerauth.verify_hello(table, nonce, path, bad)
    refused = peerauth.PinTable(table.pins, 1, frozenset({"core"}))
    with pytest.raises(peerauth.PeerAuthError):
        peerauth.verify_hello(refused, nonce, path, good)


@pytest.mark.skipif(not hasattr(socket, "SO_PEERCRED"), reason="Linux sockets")
def test_pa2_admission_reads_only_the_signed_hello_then_binds_the_role() -> None:
    core = ed25519.Ed25519PrivateKey.generate()
    table = peerauth.PinTable({"core": peerauth.Pin("trader-vps", public_hex(core))}, 1)
    path = "/run/trader-sbox/sbox.sock"
    admission = Admission("sbox.sock", peer_auth="key", pins=table, address=path, clock=CLOCK)
    listener = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    address = "\0si5c-pa2-" + os.urandom(6).hex()
    listener.bind(address)
    listener.listen(1)
    client = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)

    def peer() -> None:
        client.connect(address)
        nonce = client.recv(peerauth.NONCE_BYTES)
        client.sendall(peerauth.hello(core.private_bytes_raw(), nonce, path, "core"))

    thread = threading.Thread(target=peer)
    thread.start()
    raw, _ = listener.accept()
    lease = admission.accept(raw)
    thread.join(5)
    assert lease.role == "core"
    lease.close()
    client.close()
    listener.close()
    with pytest.raises(AdmissionError, match="SO_PEERCRED"):
        Admission(
            "web.sock",
            peer_auth="key",
            pins=table,
            address="/run/sbox-local/web.sock",
            clock=CLOCK,
        )
    with pytest.raises(AdmissionError, match="clock"):
        Admission("sbox.sock", peer_auth="key", pins=table, address=path)


@pytest.mark.skipif(not hasattr(socket, "SO_PEERCRED"), reason="Linux sockets")
def test_pa2_a_hello_trickled_a_byte_at_a_time_is_refused_at_one_frame_deadline() -> None:
    """One absolute deadline for the whole hello: a byte every 0.1 s (inside any per-read
    timeout) is refused once the frame deadline is over, never admitted 8 s later."""
    core = ed25519.Ed25519PrivateKey.generate()
    table = peerauth.PinTable({"core": peerauth.Pin("trader-vps", public_hex(core))}, 1)
    path = "/run/trader-sbox/sbox.sock"
    admission = Admission("sbox.sock", peer_auth="key", pins=table, address=path, clock=CLOCK)
    deadline_ns = socket_policy("sbox.sock").frame_deadline_ms * 1_000_000
    listener = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    address = "\0si5c-pa2-" + os.urandom(6).hex()
    listener.bind(address)
    listener.listen(1)
    client = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    done = threading.Event()

    def trickle() -> None:
        client.connect(address)
        nonce = client.recv(peerauth.NONCE_BYTES)
        for byte in peerauth.hello(core.private_bytes_raw(), nonce, path, "core"):
            if done.wait(0.1):
                return
            try:
                client.send(bytes([byte]))
            except OSError:
                return

    thread = threading.Thread(target=trickle)
    thread.start()
    raw, _ = listener.accept()
    started = CLOCK.monotonic_ns()
    try:
        with pytest.raises(AdmissionError):
            admission.accept(raw)
        elapsed = CLOCK.monotonic_ns() - started
    finally:
        done.set()
        thread.join(5)
        client.close()
        listener.close()
    assert elapsed < deadline_ns + 500_000_000, elapsed  # 1 s, plus scheduling slack
    assert admission.connection_count == 0


def test_sictl_refuses_a_bad_signature_or_a_lower_seq() -> None:
    approval = ed25519.Ed25519PrivateKey.generate()
    public = approval.public_key().public_bytes(
        serialization.Encoding.Raw, serialization.PublicFormat.Raw
    )
    core = ed25519.Ed25519PrivateKey.generate()
    table = peerauth.PinTable({"core": peerauth.Pin("trader-vps", public_hex(core))}, 4)
    statement = peerauth.export_peer_pins(table, approval.sign)
    assert peerauth.verify_peer_pins(statement, public, 4).pins == table.pins
    with pytest.raises(peerauth.PeerPinsError, match="lower seq"):
        peerauth.verify_peer_pins(statement, public, 5)
    forged = peerauth.export_peer_pins(table, ed25519.Ed25519PrivateKey.generate().sign)
    with pytest.raises(peerauth.PeerPinsError, match="bad signature"):
        peerauth.verify_peer_pins(forged, public, 0)
    tampered = statement.replace(b'"seq":4', b'"seq":9')
    with pytest.raises(peerauth.PeerPinsError, match="bad signature"):
        peerauth.verify_peer_pins(tampered, public, 0)


# --- the incremental decoder -------------------------------------------------------------------


@pytest.fixture
def earlier_garbage_collected() -> None:
    """A reload runs gc.collect (PC2-12): what earlier tests of the session left unclosed is
    collected here first, so its finalizer warnings are not reported against this test."""
    hook = sys.unraisablehook
    sys.unraisablehook = lambda _unraisable: None
    try:
        gc.collect()
    finally:
        sys.unraisablehook = hook


def test_the_decoder_keeps_the_fields_and_yields_every_0_3_ms() -> None:
    pauses: list[int] = []
    times = iter(range(0, 10**12, 100_000))  # every reading advances 0.1 ms
    rows = decoder.decode_array(
        bench.exchange_info_document(300),
        ("symbols",),
        frozenset({"symbol", "status"}),
        pause=lambda: pauses.append(1),
        clock=lambda: next(times),
    )
    assert len(rows) == 300
    assert rows[0] == {"symbol": "S0USDT", "status": "TRADING"}
    assert len(pauses) >= 100  # one yield per <= 0.3 ms of (virtual) decoding


class RunQueueWait:
    """How long this thread has waited on a run queue (Linux schedstat field 2, run_delay, ns):
    ready to run but kept off the CPU by the OS, so no decoding happens in that time. It reads 0
    where the kernel does not report it (another OS, no CONFIG_SCHED_INFO): nothing is then
    taken off a wall interval."""

    def __init__(self) -> None:
        try:
            self._fd = os.open("/proc/thread-self/schedstat", os.O_RDONLY)
        except OSError:
            self._fd = -1

    def _read(self) -> int:
        return int(os.pread(self._fd, 128, 0).split()[1]) if self._fd >= 0 else 0

    def stamp(self) -> tuple[int, int]:
        """(monotonic ns, run-queue wait ns) with no wait between the two: a wait that ends
        while the clock is read changes the counter around it, and the pair is read again."""
        while True:
            before = self._read()
            now = CLOCK.monotonic_ns()
            if self._read() == before:
                return now, before

    def close(self) -> None:
        if self._fd >= 0:
            os.close(self._fd)


class _DecoderObservation:
    def __init__(self, data: bytes, waits: RunQueueWait) -> None:
        self.original_raw = decoder._DECODER.raw_decode
        self.raw_spans: list[tuple[int, int | None, int, int, int, int]] = []
        self.spans_at_pause: list[int] = []
        self.cpu_at_pause: list[int] = []
        self.overhead = 0
        self.fixture_bytes = len(data)
        self.fixture_sha256 = hashlib.sha256(data).hexdigest()
        self.schedstat_available = waits._fd >= 0

    def raw_decode(self, document: str, at: int = 0) -> tuple[object, int]:
        wall_before = CLOCK.monotonic_ns()
        cpu_before = time.thread_time_ns()
        end: int | None = None
        try:
            result = self.original_raw(document, at)
            end = result[1]
            return result
        finally:
            cpu_after = time.thread_time_ns()
            wall_after = CLOCK.monotonic_ns()
            if len(self.raw_spans) >= decoder.MAX_ELEMENTS + 64:
                raise RuntimeError("decoder diagnostic DATA cap reached")
            self.raw_spans.append((at, end, wall_before, wall_after, cpu_before, cpu_after))
            self.overhead += CLOCK.monotonic_ns() - wall_after

    def pause_ended(self) -> None:
        begin = CLOCK.monotonic_ns()
        self.spans_at_pause.append(len(self.raw_spans))
        self.cpu_at_pause.append(time.thread_time_ns())
        self.overhead += CLOCK.monotonic_ns() - begin

    def worst(self, held: list[int], queued: list[int], index: int) -> dict[str, object]:
        # The original oracle excludes interval zero; CPU endpoints use that same selection.
        assert index >= 1
        left, right = self.spans_at_pause[index - 1], self.spans_at_pause[index]
        interval = self.raw_spans[left:right]
        raw_worst = max(interval, key=lambda item: item[3] - item[2]) if interval else None
        return {
            "held_ns": held[index],
            "queued_ns": queued[index],
            "interval_cpu_ns": self.cpu_at_pause[index] - self.cpu_at_pause[index - 1],
            "raw_call_range": [left, right],
            "raw_count": len(interval),
            "raw_sum_wall_ns": sum(item[3] - item[2] for item in interval),
            "raw_sum_cpu_ns": sum(item[5] - item[4] for item in interval),
            "cursor_span": [interval[0][0], interval[-1][1]] if interval else None,
            "worst_raw_span": raw_worst,
        }

    def report(
        self, held: list[int], queued: list[int], capsys: pytest.CaptureFixture[str]
    ) -> None:
        longest = max(range(1, len(held)), key=held.__getitem__) if len(held) > 1 else None
        detail: dict[str, object] = {
            "kind": "DECODER_OBSERVATION_ONLY_NOT_ACCEPTANCE",
            "base_source": "87f50ba019a0009a2b7a22f5ccf69b3fd6954cc9",
            "fixture_bytes": self.fixture_bytes,
            "fixture_sha256": self.fixture_sha256,
            "schedstat_fd_available": self.schedstat_available,
            "pauses": len(held),
            "raw_calls": len(self.raw_spans),
            "worst_interval": longest,
            "measured_append_overhead_ns": self.overhead,
            "overhead_note": (
                "Clock calls, wrapper dispatch and instrumentation scheduling "
                "effects are additional, not subtracted."
            ),
        }
        if longest is not None:
            detail.update(self.worst(held, queued, longest))
        with capsys.disabled():
            sys.stdout.write("IMAGE67_DECODER_DIAG " + json.dumps(detail, sort_keys=True) + "\n")
            sys.stdout.flush()


@pytest.mark.usefixtures("earlier_garbage_collected")
def test_the_longest_hold_of_a_reload_stays_far_below_a_whole_document_load(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """A hold is the wall time between two yields less the run-queue wait inside it (TRAIN6D
    leg B, a loaded laptop: one 9.1 ms interval among 0.3 ms ones matched the run-queue-wait
    signature of the diagnosis; host steal, which WSL2 does not report, cannot be ruled out for
    that one interval, so full gates run on a quiet laptop). Everything else counts: the CPU
    work, and a wait made with the GIL held, sleeping, blocked or faulting."""
    data = bench.exchange_info_document()
    waits = RunQueueWait()
    held: list[int] = []
    queued: list[int] = []
    observation = _DecoderObservation(data, waits)
    last = [waits.stamp()]

    def pause() -> None:
        now, waited = waits.stamp()
        queued.append(waited - last[0][1])
        held.append(now - last[0][0] - queued[-1])
        last[0] = (now, waited)
        observation.pause_ended()

    try:
        with monkeypatch.context() as observed:
            observed.setattr(decoder._DECODER, "raw_decode", observation.raw_decode)
            decoder.decode_array(
                data, ("symbols",), frozenset({"symbol"}), pause=pause, reload=True
            )
    finally:
        waits.close()
        observation.report(held, queued, capsys)
    assert len(held) > 10, "the decoder never yielded"
    # The first interval holds the plan's gc.collect before a reload; every later one is
    # pure decoding between two yields: each GIL hold stays bounded (PC2-12).
    longest = max(range(1, len(held)), key=held.__getitem__)
    assert held[longest] < 5_000_000, (held[longest], queued[longest])


@pytest.mark.skipif(sys.platform != "linux", reason="sbox runs on Linux; the yield waits there")
@pytest.mark.usefixtures("earlier_garbage_collected")
def test_a_reload_hands_the_gil_to_a_waiting_writer_at_its_yields() -> None:
    """PC2-12: a write thread runs DURING a reload, not after it. The writer stands in for a
    gate.write: each turn is a system call that releases the GIL and then needs it back. A yield
    that does not block (os.sched_yield) let the decoder take the GIL back every time, so a write
    waited out the whole exchangeInfo reload (SI5 Perf, 23-36 ms)."""
    data = bench.exchange_info_document()
    decoding = threading.Event()
    finished = threading.Event()
    turns: list[int] = []
    yields: list[int] = []
    read_end, write_end = os.pipe()

    def writer() -> None:
        while not finished.is_set():
            os.write(write_end, b"x")
            os.read(read_end, 1)
            if decoding.is_set():
                turns.append(1)

    def pause() -> None:
        yields.append(1)
        decoder.yield_gil()

    thread = threading.Thread(target=writer, name="writer")
    previous = sys.getswitchinterval()
    sys.setswitchinterval(0.001)  # as sbx sets it
    thread.start()
    try:
        decoding.set()
        decoder.decode_array(data, ("symbols",), frozenset({"symbol"}), pause=pause, reload=True)
        decoding.clear()
    finally:
        finished.set()
        thread.join(10)
        sys.setswitchinterval(previous)
        os.close(read_end)
        os.close(write_end)
    assert len(yields) > 20
    assert len(turns) >= len(yields) // 4, (len(turns), len(yields))


@pytest.mark.usefixtures("earlier_garbage_collected")
def test_a_reload_freezes_its_new_table_before_collection_resumes() -> None:
    """PC2-12 gc.freeze during a reload: the new table is frozen while collection is still off,
    so the first collection after the reload does not scan it with the GIL held."""
    data = bench.exchange_info_document(300)
    gc.collect()
    gc.freeze()
    try:
        before = gc.get_freeze_count()
        rows = decoder.decode_array(
            data, ("symbols",), frozenset({"symbol", "filters"}), pause=lambda: None, reload=True
        )
        assert len(rows) == 300
        # every kept row holds a filters list, a tracked object: all of them are frozen now
        assert gc.get_freeze_count() - before >= len(rows)
    finally:
        gc.unfreeze()


@pytest.mark.parametrize(
    "data",
    [b'{"symbols":[{"a":1,"a":2}]}', b'{"symbols":[NaN]}', b'{"symbols":[1]}', b'{"x":[]}'],
)
def test_the_decoder_refuses_a_bad_document_whole(data: bytes) -> None:
    with pytest.raises(decoder.DecodeError):
        decoder.decode_array(data, ("symbols",), frozenset({"a"}))


def test_the_decoder_reads_a_top_level_and_a_nested_array() -> None:
    market = decoder.decode_array(bench.market_document(5), (), frozenset({"symbol"}))
    assert [row["symbol"] for row in market] == [f"S{i}USDT" for i in range(5)]
    nested = b'{"retCode":0,"result":{"category":"linear","list":[{"symbol":"X","q":"1.5"}]}}'
    assert decoder.decode_array(nested, ("result", "list"), frozenset({"q"})) == [{"q": "1.5"}]
