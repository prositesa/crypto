"""L4 probe: OpenSSL subject-hash names and the SSL_CERT_FILE / SSL_CERT_DIR positive controls."""
import hashlib
import os
import shutil
import ssl
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, "/work")
from cryptography import x509  # noqa: E402
from tests.contract.transport.tls_material import loopback_names, make_ca, make_server_certificate  # noqa: E402


def der_content(der: bytes) -> bytes:
    assert der[0] == 0x30
    if der[1] < 0x80:
        return der[2:]
    n = der[1] & 0x7F
    return der[2 + n:]


def subject_hash(cert) -> str:
    digest = hashlib.sha1(der_content(cert.subject.public_bytes()), usedforsecurity=False).digest()
    return f"{int.from_bytes(digest[:4], 'little'):08x}"


def handshake(client: ssl.SSLContext, server: ssl.SSLContext) -> str:
    cin, cout, sin, sout = ssl.MemoryBIO(), ssl.MemoryBIO(), ssl.MemoryBIO(), ssl.MemoryBIO()
    c = client.wrap_bio(cin, cout, server_hostname="127.0.0.1")
    s = server.wrap_bio(sin, sout, server_side=True)
    done = {"c": False, "s": False}
    for _ in range(10):
        for name, obj, bio_in, peer_out in (("c", c, cin, sout), ("s", s, sin, cout)):
            if done[name]:
                continue
            pending = peer_out.read()
            if pending:
                bio_in.write(pending)
            try:
                obj.do_handshake()
                done[name] = True
            except ssl.SSLWantReadError:
                continue
            except ssl.SSLError as exc:
                return f"{type(exc).__name__}: {exc.reason}"
        if all(done.values()):
            return "ok"
    return "incomplete"


base = Path("/scratch/l4-hash")
shutil.rmtree(base, ignore_errors=True)
base.mkdir(parents=True)
for label in ("good", "Other CA", "x"):
    key, cert, path = make_ca(base, label)
    ours = subject_hash(cert)
    cli = shutil.which("openssl")
    theirs = subprocess.run([cli, "x509", "-subject_hash", "-noout", "-in", str(path)], capture_output=True, text=True).stdout.strip() if cli else "no openssl CLI"
    print("HASH", label, ours, theirs, ours == theirs)

ca = make_ca(base, "env")
material = make_server_certificate(base, "env", ca, loopback_names())
hashed = base / "hashed"
hashed.mkdir()
shutil.copyfile(material.ca_file, hashed / f"{subject_hash(ca[1])}.0")
server = material.server_context()

os.environ.pop("SSL_CERT_FILE", None)
os.environ["SSL_CERT_DIR"] = str(hashed)
ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
ctx.set_default_verify_paths()
print("DIR positive control (set_default_verify_paths):", handshake(ctx, server))
ctx2 = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
ctx2.load_default_certs()
print("DIR positive control (load_default_certs):", handshake(ctx2, server))
ctx3 = ssl.create_default_context()
print("DIR positive control (create_default_context):", handshake(ctx3, server))
bundle = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
bundle.load_verify_locations(cafile="/etc/ssl/certs/ca-certificates.crt")
print("DIR negative (bundle only):", handshake(bundle, server))

os.environ.pop("SSL_CERT_DIR")
os.environ["SSL_CERT_FILE"] = str(material.ca_file)
ctx4 = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
ctx4.load_default_certs()
print("FILE positive control (load_default_certs):", handshake(ctx4, server), len(ctx4.get_ca_certs()))
bundle2 = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
bundle2.load_verify_locations(cafile="/etc/ssl/certs/ca-certificates.crt")
print("FILE negative (bundle only):", handshake(bundle2, server), len(bundle2.get_ca_certs()))
empty = base / "empty.pem"
empty.write_bytes(b"")
for name, path in (("empty", empty), ("leaf-only", material.cert_file), ("junk", base / "env.key")):
    c = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    try:
        c.load_verify_locations(cafile=str(path))
        print("LOAD", name, "loaded", c.cert_store_stats())
    except (OSError, ssl.SSLError) as exc:
        print("LOAD", name, type(exc).__name__, exc)
