"""Review driver: exact-text mutations of the R1 config code in the REVIEW COPY."""

import hashlib
import subprocess
import sys
from pathlib import Path

WORK = Path(__file__).resolve().parent / "work"
C = "src/trader/config/"
MUTATIONS = [
    ("R1a human_rows_only off for risk.limits", C + "registry.py",
     'RULES-PRECEDENCE resolved 2",\n        human_rows_only=True,',
     'RULES-PRECEDENCE resolved 2",\n        human_rows_only=False,'),
    ("R1b only the current row's actor is judged", C + "settings.py",
     "row_issues = [issue for row in ordered for issue in _check_row(key, rule, row)]",
     "row_issues = [issue for row in ordered[-1:] for issue in _check_row(key, rule, row)]"),
    ("R1c row back to AiReach.READ (no tools)", C + "registry.py",
     '"risk.limits.",\n        KeyClass.H,\n        AiReach.NEVER,',
     '"risk.limits.",\n        KeyClass.H,\n        AiReach.READ,'),
    ("R1d rule 10 removed", C + "consistency.py",
     "    LimitOrdering(\n        10, keys.DATA_MAX_AGE_DEPTH_SNAPSHOT_MS.name, keys.EXEC_RISK_MAX_VERDICT_AGE_MS.name\n    ),\n",
     ""),
    ("R1e rule 8 strict (equality refused)", C + "consistency.py",
     "gross <= leverage * margin:", "gross < leverage * margin:"),
    ("R1f rule 8 off by margin", C + "consistency.py",
     "gross <= leverage * margin:", "gross <= leverage * margin * 2:"),
    ("R1g share upper bound dropped", C + "keys.py",
     "source=_labelled(reason), gt=_ZERO, le=_ONE, cls=cls", "source=_labelled(reason), gt=_ZERO, cls=cls"),
    ("R1h leverage cap 125 -> 1000", C + "keys.py",
     "LEVERAGE_MAX: Final = 125", "LEVERAGE_MAX: Final = 1000"),
    ("R1i kelly max 0.5 -> 1", C + "keys.py",
     'KELLY_FRACTION_MAX: Final = Decimal("0.5")', 'KELLY_FRACTION_MAX: Final = Decimal("1")'),
    ("R1j buffer ratio gt -> ge", C + "keys.py",
     "    gt=LIQ_BUFFER_RATIO_FLOOR,\n", "    ge=LIQ_BUFFER_RATIO_FLOOR,\n"),
    ("R1k list check allows duplicates", C + "keys.py",
     '        if len(set(value)) != len(value):\n            return "duplicate entry"\n        if not set(value) <= allowed:\n            return "an entry is not one of the members this list may hold"',
     '        if not set(value) <= allowed:\n            return "an entry is not one of the members this list may hold"'),
    ("R1l ordering compares >= (equal values refused)", C + "consistency.py",
     "smaller is not None and larger is not None and smaller > larger",
     "smaller is not None and larger is not None and smaller >= larger"),
    ("R1m a SYSTEM row accepted (human_rows_only check needs AI)", C + "settings.py",
     "rule.human_rows_only and row.actor.kind is not ActorKind.HUMAN",
     "rule.human_rows_only and row.actor.kind is ActorKind.AI"),
    ("R1n exact compare via float", C + "consistency.py",
     "        return Fraction(value)\n    return None",
     "        return Fraction(float(value))\n    return None"),
]
TESTS = ["tests/unit/config", "tests/unit/risk/test_limit_set.py"]


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def main(selected):
    for name, rel, old, new in MUTATIONS:
        if selected and not any(name.startswith(s) for s in selected):
            continue
        path = WORK / rel
        original = path.read_bytes()
        digest = sha(path)
        try:
            text = original.decode()
            if text.count(old) != 1:
                print(f"== {name}: ANCHOR {text.count(old)} matches, skipped")
                continue
            path.write_text(text.replace(old, new), encoding="utf-8", newline="\n")
            out = subprocess.run(
                [sys.executable, "-I", str(WORK / "scripts/linux_gate.py"), "pytest", "--leg", "B",
                 "--", *TESTS, "-q", "-p", "no:randomly", "--tb=no", "-rf",
                 "--deselect", "tests/unit/config/test_zz_review_limits.py"],
                cwd=WORK, capture_output=True, text=True, encoding="utf-8", errors="replace",
                timeout=1200,
            )
            failed = [l for l in out.stdout.splitlines()
                      if l.startswith("FAILED ") and "test_zz_review" not in l]
            errors = [l for l in out.stdout.splitlines() if l.startswith("ERROR ")]
            verdict = "KILLED" if failed or errors else "SURVIVED"
            print(f"== {name}: {verdict} ({len(failed)} failed, {len(errors)} errors)")
            for l in (failed + errors)[:3]:
                print("   ", l[:220])
            if verdict == "SURVIVED":
                print("   ", out.stdout.splitlines()[-2:] if out.stdout else out.stderr[-500:])
        finally:
            path.write_bytes(original)
            assert sha(path) == digest


if __name__ == "__main__":
    main(sys.argv[1:])
