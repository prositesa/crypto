"""LE1/LE2 mutation driver on a scratch COPY (never the worktree). Evidence helper.

For each mutation: restore the pristine copy, replace exact text (each old text must occur
exactly once), run the learn tests, record KILLED (pytest exit != 0) or SURVIVED, restore and
check the file hash. Writes a markdown table and the raw log to the evidence directory.
"""

import hashlib
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

WORKTREE = Path(__file__).resolve().parents[2]
SCRATCH = Path(sys.argv[1])
EVIDENCE = Path(sys.argv[2])
PYTHON = r"C:\Users\NSDAA\CRYPTO\.venv\Scripts\python.exe"
SHIM = r"C:\Users\NSDAA\CRYPTO\.claude\worktrees\project-status-remaining-dd262f\.cache\claude-85437152\mut\P4-23\shim"
ONLY = set(sys.argv[3:])

S = "src/trader_domain/"
MUTATIONS: list[tuple[str, str, str, list[tuple[str, str]]]] = [
    ("LM05", "fixed-n LCB swapped in for the EB e-process", S + "learn_seq.py", [(
        "return quantize(self.log_e) >= quantize(_ln_inverse(level, 1))",
        "return self.observations > 1 and self.regularized_mean - D(\"1.2816\") * "
        "(self.regularized_variance / D(self.observations)).sqrt() > self.null_mean",
    )]),
    ("LM17", "EB sigma from the last 20 observations", S + "learn_seq.py", [(
        "old_variance = (_QUARTER + self.residual_square_sum) / D(t)",
        "old_variance = (_QUARTER + self.residual_square_sum) / D(min(t, 20))",
    )]),
    ("LM20", "winsorisation removed from DecayedMoments", S + "learn_stats.py", [(
        "item = Observation(item.at_ns, item.sample_ref, winsor(item.value))",
        "item = Observation(item.at_ns, item.sample_ref, item.value)",
    )]),
    ("LE1-k", "CUSUM k sign flipped", S + "learn_seq.py", [(
        "score = max(D(0), self.score + increment - self.k)",
        "score = max(D(0), self.score + increment + self.k)",
    )]),
    ("LE1-h", "h not from Siegmund (textbook h = 5)", S + "learn_seq.py", [(
        "h = h_for_arl0(k, arl0)",
        "h = D(5)",
    )]),
    ("LM08", "e-LOND discoveries D not counted", S + "learn_seq.py", [
        ("return (self.alpha * D(self.discoveries + 1) / (j * (j + 1))).quantize(",
         "return (self.alpha / (j * (j + 1))).quantize("),
        ("exact_threshold = j * (j + 1) / (self.alpha * D(self.discoveries + 1))",
         "exact_threshold = j * (j + 1) / self.alpha"),
    ]),
    ("LE1-kish", "Kish weights ignored in n_eff", S + "learn_stats.py", [(
        "return None if squares == 0 else quantize(total * total / squares / deff / hac)",
        "return None if squares == 0 else quantize(D(len(values)) / deff / hac)",
    )]),
    ("LE1-kish-w", "Kish weights ignored in DecayedMoments", S + "learn_stats.py", [(
        "quantize(self.w * self.w / self.w2),",
        "quantize(D(self.count)),",
    )]),
    ("LM20-clip", "CUSUM increment clip removed", S + "learn_seq.py", [(
        "clipped_value = min(self.reference_mean + band, max(self.reference_mean - band, value))",
        "clipped_value = value",
    )]),
    ("LE1-pen", "EB variance penalty dropped from log E", S + "learn_seq.py", [(
        "log_e=self.log_e + lam * (x - self.null_mean) - variance_term * psi,",
        "log_e=self.log_e + lam * (x - self.null_mean),",
    )]),
    ("LE1-cs", "CS running intersection removed", S + "learn_seq.py", [(
        "lower=max(self.lower, D(0), quantize(center - halfwidth)),",
        "lower=max(D(0), quantize(center - halfwidth)),",
    )]),
    ("LM02", "a multiplier above 1 (factor ceiling 1 -> 2)", S + "learn_adapt.py", [(
        "Factor = Annotated[LearningRawDecimal, Field(ge=0, le=1)]",
        "Factor = Annotated[LearningRawDecimal, Field(ge=0, le=2)]",
    )]),
    ("LM03", "structural clamp removed (cell discrete-set check)", S + "learn_adapt.py", [(
        "if self.m_state != STATE_FACTOR[self.state] or self.m_regime not in (D(0), D(\"0.5\"), D(1)):",
        "if self.m_state != STATE_FACTOR[self.state]:",
    )]),
    ("LM03-min", "m_learn_of defensive min() removed (expected equivalent)", S + "learn_adapt.py", [(
        "result = min(Fraction(1), max(Fraction(), result))",
        "result = result",
    )]),
    ("LE2-bench", "a bench field accepted in TradeOutcome", S + "learn_records.py", [(
        "    excluded_from_learning: StrictBool\n\n\nclass TrainingExample",
        "    excluded_from_learning: StrictBool\n    bench_daily: LearningRawDecimal | None = None"
        "\n\n\nclass TrainingExample",
    )]),
    ("LM26", "per-symbol LOOSEN accepted", S + "learn_adapt.py", [(
        "if classify_change(payload) is Direction.LOOSEN or shortened:",
        "if shortened:",
    )]),
    ("LM27", "direction-register miss treated as NEUTRAL", S + "learn_adapt.py", [
        ("else register.get(checked.slot, Direction.LOOSEN)",
         "else register.get(checked.slot, Direction.NEUTRAL)"),
        ("    elif spec is None:\n        result = Direction.LOOSEN",
         "    elif spec is None:\n        result = Direction.NEUTRAL"),
    ]),
    ("LE2-gate", "LOOSEN accepted without a gate reference", S + "learn_adapt.py", [(
        "        and p.gate_verdict_ref is None\n",
        "        and False\n",
    )]),
    ("LM28", "HOLD lets NEUTRAL through", S + "learn_adapt.py", [(
        "p.freeze is FreezeMode.HOLD and direction is not Direction.TIGHTEN",
        "p.freeze is FreezeMode.HOLD and direction is Direction.LOOSEN",
    )]),
    ("LM30", "unreadable freeze state treated as OFF", S + "learn_adapt.py", [(
        "if p.freeze in (None, FreezeMode.FULL, FreezeMode.REVERT_TO_BASELINE) or (",
        "if p.freeze in (FreezeMode.FULL, FreezeMode.REVERT_TO_BASELINE) or (",
    )]),
    ("LE2-layer", "layer outside its payload accepted", S + "learn_adapt.py", [(
        "if _layer_of(p.payload) is not p.layer:",
        "if False:",
    )]),
    ("LE2-class", "declared direction trusted over computed", S + "learn_adapt.py", [(
        "if direction is not p.declared_direction:",
        "direction = p.declared_direction\n    if False:",
    )]),
    ("LE2-step", "20 percent relative step cap removed", S + "learn_adapt.py", [(
        "if delta > Fraction(spec.grid_step) or delta > abs(Fraction(payload.old)) / 5:",
        "if delta > Fraction(spec.grid_step):",
    )]),
    ("LE2-absent", "unlisted symbol makes m_learn UNKNOWN again", S + "learn_adapt.py", [(
        "    if bound is None or execution is None:\n        return None\n",
        "    if bound is None or execution is None or all(\n"
        "        x.symbol != query.symbol for x in current.symbol_throttles\n    ):\n"
        "        return None\n",
    )]),
    ("LE2-expired", "expired throttle keeps its stored factor as old", S + "learn_adapt.py", [(
        "    in_force = _symbol_in_force(found, p.effect_ns)\n",
        "    in_force = D(1) if found is None else found.m\n",
    )]),
    ("LE2-delay", "shortfall delay sign flipped", S + "learn_records.py", [(
        "delay = -scale * (arrival - total * decision)",
        "delay = scale * (arrival - total * decision)",
    )]),
    ("LR-11", "good-loss overrun allowance sign flipped", S + "learn_records.py", [(
        ">= -Fraction(inputs.planned_loss_r) - Fraction(p.loss_overrun_r)",
        ">= -Fraction(inputs.planned_loss_r) + Fraction(p.loss_overrun_r)",
    )]),
    ("N10", "manual trades not forced out of learning", S + "learn_records.py", [(
        "            identity.origin is TrainingOrigin.MANUAL\n            or ",
        "            ",
    )]),
    ("BASE-extra", "record base ignores unknown fields", S + "lab_vocab.py", [(
        'extra="forbid",',
        'extra="ignore",',
    )]),
    ("BASE-bound", "derived decimal allocation bound off by one", S + "lab_vocab.py", [(
        "if size > MAX_DECIMAL_TEXT_CHARS:",
        "if size >= MAX_DECIMAL_TEXT_CHARS:",
    )]),
]


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def prepare() -> None:
    if SCRATCH.exists():
        shutil.rmtree(SCRATCH)
    (SCRATCH / "tests" / "unit").mkdir(parents=True)
    shutil.copy2(WORKTREE / "pyproject.toml", SCRATCH / "pyproject.toml")
    shutil.copytree(WORKTREE / "src" / "trader_domain", SCRATCH / "src" / "trader_domain")
    for name in ("__init__.py", "conftest.py"):
        shutil.copy2(WORKTREE / "tests" / name, SCRATCH / "tests" / name)
    shutil.copy2(WORKTREE / "tests" / "unit" / "__init__.py", SCRATCH / "tests" / "unit" / "__init__.py")
    shutil.copytree(WORKTREE / "tests" / "unit" / "learn", SCRATCH / "tests" / "unit" / "learn")


