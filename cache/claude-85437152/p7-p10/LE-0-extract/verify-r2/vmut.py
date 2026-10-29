"""Independent verifier mutants for LE-0-extract round 2 (head 14a33ea01).

Written by the verifier from the review findings, against the HEAD text (not copied from the
fixer's driver). Scratch COPIES only: each worker owns one copy of src/, tests/ and
pyproject.toml; a mutant replaces exact text (must occur exactly once), runs tests/unit/learn
with -x, records KILLED (exit 1) or SURVIVED (exit 0), then restores and checks the file hash.

usage: vmut.py <worktree> <out dir> [ids...]
"""

import concurrent.futures
import hashlib
import json
import os
import queue
import shutil
import subprocess
import sys
import time
from pathlib import Path

WORKTREE = Path(sys.argv[1])
OUT = Path(sys.argv[2])
ONLY = set(sys.argv[3:])
ROOTS = Path(r"C:\Users\NSDAA\CRYPTO\.cache\claude-85437152\p7-p10\pt\vr2")
PYTHON = r"C:\Users\NSDAA\CRYPTO\.venv\Scripts\python.exe"
SHIM = r"C:\Users\NSDAA\CRYPTO\.claude\worktrees\project-status-remaining-dd262f\.cache\claude-85437152\mut\P4-23\shim"
WORKERS = 4
A = "src/trader_domain/learn_adapt.py"
R = "src/trader_domain/learn_records.py"
Q = "src/trader_domain/learn_seq.py"
V = "src/trader_domain/learn_view.py"
Z = "tests/unit/learn/support/sizes.py"

