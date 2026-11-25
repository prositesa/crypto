"""Linux synthetic DATA through real vault, certificates and held-directory IO.

The private held-FD seam exercises the shared filesystem transaction without
claiming Root admission, production ancestry, device trust or native activation.
Every key made here belongs only to this isolated synthetic test dataset.
"""

from __future__ import annotations

# ruff: noqa: INP001 -- Existing standalone deployment test namespace.
import datetime
import errno
import hashlib
import ipaddress
import json
import os
import ssl
import stat
from dataclasses import dataclass
from typing import TYPE_CHECKING

import pytest
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID
from deploy.router import safebox_tls as files
from tests.safebox.vault.writer_support import ManualClock
from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS

from trader_safebox.approve import web
from trader_safebox.ledger import Ledger, LedgerKind
from trader_safebox.vault.clock import SystemClock
from trader_safebox.vault.filekeys import FileKeys
from trader_safebox.vault.filevault import FileVault
from trader_safebox.vault.secret import Secret
from trader_safebox.vault.state_binding import InitIntent, genesis_fields, write_binding
from trader_safebox.vault.subkeys import derive
from trader_safebox.vault.tls_ca import ENTRIES, TlsCa, TlsCaError, TlsInitRequest
from trader_safebox.vault.tls_owner import decode_request, encode_result
from trader_safebox.vault.vaultkey import VaultKey

if TYPE_CHECKING:
    from collections.abc import Mapping
    from pathlib import Path

    from trader_safebox.vault.clock import Clock

STATE_ID = "0123456789abcdef0123456789abcdef"
INTENT_SHA = hashlib.sha256(b"synthetic held Root TLS intent DATA").hexdigest()
WAIT_NS = FUNCTIONAL_JOURNAL_WAIT_MS * 1_000_000
NS_PER_SECOND = 1_000_000_000


@dataclass
class Store:
    directory: Path
    material: FileKeys
    clock: Clock
    vault: FileVault


def make_store(path: Path, clock: Clock, *, bound: bool = True) -> Store:
    """Build the original authenticated binding through its real ledger writer."""
    path.mkdir(mode=0o700)
    with VaultKey(b"T" * 32) as master:
        material = FileKeys(derive(master), None, ())
    vault = FileVault.create(
        str(path), material, expected_uid=os.getuid(), namespace="trader", clock=clock
    )
    with Secret(b"synthetic imported prior entry DATA") as value:
        vault.store("example", value)
    if bound:
        intent = InitIntent(STATE_ID, "1" * 64, "2" * 64)
        ledger = Ledger(path / "sbox.db", clock=clock)
        try:
            ledger.record(LedgerKind.SBOX_INIT, genesis_fields(intent))
            write_binding(vault, ledger, intent)
        finally:
            ledger.close()
    return Store(path, material, clock, vault)


@pytest.fixture
def store(tmp_path: Path) -> Store:
    return make_store(tmp_path / "vault", SystemClock())


@pytest.fixture
def directory(tmp_path: Path) -> Path:
    target = tmp_path / "synthetic-root-tls"
    target.mkdir(mode=0o700)
    return target


def public_csr(*, wrong_curve: bool = False) -> str:
    curve = ec.SECP384R1() if wrong_curve else ec.SECP256R1()
    key = ec.generate_private_key(curve)
    # Hostile subject/extensions are public request DATA, never issuance policy.
    csr = (
        x509.CertificateSigningRequestBuilder()
        .subject_name(x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "foreign.example")]))
        .add_extension(x509.BasicConstraints(ca=True, path_length=None), critical=True)
        .add_extension(
            x509.SubjectAlternativeName([x509.DNSName("foreign.example")]), critical=False
        )
        .sign(key, hashes.SHA256())
    )
    return csr.public_bytes(serialization.Encoding.PEM).decode("ascii")


def request(csr: str) -> TlsInitRequest:
    return TlsInitRequest(STATE_ID, INTENT_SHA, csr)


