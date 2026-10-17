"""Remove the L4 entries of scripts/linux_ledger.json and record the change (scratch, L4)."""

import json
from pathlib import Path

PATH = Path("C:/Users/NSDAA/CRYPTO/scripts/linux_ledger.json")
document = json.loads(PATH.read_text(encoding="utf-8"))

removed = {"pytest": 0, "mypy": 0, "skips": 0}
for section in removed:
    kept = [entry for entry in document[section] if entry["owner"] != "L4"]
    removed[section] = len(document[section]) - len(kept)
    document[section] = kept
assert removed == {"pytest": 6, "mypy": 1, "skips": 1}, removed

document["changes"].append(
    "L4 (2026-10-15): removed every L4 entry: 6 pytest entries (in both legs, "
    "test_ws_transport_live.py's TCP reset test, failed and erroring, and its stalled-consumer "
    "test), the mypy entry of tls.py (enum_certificates) and the skip entry 'the product trusts "
    "the Windows stores' (ceiling 12, now 0). Measured causes, not the guesses of the L1 reasons: "
    "the reset test's raw server packed struct linger as two shorts, which Linux refuses with "
    "EINVAL (the close was then a FIN; with two ints 10 of 10 are PEER_RESET); the stalled "
    "consumer test met Linux's self-growing loopback buffers (client receive 5.7 MB, server send "
    "4 MiB: the server is held back only after about 10 MB), so the test pins both buffers at "
    "64 KiB and asserts the library's queue mark itself. TLS trusts the Debian CA bundle only "
    "(SSLContext plus load_verify_locations, fail closed on a missing file or no CA certificate); "
    "the Windows-store tests were replaced by bundle tests and the SSL_CERT_FILE/SSL_CERT_DIR "
    "contract test runs"
)
PATH.write_text(json.dumps(document, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
print(removed)