M: list[tuple[str, str, str, list[tuple[str, str]]]] = [
    # F1 thorough selection
    ("F1-env", "F1", Z, [(
        "return world_sizes(settings.get_current_profile_name())",
        'return world_sizes(__import__("os").environ.get("HYPOTHESIS_PROFILE"))')]),
    ("F1-off", "F1", Z, [(
        '4000, D("0.07"), D("0.06"), 500, ((D("-0.05"), "slow"), (D("-0.5"), "fast"))',
        '4000, D("0.07"), D("0.06"), 500, ()')]),
    # F2 PLAN 5.4 state machine
    ("F2-old-guard", "F2", A, [(
        "if (found.state, payload.new_state) not in RULE_STATE_TRANSITIONS:",
        "if found.state is not RuleState.PROBATION and payload.new_state is RuleState.ACTIVE:")]),
    ("F2-no-T2A", "F2", A, [(
        "        (RuleState.THROTTLED, RuleState.ACTIVE): Direction.LOOSEN,\n", "")]),
    ("F2-add-O2T", "F2", A, [(
        "        (RuleState.OFF, RuleState.RETIRED): Direction.TIGHTEN,\n",
        "        (RuleState.OFF, RuleState.RETIRED): Direction.TIGHTEN,\n"
        "        (RuleState.OFF, RuleState.THROTTLED): Direction.LOOSEN,\n")]),
    ("F2-T2A-tighten", "F2", A, [(
        "        (RuleState.THROTTLED, RuleState.ACTIVE): Direction.LOOSEN,\n",
        "        (RuleState.THROTTLED, RuleState.ACTIVE): Direction.TIGHTEN,\n")]),
    ("F2-retired-free", "F2", A, [(
        "        if found.state is RuleState.RETIRED:\n"
        "            raise ValueError(\"retired lineages need a new major version, not a state resurrection\")\n",
        "")]),
    # F3 R-A2/A4/A9/A10/A11 (R-A8 line removed: rebuttal checked separately)
    ("R-A2", "F3", A, [(
        "if Fraction(payload.new) - Fraction(payload.old) > Fraction(1, 2):",
        "if Fraction(payload.new) - Fraction(payload.old) > Fraction(1):")]),
    ("R-A4", "F3", A, [('p.proposer.kind == "HUMAN"', "True")]),
    ("R-A9", "F3", A, [(
        "    if found is None or found.m != payload.old:\n", "    if found is None:\n")]),
    ("R-A10", "F3", A, [(
        "if getattr(current, slot) != payload.old:", "if False:")]),
    ("R-A11", "F3", A, [(
        "return RULE_STATE_TRANSITIONS.get((checked.old_state, checked.new_state), Direction.LOOSEN)",
        "return Direction.TIGHTEN if checked.new_state in (RuleState.OFF, RuleState.RETIRED, "
        "RuleState.THROTTLED) else RULE_STATE_TRANSITIONS.get((checked.old_state, "
        "checked.new_state), Direction.LOOSEN)")]),
    ("R-A8-set", "F3", A, [(
        "len(set(self.change_ids)) != len(self.change_ids)", "False")]),
    # F4 R-R1..R5
    ("R-R1", "F4", R, [(
        "if self.outcome.shortfall != shortfall(data):", "if False:")]),
    ("R-R2", "F4", R, [(
        "or (self.context.dq_verdict not in (VerdictStatus.PASS, VerdictStatus.WARN))",
        "or False")]),
    ("R-R3", "F4", R, [(
        "elif sum((Fraction(x) for x in parts if x is not None), Fraction()) != PERCENT_TOTAL:",
        "elif False:")]),
    ("R-R4", "F4", R, [(
        'if len(set(names)) != len(names) or "m_learn" not in names:',
        "if len(set(names)) != len(names):")]),
    ("R-R5", "F4", R, [(
        "            self.plan.planned_entry != data.planned_entry\n"
        "            or self.plan.planned_stop != data.planned_stop\n",
        "            False\n")]),
    # F5 A01/A02
    ("A01-code", "F5", A, [('p.proposer.kind == "HUMAN"', 'p.proposer.kind in ("HUMAN", "CODE")')]),
    ("A01-ai", "F5", A, [('p.proposer.kind == "HUMAN"', 'p.proposer.kind in ("HUMAN", "AI")')]),
    ("A02", "F5", A, [("and p.kind in (ChangeKind.UNDO, ChangeKind.RESTORE)", "and True")]),
    ("A02-effect", "F5", A, [(
        "and p.kind in (ChangeKind.UNDO, ChangeKind.RESTORE)",
        "and p.kind in (ChangeKind.UNDO, ChangeKind.RESTORE, ChangeKind.EFFECT)")]),
    ("G-human-noconf", "F5", A, [(
        "        and p.human_confirmation_ref is not None\n", "")]),
    # F6 A12/A33/A34/A35/A36
    ("A12", "F6", A, [("        or current.value != payload.old\n", "")]),
    ("A33", "F6", A, [(
        '(found.m_state if payload.field == "STATE" else found.m_regime) != payload.old',
        '(found.m_state if payload.field == "STATE" else payload.old) != payload.old')]),
    ("A35-ref", "F6", A, [(
        "if getattr(current, slot) != payload.old:", "if getattr(current, slot) == payload.new:")]),
    ("A36", "F6", A, [(
        "if incumbent is None or incumbent.rule_version_id != old:", "if incumbent is None:")]),
    # F7 A18/A19/A23
    ("A18", "F7", A, [(
        "            Direction.LOOSEN\n"
        "            if spec.direction_when_raised is Direction.TIGHTEN\n"
        "            else Direction.TIGHTEN\n",
        "            Direction.TIGHTEN\n")]),
    ("A19", "F7", A, [(
        "elif p.new > p.old or spec.direction_when_raised is Direction.NEUTRAL:",
        "elif p.new > p.old:")]),
    ("A23-row", "F7", A, [(
        "        (RuleState.OFF, RuleState.RETIRED): Direction.TIGHTEN,\n",
        "        (RuleState.OFF, RuleState.RETIRED): Direction.NEUTRAL,\n")]),
    ("A23-factor", "F7", A, [(
        "        # Only a STATE change carries states; its direction is the 5.4 row, never the factors.\n",
        "        if checked.old == checked.new:\n            return Direction.NEUTRAL\n")]),
    # F8 A03-A11, A16, A17
    ("A03", "F8", A, [("        p.effect_ns < current.created_utc_ns\n", "        False\n")]),
    ("A04", "F8", A, [("        or p.cooldown_until_ns < p.effect_ns\n", "        or False\n")]),
    ("A05", "F8", A, [("        or p.probation_until_ns < p.effect_ns\n", "        or False\n")]),
    ("A07", "F8", A, [(
        "if payload.until_ns <= p.effect_ns or", "if payload.until_ns < p.effect_ns or")]),
    ("A08", "F8", A, [(
        "payload.until_ns - p.effect_ns > SYMBOL_MAX_NS", "payload.until_ns - p.effect_ns >= SYMBOL_MAX_NS")]),
    ("A09", "F8", A, [(
        "and in_force < 1 and payload.until_ns < found.until_ns",
        "and in_force < 1 and payload.until_ns <= found.until_ns")]),
    ("A10", "F8", A, [(
        "and Fraction(after) > Fraction(before) * Fraction(3, 2)",
        "and Fraction(after) >= Fraction(before) * Fraction(3, 2)")]),
    ("A11", "F8", A, [(
        "delta > abs(Fraction(payload.old)) / 5", "delta >= abs(Fraction(payload.old)) / 5")]),
    ("A11-step", "F8", A, [(
        "if delta > Fraction(spec.grid_step) or", "if delta > 2 * Fraction(spec.grid_step) or")]),
    ("A16", "F8", A, [(
        "if version is None or version.lineage_id != payload.lineage_id:", "if version is None:")]),
    ("A17", "F8", A, [("if query.cell.family is not query.family:", "if False:")]),
    # F9 closed-record and manifest invariants
    ("A20", "F9", A, [("if self.direction_when_raised is Direction.MIXED:", "if False:")]),
    ("A21", "F9", A, [(
        "if self.lo > self.hi or not self.contains(self.default):", "if self.lo > self.hi:")]),
    ("A25", "F9", A, [(
        "            or tuple(x.symbol for x in self.symbol_throttles)\n"
        "            != tuple(sorted(x.symbol for x in self.symbol_throttles))\n",
        "")]),
    ("A27", "F9", A, [("            if len(set(key)) != len(key):\n", "            if False:\n")]),
    ("A28", "F9", A, [("            or self.parent_ads_id == self.adapt_set_id\n", "            or False\n")]),
    ("A29", "F9", A, [("len(set(self.change_ids)) != len(self.change_ids)", "False")]),
    ("A31", "F9", A, [("if self.window_end_ns < self.window_start_ns:", "if False:")]),
    ("A32", "F9", A, [('if self.kind == "AI" and any(x is None for x in ai):', "if False:")]),
    ("A37", "F9", A, [(
        '        if (self.field == "STATE") != (self.new_state is not None) or (self.field == "STATE") != (\n'
        "            self.old_state is not None\n"
        "        ):\n",
        '        if (self.field == "STATE") and (self.new_state is None or self.old_state is None):\n')]),
    ("A38-sorted", "F9", A, [(
        "if self.rule_version_ids != tuple(sorted(set(self.rule_version_ids))):",
        "if len(set(self.rule_version_ids)) != len(self.rule_version_ids):")]),
    ("A38-dup", "F9", A, [(
        "if self.rule_version_ids != tuple(sorted(set(self.rule_version_ids))):",
        "if list(self.rule_version_ids) != sorted(self.rule_version_ids):")]),
    ("V01", "F9", V, [("if type(self.book) is not RiskBook:", "if False:")]),
    # F10 R06-R09
    ("R06", "F10", R, [("            or bool(self.outcome.quality_flags)\n", "")]),
    ("R07-unknown", "F10", R, [(
        "(VerdictStatus.PASS, VerdictStatus.WARN))",
        "(VerdictStatus.PASS, VerdictStatus.WARN, VerdictStatus.UNKNOWN))")]),
    ("R07-fail", "F10", R, [(
        "(VerdictStatus.PASS, VerdictStatus.WARN))",
        "(VerdictStatus.PASS, VerdictStatus.WARN, VerdictStatus.FAIL))")]),
    ("R08-fees", "F10", R, [("            or data.fees is None\n", "")]),
    ("R08-funding", "F10", R, [("            or data.funding is None\n", "")]),
    ("R09", "F10", R, [("            or data.observed_net_pnl is None\n", "")]),
    # F11 R14-R16
    ("R14-entry", "F11", R, [("            self.plan.planned_entry != data.planned_entry\n            or ", "            ")]),
    ("R14-stop", "F11", R, [("\n            or self.plan.planned_stop != data.planned_stop\n", "\n")]),
    ("R16-side", "F11", R, [("            or identity.side is not data.side\n", "")]),
    ("R16-margin", "F11", R, [(
        "            margin_model_of(identity.key.segment) is not data.margin_model\n            or ",
        "            ")]),
    # F12 Q02/Q03/Q07
    ("Q02", "F12", Q, [("            if self.score > maximum_score:\n", "            if False:\n")]),
    ("Q03", "F12", Q, [("                if abs(self.log_e - expected) > tolerance:\n", "                if False:\n")]),
    ("Q07-res", "F12", Q, [(
        "                    self.residual_square_sum > self.observations + tolerance\n"
        "                    or ",
        "                    ")]),
    ("Q07-lam", "F12", Q, [(
        "                    or not 0 < self.last_lambda <= self.lambda_cap\n",
        "                    or not 0 < self.last_lambda < 1\n")]),
    ("Q07-wx", "F12", Q, [(
        "                    or not 0 <= self.weighted_x <= self.weight_sum + tolerance\n", "")]),
    # F13 Q11
    ("Q11", "F13", Q, [(
        "band = self.sigma_ref * self.h * CUSUM_CLIP_RATIO",
        "band = self.sigma_ref * max(self.h, D(15)) * CUSUM_CLIP_RATIO")]),
    ("Q11-wide", "F13", Q, [(
        "band = self.sigma_ref * self.h * CUSUM_CLIP_RATIO",
        "band = self.sigma_ref * self.h * D(\"0.6\")")]),
]


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def make_root(index: int) -> Path:
    root = ROOTS / f"r{index}"
    if root.exists():
        shutil.rmtree(root)
    root.mkdir(parents=True)
    ignore = shutil.ignore_patterns("__pycache__", ".hypothesis", "*.pyc")
    shutil.copytree(WORKTREE / "src", root / "src", ignore=ignore)
    shutil.copytree(WORKTREE / "tests/unit/learn", root / "tests/unit/learn", ignore=ignore)
    for name in ("tests/__init__.py", "tests/conftest.py", "tests/unit/__init__.py", "pyproject.toml"):
        shutil.copy2(WORKTREE / name, root / name)
    return root