def image(store: Store) -> bytes:
    return (store.directory / "vault.tv1").read_bytes()


def test_ca_and_sbweb_have_original_fixed_profile_and_calendar_lifetime(tmp_path: Path) -> None:
    issued = datetime.datetime(2080, 2, 29, 12, tzinfo=datetime.UTC)
    clock = ManualClock(int(issued.timestamp()) * NS_PER_SECOND)
    owned = make_store(tmp_path / "vault", clock)
    csr = public_csr()
    result = TlsCa(owned.vault, clock).initialize(request(csr))
    ca = x509.load_pem_x509_certificate(result.ca_pem.encode("ascii"))
    leaf = x509.load_pem_x509_certificate(result.certificate_pem.encode("ascii"))
    before = issued - datetime.timedelta(minutes=5)
    assert ca.not_valid_before_utc == leaf.not_valid_before_utc == before
    assert ca.not_valid_after_utc == before.replace(year=2100, day=28)
    assert leaf.not_valid_after_utc - before == datetime.timedelta(days=365)
    ca.verify_directly_issued_by(ca)
    leaf.verify_directly_issued_by(ca)
    constraints = ca.extensions.get_extension_for_class(x509.NameConstraints)
    assert constraints.critical
    assert constraints.value.permitted_subtrees == [
        x509.IPAddress(ipaddress.ip_network("172.31.0.0/16")),
        x509.IPAddress(ipaddress.ip_network("10.77.0.0/24")),
    ]
    assert constraints.value.excluded_subtrees is None
    san = leaf.extensions.get_extension_for_class(x509.SubjectAlternativeName)
    assert list(san.value) == [x509.IPAddress(ipaddress.ip_address("172.31.2.2"))]
    basic = leaf.extensions.get_extension_for_class(x509.BasicConstraints)
    assert basic.critical
    assert not basic.value.ca
    usage = leaf.extensions.get_extension_for_class(x509.KeyUsage)
    assert usage.critical
    assert usage.value.digital_signature
    assert not usage.value.key_cert_sign
    assert not usage.value.key_encipherment
    eku = leaf.extensions.get_extension_for_class(x509.ExtendedKeyUsage)
    assert list(eku.value) == [ExtendedKeyUsageOID.SERVER_AUTH]
    assert (
        result.csr_sha256
        == hashlib.sha256(
            x509.load_pem_x509_csr(csr.encode("ascii")).public_bytes(serialization.Encoding.DER)
        ).hexdigest()
    )


def test_one_vault_cas_then_identical_resume_preserves_leaf_and_ciphertext(store: Store) -> None:
    asked = request(public_csr())
    generation = store.vault.generation()
    first = TlsCa(store.vault, store.clock).initialize(asked)
    assert first.created
    assert first.vault_generation == generation + 1
    assert all(store.vault.exists(name) for name in ENTRIES)
    before = image(store)
    reopened = FileVault.open(
        str(store.directory),
        store.material,
        expected_uid=os.getuid(),
        namespace="trader",
        clock=store.clock,
    )
    resumed = TlsCa(reopened, store.clock).initialize(asked)
    assert not resumed.created
    assert resumed.vault_generation == first.vault_generation
    assert resumed.ca_pem == first.ca_pem
    assert resumed.certificate_pem == first.certificate_pem
    assert resumed.csr_sha256 == first.csr_sha256
    assert image(store) == before


@pytest.mark.parametrize("case", ["malformed", "wrong_curve", "foreign_state", "unbound"])
def test_invalid_or_unbound_first_request_refuses_without_vault_write(
    tmp_path: Path, case: str
) -> None:
    owned = make_store(tmp_path / "vault", SystemClock(), bound=case != "unbound")
    csr = (
        "SYNTHETIC MALFORMED CSR DATA"
        if case == "malformed"
        else public_csr(wrong_curve=case == "wrong_curve")
    )
    asked = TlsInitRequest("f" * 32 if case == "foreign_state" else STATE_ID, INTENT_SHA, csr)
    before, generation = image(owned), owned.vault.generation()
    with pytest.raises(TlsCaError, match=r"^TLS_CA_REFUSED$"):
        TlsCa(owned.vault, owned.clock).initialize(asked)
    assert image(owned) == before
    assert owned.vault.generation() == generation
    assert not any(owned.vault.exists(name) for name in ENTRIES)


