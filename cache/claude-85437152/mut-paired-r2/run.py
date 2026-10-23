"""Round-2 mutations of brain_paired_eval on a scratch COPY of src (never the worktree's src).

The engineer's 35 (mut-paired/mutations.json) and the reviewer's set (mut/rv-DQ-PAIRED-EVAL/
run_rv.py, its generator only, with the report fields now including criteria and flags), plus FX
mutants of the fix round. A mutant whose old text no longer occurs once is listed as STALE (each
stale one has an FX replacement on the current text).
"""

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
TREE = HERE.parents[2]
COPY = HERE / "src"
MODULE = COPY / "trader_domain" / "brain_paired_eval.py"
PYTHON = "C:/Users/NSDAA/CRYPTO/.venv/Scripts/python.exe"
TESTS = "tests/unit/brain/test_paired_eval.py"
REVIEWER = HERE.parent / "mut" / "rv-DQ-PAIRED-EVAL" / "run_rv.py"


def reviewer_mutations() -> list[dict[str, str]]:
    text = REVIEWER.read_text(encoding="utf-8").split("\ndef pytest(")[0]
    namespace: dict[str, object] = {"__file__": str(REVIEWER), "__name__": "rv"}
    exec(compile(text, str(REVIEWER), "exec"), namespace)  # noqa: S102 - our own scratch generator
    fields = namespace["REPORT_FIELDS"]
    assert isinstance(fields, tuple)
    namespace["REPORT_FIELDS"] = (*fields, "criteria", "flags")
    build = namespace["mutations"]
    assert callable(build)
    found: list[dict[str, str]] = build()
    return found


def fx(mid: str, old: str, new: str, edit: str) -> dict[str, str]:
    return {"id": mid, "old": old, "new": new, "edit": edit}


