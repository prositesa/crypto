"""Review driver: plant grant/code pairs in the REVIEW COPY and run the tripwire tests."""

import hashlib
import subprocess
import sys
from pathlib import Path

WORK = Path(__file__).resolve().parent / "work"
SCOPE = WORK / "tests/architecture/rules/scope.py"
SCOPE_MV = WORK / "tests/architecture/rules/scope_mv.py"
RISK = WORK / "src/trader/risk/__init__.py"
FILES = (SCOPE, SCOPE_MV, RISK)
P = "src/trader/risk/__init__.py"


def g(rule, detail, doc):
    return f'    Grant("{P}", "{rule}", "{detail}", "{doc}", "planted"),\n'


def into(anchor, row):
    return ("insert", anchor, row)


P2 = "PHASE_2_GRANTS: tuple[Grant, ...] = (\n"
MUTATIONS = {
    "M1 SCOPE-TRADE row in PHASE_4_GRANTS": (
        "def cancel_order():\n    return 1\n",
        SCOPE, ("replace", "PHASE_4_GRANTS: tuple[Grant, ...] = ()",
                "PHASE_4_GRANTS: tuple[Grant, ...] = (\n"
                + g("SCOPE-TRADE", "defines cancel_order", "ARCHITECTURE AR-P-04") + ")"),
    ),
    "M2 SCOPE-LATER row in PHASE_4_GRANTS, PHASE_4_LATER_ROWS not updated": (
        "class RiskEngine:\n    pass\n",
        SCOPE, ("replace", "PHASE_4_GRANTS: tuple[Grant, ...] = ()",
                "PHASE_4_GRANTS: tuple[Grant, ...] = (\n"
                + g("SCOPE-LATER", "class RiskEngine", "ARCHITECTURE AR-P-04") + ")"),
    ),
    "M3 SCOPE-NET row in PHASE_4_GRANTS": (
        "import socket\n",
        SCOPE, ("replace", "PHASE_4_GRANTS: tuple[Grant, ...] = ()",
                "PHASE_4_GRANTS: tuple[Grant, ...] = (\n"
                + g("SCOPE-NET", "imports socket", "ARCHITECTURE AR-P-04") + ")"),
    ),
    "M4 SCOPE-PROC row for a risk file in PHASE_2_GRANTS": (
        "import subprocess\n",
        SCOPE, into(P2, g("SCOPE-PROC", "imports subprocess", "ARCHITECTURE AR-P-02")),
    ),
    "M5 SCOPE-STREAM row for a risk file in PHASE_2_GRANTS": (
        'LK = "listenKey"\n',
        SCOPE, into(P2, g("SCOPE-STREAM", "literal 'listenKey'", "ARCHITECTURE AR-P-02")),
    ),
    "M6 SCOPE-TRADE row for a risk file in MV_GRANTS": (
        "def cancel_order():\n    return 1\n",
        SCOPE_MV, ("replace", "MV_GRANTS: tuple[Grant, ...] = ()",
                   "MV_GRANTS: tuple[Grant, ...] = (\n"
                   + g("SCOPE-TRADE", "defines cancel_order", ".cache/mv-design/PLAN.md") + ")"),
    ),
    "M7 SCOPE-URL row for a risk file in PHASE_2_GRANTS": (
        'URL = "https://fapi.binance.com"\n',
        SCOPE, into(P2, g("SCOPE-URL", "literal 'https://fapi.binance.com'", "ARCHITECTURE AR-P-02")),
    ),
    "M8 SCOPE-LATER row for a risk file in PHASE_2_GRANTS": (
        "class RiskEngine:\n    pass\n",
        SCOPE, into(P2, g("SCOPE-LATER", "class RiskEngine", "ARCHITECTURE AR-P-02")),
    ),
    "M9 SCOPE-TRADE row for a risk file in PHASE_2_GRANTS": (
        "def cancel_order():\n    return 1\n",
        SCOPE, into(P2, g("SCOPE-TRADE", "defines cancel_order", "ARCHITECTURE AR-P-02")),
    ),
}
TESTS = ["tests/architecture/test_tripwires.py", "tests/architecture/test_risk_static.py"]


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def main(selected):
    originals = {p: p.read_bytes() for p in FILES}
    hashes = {p: sha(p) for p in FILES}
    for name, (code, target, edit) in MUTATIONS.items():
        if selected and not any(name.startswith(s) for s in selected):
            continue
        try:
            RISK.write_bytes(originals[RISK] + code.encode())
            text = originals[target].decode()
            kind, anchor, new = edit
            assert anchor in text, (name, anchor)
            text = text.replace(anchor, new if kind == "replace" else anchor + new, 1)
            target.write_text(text, encoding="utf-8", newline="\n")
            out = subprocess.run(
                [sys.executable, "-I", str(WORK / "scripts/linux_gate.py"), "pytest", "--leg", "B",
                 "--", *TESTS, "-q", "-p", "no:randomly", "--tb=no", "-rf"],
                cwd=WORK, capture_output=True, text=True, encoding="utf-8", errors="replace",
                timeout=900,
            )
            failed = [l for l in out.stdout.splitlines() if l.startswith("FAILED ")]
            verdict = "KILLED" if failed else "SURVIVED"
            print(f"== {name}: {verdict}")
            for l in failed:
                print("   ", l[:200])
            if not failed:
                print("\n".join(out.stdout.splitlines()[-4:]))
        finally:
            for p in FILES:
                p.write_bytes(originals[p])
            assert all(sha(p) == hashes[p] for p in FILES)


if __name__ == "__main__":
    main(sys.argv[1:])