@pytest.mark.parametrize("changed", ["state", "intent", "csr"])
def test_complete_vault_never_reissues_for_a_changed_request(store: Store, changed: str) -> None:
    asked = request(public_csr())
    TlsCa(store.vault, store.clock).initialize(asked)
    other = TlsInitRequest(
        "f" * 32 if changed == "state" else asked.state_id,
        "e" * 64 if changed == "intent" else asked.intent_sha256,
        public_csr() if changed == "csr" else asked.csr_pem,
    )
    before, generation = image(store), store.vault.generation()
    with pytest.raises(TlsCaError, match=r"^TLS_CA_REFUSED$"):
        TlsCa(store.vault, store.clock).initialize(other)
    assert image(store) == before
    assert store.vault.generation() == generation


@pytest.mark.parametrize("missing", ENTRIES)
def test_partial_authenticated_vault_refuses_without_recreation(store: Store, missing: str) -> None:
    asked = request(public_csr())
    TlsCa(store.vault, store.clock).initialize(asked)
    store.vault.delete(missing)
    before, generation = image(store), store.vault.generation()
    with pytest.raises(TlsCaError, match=r"^TLS_CA_REFUSED$"):
        TlsCa(store.vault, store.clock).initialize(asked)
    assert image(store) == before
    assert store.vault.generation() == generation
    assert not store.vault.exists(missing)


class DataExchange:
    """Public DATA adapter into real crypto/vault, never native admission evidence."""

    def __init__(self, store: Store, directory: Path, *, lose_reply: bool = False) -> None:
        self.store, self.directory, self.lose_reply = store, directory, lose_reply
        self.payloads: list[dict[str, object]] = []
        self.replies: list[Mapping[str, object]] = []

    def initialize(
        self, payload: Mapping[str, object], descriptors: tuple[int, ...], *, deadline_ns: int
    ) -> Mapping[str, object]:
        assert descriptors == ()  # No artificial Root metadata/admission is manufactured.
        assert deadline_ns > SystemClock().monotonic_ns()
        asked = decode_request(payload)
        # The persisted CSR precedes even the first real vault effect.
        assert (self.directory / "csr.pem").read_text(encoding="ascii") == asked.csr_pem
        self.payloads.append(dict(payload))
        result = TlsCa(self.store.vault, self.store.clock).initialize(asked)
        reply = encode_result(asked, result)
        self.replies.append(reply)
        if self.lose_reply:
            self.lose_reply = False
            raise ConnectionError("SYNTHETIC_REPLY_LOST")
        return reply


def run_files(
    directory: Path, exchange: DataExchange, *, state_id: str = STATE_ID
) -> files.TlsSetupResult:
    """Own actual directory FDs below pytest DATA; production opens its fixed ancestry."""
    descriptor = os.open(directory, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC)
    try:
        held = files._Directory.from_fd(descriptor, owner=(os.getuid(), os.getgid()))
    finally:
        os.close(descriptor)
    try:
        return files._initialize_held(
            held,
            exchange,
            (),
            state_id=state_id,
            intent_sha256=INTENT_SHA,
            deadline_ns=SystemClock().monotonic_ns() + WAIT_NS,
        )
    finally:
        held.close()


def census(directory: Path) -> dict[str, tuple[tuple[int, ...], bytes | str]]:
    observed: dict[str, tuple[tuple[int, ...], bytes | str]] = {}
    for path in directory.iterdir():
        info = path.lstat()
        observed[path.name] = (
            (
                info.st_dev,
                info.st_ino,
                info.st_mode,
                info.st_uid,
                info.st_gid,
                info.st_nlink,
                info.st_size,
                info.st_mtime_ns,
                info.st_ctime_ns,
            ),
            path.read_bytes() if stat.S_ISREG(info.st_mode) else str(path.readlink()),
        )
    return observed


