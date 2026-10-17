"""Splice the new TLS section into tests/unit/transport/test_wire_and_tls.py (scratch, L4)."""

from pathlib import Path

PATH = Path("C:/Users/NSDAA/CRYPTO/tests/unit/transport/test_wire_and_tls.py")
NEW = Path("C:/Users/NSDAA/CRYPTO/.cache/l4/new_tls_tests.py")
MARKER = "# --- TLS policy " + "-" * 78 + "\n"

text = PATH.read_text(encoding="utf-8")
assert text.count(MARKER) == 1, "marker"
head = text.split(MARKER)[0]
replacements = [
    (
        "import ssl\nimport sys\nfrom pathlib import Path\n",
        "import ssl\nfrom pathlib import Path\nfrom types import SimpleNamespace\n",
    ),
    (
        "from tests.contract.transport.tls_material import loopback_names, make_ca, "
        "make_server_certificate\n",
        "from tests.contract.transport.tls_material import (\n    hashed_ca_directory,\n"
        "    loopback_names,\n    make_ca,\n    make_server_certificate,\n)\n",
    ),
    (
        "from trader.adapters.base.transport.tls import build_tls_context\n",
        "from trader.adapters.base.transport import tls\n"
        "from trader.adapters.base.transport.tls import SYSTEM_CA_BUNDLE, build_tls_context\n",
    ),
]
for old, new in replacements:
    assert head.count(old) == 1, old
    head = head.replace(old, new)
PATH.write_text(head + NEW.read_text(encoding="utf-8"), encoding="utf-8", newline="\n")
print("spliced")