EVAL_RUNS = "    _bound(criteria, registered_sha256, as_of_ms)\n    runs = _runs(criteria, records, as_of_ms)"
CRITERIA_CHECK = (
    "        if (self.criteria_sha256, self.evidence, self.flags) != (\n"
    "            target.sha256(),\n"
    "            target.evidence,\n"
    "            report_flags(target),\n"
    "        ):"
)
FIX_ROUND = [
    fx("FX01", "        return max(self.registered_ms, self.evaluation.end_ms + self.horizon_s * SECOND_MS)",
       "        return self.evaluation.end_ms + self.horizon_s * SECOND_MS", "closed_ms ignores the binding"),
    fx("FX02", "        return max(self.registered_ms, self.evaluation.end_ms + self.horizon_s * SECOND_MS)",
       "        return max(self.registered_ms, self.evaluation.end_ms)", "closed_ms ignores the horizon"),
    fx("FX03", "            and (as_of_ms - start) % (self.cadence_s * SECOND_MS) == 0\n",
       "            and True\n", "a case off the cadence grid is accepted"),
    fx("FX04", "            self.evaluation.holds(as_of_ms)\n            and (as_of_ms",
       "            True\n            and (as_of_ms", "on_grid ignores the window"),
    fx("FX05", "    if record.requested_ms + (record.latency_ms or 0) > as_of_ms:",
       "    if record.requested_ms > as_of_ms:", "FUTURE ignores the latency"),
    fx("FX06", "    if record.requested_ms + (record.latency_ms or 0) > as_of_ms:",
       "    if False:", "a run after the evaluation is accepted"),
    fx("FX07", "    if record.requested_ms + (record.latency_ms or 0) > as_of_ms:",
       "    if record.requested_ms + (record.latency_ms or 0) >= as_of_ms:", "a run answered at as_of is FUTURE"),
    fx("FX08", "    late = criteria.registered_ms > criteria.evaluation.start_ms",
       "    late = False", "REGISTERED_AFTER_WINDOW_OPENED never set"),
    fx("FX09", "    late = criteria.registered_ms > criteria.evaluation.start_ms",
       "    late = True", "REGISTERED_AFTER_WINDOW_OPENED always set"),
    fx("FX10", "    late = criteria.registered_ms > criteria.evaluation.start_ms",
       "    late = criteria.registered_ms >= criteria.evaluation.start_ms", "bound at the opening flagged late"),
    fx("FX11", CRITERIA_CHECK, "        if False:", "the report's criteria are not checked"),
    fx("FX12", CRITERIA_CHECK,
       "        if (self.criteria_sha256, self.evidence) != (\n            target.sha256(),\n            target.evidence,\n        ):",
       "the report's flags are not checked"),
    fx("FX13", CRITERIA_CHECK,
       "        if (self.criteria_sha256, self.flags) != (\n            target.sha256(),\n            report_flags(target),\n        ):",
       "the report's evidence is not checked"),
    fx("FX14", CRITERIA_CHECK,
       "        if (self.evidence, self.flags) != (\n            target.evidence,\n            report_flags(target),\n        ):",
       "the report's criteria hash is not checked"),
    fx("FX15", "        if self.as_of_ms < target.closed_ms:", "        if False:",
       "a report before its window closed is accepted"),
    fx("FX16", "        if cards != (target.baseline_card_sha256, target.candidate_card_sha256):",
       "        if cards[0] == cards[1]:", "the sides need only be two cards, not the registered ones"),
    fx("FX17", '            if self.labels.resolved:\n                raise ValueError("a report with a RESOLVED case has scores")',
       '            if False:\n                raise ValueError("a report with a RESOLVED case has scores")',
       "a report with RESOLVED cases may have no scores"),
    fx("FX18", "        if _rows(scores.baseline) != self.labels.resolved or scores.baseline.as_of_ms != (",
       "        if scores.baseline.as_of_ms != (", "the scored rows need not be the RESOLVED cases"),
    fx("FX19", "        if _rows(scores.baseline) != self.labels.resolved or scores.baseline.as_of_ms != (",
       "        if _rows(scores.baseline) != self.labels.resolved or -1 == (", "the scores need not be at as_of_ms"),
    fx("FX20", "            if score.n_failed > sum(side.count(outcome) for outcome in _FAILURES):",
       "            if False:", "FAILED rows need not be failed runs"),
    fx("FX21", "        if any(side.n_void or side.n_late for side in (first, second)):",
       "        if False:", "a side may hold VOID or EXCLUDED_LATE rows"),
    fx("FX22", "        if any(side.n_void or side.n_late for side in (first, second)):",
       "        if any(side.n_void for side in (first, second)):", "a side may hold EXCLUDED_LATE rows"),
    fx("FX23", "        if not cases or _rows(second) != cases:", "        if not cases:",
       "the sides may be scored over different cases"),
    fx("FX24", "        if not cases or _rows(second) != cases:", "        if _rows(second) != cases:",
       "a comparison of no case is accepted"),
    fx("FX25", "        if not least <= self.pairs <= min(_answered(first), _answered(second)):",
       "        if not self.pairs <= min(_answered(first), _answered(second)):", "pairs below the least overlap"),
    fx("FX26", "        if not least <= self.pairs <= min(_answered(first), _answered(second)):",
       "        if not least <= self.pairs:", "pairs above what both answered"),
    fx("FX27", "        if not least <= self.pairs <= min(_answered(first), _answered(second)):",
       "        if not least <= self.pairs <= _answered(first):", "pairs bounded by the baseline only"),
    fx("FX28", "        for variant, record in runs:\n            sides[variant].add(",
       "        for variant, record in runs:\n            if record.scored:\n                sides[variant].add(",
       "failed runs are left out of the scores"),
    fx("FX29", "        paired = all(record.scored for _, record in runs)",
       "        paired = any(record.scored for _, record in runs)", "a case one side answered is paired"),
    fx("FX30", "    if not baseline.rows:", "    if not baseline.brier:", "INSUFFICIENT_DATA without a pair"),
    fx("FX31", "    if not record.scored:\n        kind = ScoreKind.FAILED", "    if False:\n        kind = ScoreKind.FAILED",
       "a failed run scored as an ABSTAIN"),
    fx("FX32", "        flags=report_flags(criteria),",
       "        flags=(ReportFlag.TIMING_UNQUALIFIED, ReportFlag.CLI_MAJOR_UNQUALIFIED),",
       "the report flags ignore a late binding"),
    fx("FX33", "    if as_of_ms < criteria.closed_ms:", "    if as_of_ms < criteria.evaluation.end_ms:",
       "OPEN_WINDOW at the window end, before its labels (PE03 on the current text)"),
    fx("FX34", "    if as_of_ms < criteria.closed_ms:", "    if as_of_ms <= criteria.closed_ms:",
       "OPEN_WINDOW at the closing instant"),
    fx("FX35", "        if paired:\n            pairs += 1", "        if True:\n            pairs += 1",
       "every RESOLVED case counted as a pair"),
    fx("FX36", "        if paired:\n            probs: Probs", "        if True:\n            probs: Probs",
       "losses of a failed row enter the paired tests"),
    fx("FX37", "    if not criteria.on_grid(record.as_of_ms):", "    if False:",
       "a record outside the window or off its grid is accepted (PE11 on the current text)"),
    fx("FX38", EVAL_RUNS, "    tuple(holdout)\n" + EVAL_RUNS, "the holdout is read before the criteria (PE04)"),
    fx("FX39", EVAL_RUNS, EVAL_RUNS.replace("    runs =", "    tuple(holdout)\n    runs ="),
       "the holdout is read before the records (RV19)"),
    fx("FX40", EVAL_RUNS, EVAL_RUNS.replace("    runs =", "    _sized(holdout)\n    runs ="),
       "the holdout's length is read before the records (RV19b)"),
    fx("FX41", "        if label is None or label.outcome is None:  # an advisor case, VOID or EXCLUDED_LATE",
       "        if label is None:  # an advisor case, VOID or EXCLUDED_LATE",
       "VOID and EXCLUDED_LATE cases scored (PE32 on the current text)"),
    fx("FX42", "    lag = hac_lag(criteria.horizon_s, criteria.cadence_s)", "    lag = 0",
       "the paired tests ignore the HAC lag"),
    fx("FX43", "        baseline=cell_score(cell, baseline.rows, as_of_ms=as_of_ms, cadence_s=criteria.cadence_s),",
       "        baseline=cell_score(cell, baseline.rows, as_of_ms=as_of_ms, cadence_s=1),",
       "the baseline is scored at another cadence"),
    fx("FX44", "        criteria=criteria,\n        criteria_sha256=criteria.sha256(),",
       "        criteria=criteria.model_copy(update={'cli_major': 99}),\n        criteria_sha256=criteria.sha256(),",
       "the report carries other criteria"),
    fx("FX45", "        clim=probs_of_counts(label.climatology),",
       "        clim=(Fraction(1, 3), Fraction(1, 3), Fraction(1, 3)),",
       "ABSTAIN at uniform, not the case climatology (RV31 on the current text)"),
]


