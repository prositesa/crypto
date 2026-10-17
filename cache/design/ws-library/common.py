"""Shared helpers for the scratch experiments (not product code)."""
import asyncio, ctypes, ctypes.wintypes as wt, datetime, ipaddress, pathlib, ssl, statistics, sys, time

HERE = pathlib.Path(__file__).parent


class _PMC(ctypes.Structure):
    _fields_ = [("cb", wt.DWORD), ("PageFaultCount", wt.DWORD),
                ("PeakWorkingSetSize", ctypes.c_size_t), ("WorkingSetSize", ctypes.c_size_t),
                ("QuotaPeakPagedPoolUsage", ctypes.c_size_t), ("QuotaPagedPoolUsage", ctypes.c_size_t),
                ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t), ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
                ("PagefileUsage", ctypes.c_size_t), ("PeakPagefileUsage", ctypes.c_size_t)]

_k32 = ctypes.WinDLL("kernel32", use_last_error=True)
_ps = ctypes.WinDLL("psapi", use_last_error=True)
_k32.GetCurrentProcess.restype = wt.HANDLE
_ps.GetProcessMemoryInfo.argtypes = [wt.HANDLE, ctypes.POINTER(_PMC), wt.DWORD]


def mem():
    """(working set MiB, peak working set MiB, private/pagefile MiB)."""
    pmc = _PMC(); pmc.cb = ctypes.sizeof(_PMC)
    _ps.GetProcessMemoryInfo(_k32.GetCurrentProcess(), ctypes.byref(pmc), pmc.cb)
    mb = 1024 * 1024
    return (round(pmc.WorkingSetSize / mb, 1), round(pmc.PeakWorkingSetSize / mb, 1), round(pmc.PagefileUsage / mb, 1))


def run(main, loop="proactor"):
    factory = {"proactor": asyncio.ProactorEventLoop, "selector": asyncio.SelectorEventLoop}[loop]
    return asyncio.run(main(), loop_factory=factory)


def pct(values, p):
    s = sorted(values)
    if not s:
        return None
    k = min(len(s) - 1, max(0, int(round(p / 100 * (len(s) - 1)))))
    return s[k]


def summ_us(ns_values):
    us = [v / 1000 for v in ns_values]
    return {"n": len(us), "min": round(min(us), 1), "p50": round(pct(us, 50), 1), "p90": round(pct(us, 90), 1),
            "p99": round(pct(us, 99), 1), "max": round(max(us), 1), "mean": round(statistics.fmean(us), 1)}


def make_cert():
    """Self-signed test certificate for localhost / 127.0.0.1 (scratch only)."""
    cert_path, key_path = HERE / "test-cert.pem", HERE / "test-key.pem"
    if cert_path.exists() and key_path.exists():
        return cert_path, key_path
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.x509.oid import NameOID
    key = ec.generate_private_key(ec.SECP256R1())
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "localhost")])
    now = datetime.datetime.now(datetime.timezone.utc)
    cert = (x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(key.public_key())
            .serial_number(x509.random_serial_number()).not_valid_before(now - datetime.timedelta(days=1))
            .not_valid_after(now + datetime.timedelta(days=30))
            .add_extension(x509.SubjectAlternativeName([x509.DNSName("localhost"), x509.IPAddress(ipaddress.ip_address("127.0.0.1"))]), critical=False)
            .add_extension(x509.BasicConstraints(ca=True, path_length=None), critical=True)
            .add_extension(x509.KeyUsage(digital_signature=True, content_commitment=False, key_encipherment=False, data_encipherment=False, key_agreement=False, key_cert_sign=True, crl_sign=False, encipher_only=False, decipher_only=False), critical=True)
            .add_extension(x509.ExtendedKeyUsage([x509.oid.ExtendedKeyUsageOID.SERVER_AUTH]), critical=False)
            .sign(key, hashes.SHA256()))
    cert_path.write_bytes(cert.public_bytes(serialization.Encoding.PEM))
    key_path.write_bytes(key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()))
    return cert_path, key_path


def server_ctx():
    c, k = make_cert()
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.load_cert_chain(str(c), str(k))
    return ctx


def client_ctx():
    c, _ = make_cert()
    ctx = ssl.create_default_context(ssl.Purpose.SERVER_AUTH, cafile=str(c))
    return ctx
