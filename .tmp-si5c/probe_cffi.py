import subprocess
import sys

MODS = [
    "cryptography.exceptions",
    "cryptography.hazmat.primitives.asymmetric.ed25519",
    "cryptography.hazmat.primitives.serialization",
    "cryptography.hazmat.primitives.asymmetric.ec",
    "cryptography.hazmat.primitives.hashes",
    "cryptography.x509",
    "cryptography.x509.oid",
    "cryptography.hazmat.primitives.ciphers.aead",
    "cryptography.hazmat.primitives.hmac",
]
CODE = "import sys, importlib; importlib.import_module(sys.argv[1]); print(sorted(k for k in sys.modules if k in ('_cffi_backend', '_openssl')))"
for name in MODS:
    out = subprocess.run([sys.executable, "-I", "-c", CODE, name], capture_output=True, text=True)
    print(name, out.stdout.strip(), out.stderr.strip()[-200:])