def run_tests(log: list[str], label: str) -> tuple[int, float, str]:
    env = {k: v for k, v in os.environ.items() if not k.startswith("PYTHON")}
    env["PYTHONPATH"] = os.pathsep.join((str(SCRATCH / "src"), str(SCRATCH), SHIM))
    env["PYTHONUTF8"] = "1"
    started = time.perf_counter()
    done = subprocess.run(
        [PYTHON, "-m", "pytest", "-q", "-x", "-p", "no:cacheprovider",
         f"--basetemp={EVIDENCE / 'pt' / label}", "tests/unit/learn"],
        cwd=SCRATCH, env=env, capture_output=True, text=True, encoding="utf-8", check=False,
        timeout=1800,
    )
    elapsed = time.perf_counter() - started
    tail = "\n".join(done.stdout.strip().splitlines()[-6:])
    log.append(f"### {label} exit={done.returncode} {elapsed:.1f}s\n{tail}\n")
    lines = [x for x in done.stdout.splitlines() if x.startswith("FAILED") or x.startswith("ERROR")]
    return done.returncode, elapsed, (lines[0][:160] if lines else tail.splitlines()[-1][:160])


def main() -> None:
    EVIDENCE.mkdir(parents=True, exist_ok=True)
    prepare()
    log: list[str] = []
    rows = ["| Id | Mutation | File | Result | First failing test | s |", "|---|---|---|---|---|---|"]
    code, elapsed, first = run_tests(log, "baseline")
    rows.append(f"| baseline | none | - | {'PASS' if code == 0 else 'FAIL'} | {first} | {elapsed:.0f} |")
    if code != 0:
        raise SystemExit("baseline failed: " + first)
    for ident, title, relative, edits in MUTATIONS:
        if ONLY and ident not in ONLY:
            continue
        target = SCRATCH / relative
        pristine = target.read_bytes()
        before = sha(target)
        text = pristine.decode("utf-8")
        for old, new in edits:
            count = text.count(old)
            if count != 1:
                raise SystemExit(f"{ident}: old text occurs {count} times: {old!r}")
            text = text.replace(old, new)
        target.write_bytes(text.encode("utf-8"))
        try:
            code, elapsed, first = run_tests(log, ident)
        finally:
            target.write_bytes(pristine)
        if sha(target) != before:
            raise SystemExit(f"{ident}: restore hash mismatch")
        verdict = "KILLED" if code != 0 else "SURVIVED"
        rows.append(f"| {ident} | {title} | {relative} | {verdict} | {first} | {elapsed:.0f} |")
        print(ident, verdict, first, flush=True)
    stamp = time.strftime("%Y-%m-%d %H:%M:%S")
    (EVIDENCE / "mutations.md").write_text(
        f"# LE-0-extract mutations ({stamp}, Windows .venv, scratch copy {SCRATCH})\n\n"
        + "\n".join(rows) + "\n", encoding="utf-8")
    (EVIDENCE / "mutations.log").write_text("\n".join(log), encoding="utf-8")


if __name__ == "__main__":
    main()