def run(root: Path, tag: str) -> tuple[int, str, float]:
    env = dict(os.environ)
    env["HYPOTHESIS_PROFILE"] = "gate"
    env["PYTHONPATH"] = f"{root / 'src'};{root};{SHIM}"
    env["PYTHONUTF8"] = "1"
    started = time.monotonic()
    done = subprocess.run(
        [PYTHON, "-m", "pytest", "-q", "-x", "-p", "no:cacheprovider",
         f"--basetemp={ROOTS / 'pt' / tag}", "tests/unit/learn"],
        cwd=root, env=env, capture_output=True, text=True, encoding="utf-8", errors="replace",
        timeout=1800, check=False,
    )  # fmt: skip
    seconds = time.monotonic() - started
    lines = [x for x in done.stdout.splitlines() if x.strip()]
    failed = next((x for x in lines if x.startswith("FAILED") or x.startswith("ERROR")), "")
    summary = lines[-1] if lines else ""
    return done.returncode, (failed + " | " + summary).strip(" |"), seconds


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    selected = [m for m in M if not ONLY or m[0] in ONLY]
    roots: queue.Queue[Path] = queue.Queue()
    for index in range(WORKERS):
        roots.put(make_root(index))
    base_root = roots.get()
    code, summary, seconds = run(base_root, "baseline")
    roots.put(base_root)
    results = [{"id": "baseline", "finding": "-", "result": "PASS" if code == 0 else f"FAIL({code})",
                "summary": summary, "seconds": round(seconds, 1)}]
    print("baseline", code, summary, flush=True)
    if code != 0:
        sys.exit("baseline is not green")

    def one(m: tuple[str, str, str, list[tuple[str, str]]]) -> dict[str, object]:
        ident, finding, rel, edits = m
        root = roots.get()
        try:
            path = root / rel
            pristine = path.read_bytes()
            before = sha(path)
            text = pristine.decode("utf-8")
            for old, new in edits:
                count = text.count(old)
                if count != 1:
                    return {"id": ident, "finding": finding, "result": f"INVALID(count={count})",
                            "summary": old[:80], "seconds": 0}
                text = text.replace(old, new)
            path.write_bytes(text.encode("utf-8"))
            try:
                code, summary, seconds = run(root, ident)
            finally:
                path.write_bytes(pristine)
            assert sha(path) == before, ident
            result = "SURVIVED" if code == 0 else "KILLED" if code == 1 else f"ERROR({code})"
            return {"id": ident, "finding": finding, "result": result, "summary": summary,
                    "seconds": round(seconds, 1)}
        finally:
            roots.put(root)

    with concurrent.futures.ThreadPoolExecutor(WORKERS) as pool:
        for item in pool.map(one, selected):
            print(item["id"], item["result"], item["summary"], flush=True)
            results.append(item)
    (OUT / "vmut.json").write_text(json.dumps(results, indent=1), encoding="utf-8")
    rows = ["| Id | Finding | Result | First failure / summary | s |", "|---|---|---|---|---|"]
    rows += [f"| {r['id']} | {r['finding']} | {r['result']} | {r['summary']} | {r['seconds']} |"
             for r in results]
    killed = sum(r["result"] == "KILLED" for r in results)
    other = [r["id"] for r in results[1:] if r["result"] != "KILLED"]
    rows.append("")
    rows.append(f"Mutants: {len(results) - 1}; KILLED {killed}; not killed: {other}")
    (OUT / "vmut.md").write_text("\n".join(rows) + "\n", encoding="utf-8")
    print(rows[-1])


if __name__ == "__main__":
    main()