def pytest(env: dict[str, str], name: str, *extra: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [PYTHON, "-m", "pytest", "-q", "-p", "no:cacheprovider",
         "--basetemp=" + str(HERE / "pt" / name), *extra],
        cwd=TREE, env=env, capture_output=True, text=True, timeout=900, check=False,
    )


def main() -> None:
    engineer = json.loads((HERE.parent / "mut-paired" / "mutations.json").read_text(encoding="utf-8"))
    table = [*engineer, *[m for m in reviewer_mutations() if not m["id"].startswith("PE")], *FIX_ROUND]
    (HERE / "mutations.json").write_text(json.dumps(table, indent=1), encoding="utf-8")
    if COPY.exists():
        shutil.rmtree(COPY)
    shutil.copytree(TREE / "src", COPY, ignore=shutil.ignore_patterns("__pycache__"))
    env = {**os.environ, "PYTHONPATH": str(COPY), "PYTHONDONTWRITEBYTECODE": "1"}
    original = MODULE.read_bytes()
    text = original.decode("utf-8")
    chosen = set(sys.argv[1:])
    lines: list[str] = []
    try:
        for mutation in table:
            if chosen and mutation["id"] not in chosen:
                continue
            count = text.count(mutation["old"])
            if count != 1:
                lines.append(f"{mutation['id']} STALE_{count} :: {mutation['edit']}")
                print(lines[-1], flush=True)
                continue
            MODULE.write_bytes(text.replace(mutation["old"], mutation["new"]).encode("utf-8"))
            run = pytest(env, mutation["id"], "-x", TESTS)
            fails = [ln for ln in run.stdout.splitlines() if ln.startswith(("FAILED", "ERROR"))]
            tail = [ln for ln in run.stdout.splitlines() if ln.strip()][-1:]
            verdict = "KILLED" if run.returncode != 0 else "SURVIVED"
            lines.append(
                f"{mutation['id']} {verdict} rc={run.returncode} :: {mutation['edit']} :: "
                f"{tail[0] if tail else ''} :: {fails[:1]}"
            )
            print(lines[-1], flush=True)
    finally:
        MODULE.write_bytes(original)
    control = pytest(env, "control", TESTS)
    probe = subprocess.run(
        [PYTHON, "-c", "import trader_domain.brain_paired_eval as m; print(m.__file__)"],
        cwd=TREE, env=env, capture_output=True, text=True, check=False,
    )
    lines.append(f"control rc {control.returncode} {control.stdout.strip().splitlines()[-1:]}")
    lines.append(f"module from {probe.stdout.strip()}")
    out = os.environ.get("MUT_OUT", "result.txt")
    (HERE / out).write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines[-2:]))


main()