def test_lost_reply_resumes_same_persisted_csr_key_leaf_and_one_vault_commit(
    store: Store, directory: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    exchange = DataExchange(store, directory, lose_reply=True)
    generation = store.vault.generation()
    with pytest.raises(ConnectionError, match=r"^SYNTHETIC_REPLY_LOST$"):
        run_files(directory, exchange)
    assert {path.name for path in directory.iterdir()} == {"setup.json", "key.pem", "csr.pem"}
    before = census(directory)
    committed = image(store)
    assert store.vault.generation() == generation + 1
    result = run_files(directory, exchange)
    assert image(store) == committed
    assert store.vault.generation() == generation + 1
    assert exchange.payloads[0] == exchange.payloads[1]
    assert exchange.replies[0] == exchange.replies[1]
    assert all(census(directory)[name] == value for name, value in before.items())
    assert result.certificate_sha256 == exchange.replies[0]["certificate_sha256"]
    assert {path.name: stat.S_IMODE(path.stat().st_mode) for path in directory.iterdir()} == {
        "setup.json": 0o400,
        "key.pem": 0o600,
        "csr.pem": 0o400,
        "ca.pem": 0o400,
        "cert.pem": 0o400,
    }
    context = web.server_context(directory / "cert.pem", directory / "key.pem")
    assert context.verify_mode == ssl.CERT_NONE  # Original sbweb is server TLS, not browser mTLS.
    captured = capsys.readouterr()
    public_output = json.dumps(exchange.payloads + list(exchange.replies)) + repr(result)
    assert "PRIVATE KEY" not in public_output + captured.out + captured.err
    assert (directory / "key.pem").read_text(encoding="ascii") not in public_output


@pytest.mark.parametrize("missing", [("cert.pem",), ("ca.pem",), ("ca.pem", "cert.pem")])
def test_missing_public_files_resume_identical_vault_material(
    store: Store, directory: Path, missing: tuple[str, ...]
) -> None:
    exchange = DataExchange(store, directory)
    result = run_files(directory, exchange)
    preserved = {name: (directory / name).read_bytes() for name in ("key.pem", "csr.pem")}
    certificates = {name: (directory / name).read_bytes() for name in ("ca.pem", "cert.pem")}
    before = image(store)
    for name in missing:
        (directory / name).unlink()
    assert run_files(directory, exchange) == result
    assert image(store) == before
    assert all((directory / name).read_bytes() == raw for name, raw in preserved.items())
    assert all((directory / name).read_bytes() == raw for name, raw in certificates.items())


def test_interrupted_pending_link_of_the_same_inode_resumes(store: Store, directory: Path) -> None:
    exchange = DataExchange(store, directory)
    result = run_files(directory, exchange)
    key = directory / "key.pem"
    identity = (key.stat().st_dev, key.stat().st_ino, key.read_bytes())
    os.link(key, directory / "key.pem.pending")
    before = image(store)
    assert key.stat().st_nlink == 2
    assert run_files(directory, exchange) == result
    assert (key.stat().st_dev, key.stat().st_ino, key.read_bytes()) == identity
    assert key.stat().st_nlink == 1
    assert not (directory / "key.pem.pending").exists()
    assert image(store) == before


@pytest.mark.parametrize(
    "foreign",
    [
        "entry",
        "state",
        "certificate",
        "hardlink",
        "mode",
        "key_missing",
        "csr_missing",
        "csr_trailing",
        "incomplete_pending",
    ],
)
def test_foreign_or_changed_files_refuse_without_overwrite(
    store: Store, directory: Path, tmp_path: Path, foreign: str
) -> None:
    exchange = DataExchange(store, directory)
    run_files(directory, exchange)
    if foreign == "entry":
        (directory / "unknown").write_bytes(b"foreign public DATA")
    elif foreign == "certificate":
        certificate = directory / "cert.pem"
        certificate.chmod(0o600)
        certificate.write_bytes(b"foreign certificate DATA")
        certificate.chmod(0o400)
    elif foreign == "hardlink":
        os.link(directory / "key.pem", tmp_path / "unknown-key-link")
    elif foreign == "mode":
        (directory / "key.pem").chmod(0o644)
    elif foreign == "key_missing":
        (directory / "key.pem").unlink()
    elif foreign == "csr_missing":
        (directory / "csr.pem").unlink()
    elif foreign == "csr_trailing":
        public = directory / "csr.pem"
        public.chmod(0o600)
        public.write_bytes(public.read_bytes() + b"TRAILING_SYNTHETIC_PUBLIC_DATA")
        public.chmod(0o400)
    elif foreign == "incomplete_pending":
        pending = directory / "key.pem.pending"
        pending.write_bytes(b"INCOMPLETE_SYNTHETIC_WRITE_DATA")
        pending.chmod(0o600)
    before, stored = census(directory), image(store)
    calls = len(exchange.payloads)
    with pytest.raises(files.TlsSetupRefused):
        run_files(directory, exchange, state_id="f" * 32 if foreign == "state" else STATE_ID)
    assert census(directory) == before
    assert image(store) == stored
    if foreign != "certificate":
        assert len(exchange.payloads) == calls


def test_key_symlink_is_refused_by_actual_nofollow_open_without_touching_target(
    store: Store, directory: Path, tmp_path: Path
) -> None:
    exchange = DataExchange(store, directory)
    run_files(directory, exchange)
    key = directory / "key.pem"
    target = tmp_path / "foreign-key"
    target.write_bytes(key.read_bytes())
    target.chmod(0o600)
    key.unlink()
    key.symlink_to(target)
    before, stored, target_bytes = census(directory), image(store), target.read_bytes()
    calls = len(exchange.payloads)
    with pytest.raises(OSError, match=r"\[Errno 40\]") as caught:
        run_files(directory, exchange)
    assert caught.value.errno == errno.ELOOP
    assert len(exchange.payloads) == calls
    assert census(directory) == before
    assert image(store) == stored
    assert target.read_bytes() == target_bytes


@pytest.mark.parametrize(
    "field",
    ["csr_sha256", "ca_sha256", "certificate_sha256", "not_after_ns", "ca_pem", "certificate_pem"],
)
def test_bad_public_reply_is_not_published_and_same_real_commit_can_resume(
    store: Store, directory: Path, field: str
) -> None:
    class ChangedPublicReply(DataExchange):
        def initialize(
            self, payload: Mapping[str, object], descriptors: tuple[int, ...], *, deadline_ns: int
        ) -> Mapping[str, object]:
            good = super().initialize(payload, descriptors, deadline_ns=deadline_ns)
            changed = dict(good)
            if field in {"ca_pem", "certificate_pem"}:
                value = changed[field]
                assert isinstance(value, str)
                changed[field] = value + "TRAILING_SYNTHETIC_PUBLIC_DATA"
            elif field == "not_after_ns":
                value = changed[field]
                assert isinstance(value, int)
                changed[field] = value + NS_PER_SECOND
            else:
                changed[field] = "0" * 64
            return changed

    bad = ChangedPublicReply(store, directory)
    generation = store.vault.generation()
    with pytest.raises(files.TlsSetupRefused, match=r"^TLS_SETUP_REPLY$"):
        run_files(directory, bad)
    assert {path.name for path in directory.iterdir()} == {"setup.json", "key.pem", "csr.pem"}
    assert store.vault.generation() == generation + 1
    committed = image(store)
    good = DataExchange(store, directory)
    result = run_files(directory, good)
    assert result.certificate_sha256 == good.replies[0]["certificate_sha256"]
    assert good.payloads[0] == bad.payloads[0]
    assert store.vault.generation() == generation + 1
    assert image(store) == committed
