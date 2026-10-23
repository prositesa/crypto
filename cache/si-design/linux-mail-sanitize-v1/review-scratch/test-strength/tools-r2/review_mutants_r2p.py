"""Round 2, purity mutants for SB-SI7-CACHE ("No SMTP, queue, network, clock or router").

Usage: C:/Python314/python.exe -I review_mutants_r2p.py TREE OUT_JSON
"""

import sys

sys.path.insert(
    0, "C:/Users/NSDAA/CRYPTO/.cache/si-design/linux-mail-sanitize-v1/review-scratch/test-strength/tools"
)

import review_mutants as rm  # noqa: E402

S, T, F, NL = rm.S, rm.T, rm.F, rm.NL

rm.M = [
    ("P01-fingerprints-imports-socket", [(F, "import json" + NL, "import json" + NL + "import socket  # noqa: F401" + NL)]),
    ("P02-sanitize-imports-time", [(S, "import re" + NL, "import re" + NL + "import time  # noqa: F401" + NL)]),
    ("P03-templates-reads-the-clock", [(T,
        "    match = _UTC.fullmatch(value)" + NL + "    if match is None:" + NL + "        return False" + NL + "    try:",
        "    match = _UTC.fullmatch(value)" + NL + "    if match is None or datetime.now(UTC).year < 2000:" + NL + "        return False" + NL + "    try:")]),
]  # fmt: skip

if __name__ == "__main__":
    raise SystemExit(rm.main())
