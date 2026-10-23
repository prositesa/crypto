"""Round-3 mutations of brain_paired_eval on a scratch COPY of src (never the worktree's src).

Table: the round-2 table (mut-paired-r2/mutations.json, 199), the reviewer's round-3 set (R3-*,
read from mut/rv-DQ-PAIRED-EVAL/r3/run_r3.py without running it) and R4-* for the fixes of this
round. A mutant whose old text no longer occurs exactly once is STALE. Usage: run.py [ids...]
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
R2 = HERE.parent / "mut-paired-r2" / "mutations.json"
R3 = HERE.parent / "mut" / "rv-DQ-PAIRED-EVAL" / "r3" / "run_r3.py"


def m(mid: str, edit: str, *pairs: tuple[str, str]) -> dict[str, object]:
    return {"id": mid, "edit": edit, "edits": [list(pair) for pair in pairs]}


def reviewer_r3() -> list[dict[str, object]]:
    text = R3.read_text(encoding="utf-8").split("\ndef table(")[0]
    namespace: dict[str, object] = {"__file__": str(R3), "__name__": "rv3"}
    exec(compile(text, str(R3), "exec"), namespace)  # noqa: S102 - the reviewer's scratch table
    found = namespace["R3"]
    assert isinstance(found, list)
    return found


SCORES_CELL = (
    "        if (scores.baseline.cell, scores.baseline.cadence_s, scores.baseline.half_life_days) != (\n"
    "            _cell(target),\n"
    "            target.cadence_s,\n"
    "            DEFAULT_HALF_LIFE_DAYS,\n"
    "        ):"
)
FAULTS = "    if faults:\n        position, code = min(faults)\n        _refuse(code, _record(position))"
LABEL_ROLE = (
    "        if self.labels.unlabelled != (0 if target.role in PROBABILITY_ROLES else self.cases):"
)
FLAGS = (
    "        flag for flag in ReportFlag"
    " if flag is not ReportFlag.REGISTERED_AFTER_WINDOW_OPENED or late"
)
CLIM_CHECK = "        if (self.climatology is not None) != stated:"
ASKED = "        return self.requested_ms >= self.as_of_ms + self.horizon_s * SECOND_MS"
BRIER = "quantised(_decimal(brier3(probs, outcome)))"
LABELS_THEN_SIDES = "    labels = _holdout(cases, holdout, as_of_ms)\n    sides = {"
OPEN_WINDOW = "    if as_of_ms < criteria.closed_ms:\n        _refuse(PairedRefusal.OPEN_WINDOW)\n"
MISLABELLED = (
    "    if criteria.evidence is EvidenceSource.FORWARD_SHADOW and record.asked_after_label:\n"
    "        _refuse(PairedRefusal.MISLABELLED, item)\n"
)
LAG = "    lag = hac_lag(criteria.horizon_s, criteria.cadence_s)"
MISMATCH = "            faults.append((case.position, PairedRefusal.MISMATCH))"

R4 = [
    m("R4-01", "Brier losses not quantised (the round-2 code: InvalidOperation)",
      (BRIER, "_decimal(brier3(probs, outcome))")),
    m("R4-02", "Brier losses rounded down to 1E-9",
      (BRIER, "_decimal(brier3(probs, outcome)).quantize(Decimal('1E-9'), rounding='ROUND_DOWN')")),
    m("R4-03", "the label counts are not tied to the role", (LABEL_ROLE, "        if False:")),
    m("R4-04", "an advisor report may declare labelled cases",
      (LABEL_ROLE, "        if target.role in PROBABILITY_ROLES and self.labels.unlabelled:")),
    m("R4-05", "a forecaster report may declare unlabelled cases",
      (LABEL_ROLE,
       "        if target.role not in PROBABILITY_ROLES and self.labels.unlabelled != self.cases:")),
    m("R4-06", "the climatology is not a pairing key",
      ('    "climatology",\n    "label_available_after_ms",', '    "label_available_after_ms",')),
    m("R4-07", "a forecaster record may omit its climatology",
      (CLIM_CHECK, "        if self.climatology is not None and not stated:")),
    m("R4-08", "an advisor record may carry a climatology",
      (CLIM_CHECK, "        if self.climatology is None and stated:")),
    m("R4-09", "ABSTAIN at the uniform climatology, not the record's",
      ("        clim = probs_of_counts(climatology)",
       "        clim = (Fraction(1, 3), Fraction(1, 3), Fraction(1, 3))")),
    m("R4-10", "the climatology of the candidate run, not the case key",
      ("        ref, climatology = case.key.later_label_ref, case.key.climatology",
       "        ref, climatology = case.key.later_label_ref, case.candidate.record.climatology")),
    m("R4-11", "asked_after_label from the declared availability (the round-2 rule)",
      (ASKED, "        return self.requested_ms >= self.label_available_after_ms")),
    m("R4-12", "asked_after_label strictly after the window end",
      (ASKED, ASKED.replace(">=", ">"))),
    m("R4-13", "REGISTRATION_UNQUALIFIED never set",
      (FLAGS, "        flag for flag in ReportFlag if flag is not ReportFlag.REGISTRATION_UNQUALIFIED"
       " and (flag is not ReportFlag.REGISTERED_AFTER_WINDOW_OPENED or late)")),
    m("R4-14", "CASE_SET_UNQUALIFIED never set",
      (FLAGS, "        flag for flag in ReportFlag if flag is not ReportFlag.CASE_SET_UNQUALIFIED"
       " and (flag is not ReportFlag.REGISTERED_AFTER_WINDOW_OPENED or late)")),
    m("R4-15", "the scores are not bound to the criteria's cell, cadence or half-life",
      (SCORES_CELL, "        if False:")),
    m("R4-16", "the scores' cell is not bound",
      (SCORES_CELL,
       SCORES_CELL.replace("scores.baseline.cell, ", "").replace("            _cell(target),\n", ""))),
    m("R4-17", "the scores' cadence is not bound",
      (SCORES_CELL,
       SCORES_CELL.replace(" scores.baseline.cadence_s,", "").replace(
           "            target.cadence_s,\n", ""))),
    m("R4-18", "the scores' half-life is not bound",
      (SCORES_CELL,
       SCORES_CELL.replace(", scores.baseline.half_life_days", "").replace(
           "            DEFAULT_HALF_LIFE_DAYS,\n", ""))),
    m("R4-19", "the last pairing fault in input order is refused",
      (FAULTS, FAULTS.replace("min(faults)", "max(faults)"))),
    m("R4-20", "the first pairing fault in episode order is refused",
      (FAULTS, FAULTS.replace("min(faults)", "faults[0]"))),
    m("R4-21", "duplicates found in episode order, not input order",
      ("    for case in sorted(cases, key=lambda item: item.position):", "    for case in cases:")),
    m("R4-22", "a repeated label is not a duplicate",
      ("        if slot in slots or label in labels:", "        if slot in slots:")),
    m("R4-23", "a repeated slot is not a duplicate",
      ("        if slot in slots or label in labels:", "        if label in labels:")),
    m("R4-24", "an advisor case's missing label counts as a repeated one",
      ("        if label is not None:\n            labels.add(label)\n    return tuple(cases)",
       "        labels.add(label)\n    return tuple(cases)")),
    m("R4-25", "a record refusal names the attempts",
      ("    return PairedInput.RECORDS, position", "    return PairedInput.ATTEMPTS, position")),
    m("R4-26", "a journal refusal names the records",
      ("        item = (PairedInput.ATTEMPTS, position)", "        item = (PairedInput.RECORDS, position)")),
    m("R4-27", "a holdout refusal names the records",
      ("        item = (PairedInput.HOLDOUT, position)", "        item = (PairedInput.RECORDS, position)")),
    m("R4-28", "MISSING_LABEL names the holdout",
      ("        _refuse(PairedRefusal.MISSING_LABEL, _record(min(missing)))",
       "        _refuse(PairedRefusal.MISSING_LABEL, (PairedInput.HOLDOUT, min(missing)))")),
    m("R4-29", "the error's source is never set",
      ("        self.source = None if item is None else item[0]", "        self.source = None")),
    m("R4-30", "the message names no input",
      ('        where = "" if item is None else f" at {item[0].value.lower()} item {item[1]}"',
       '        where = "" if item is None else f" at item {item[1]}"')),
    m("R4-31", "MISMATCH at the earlier run of the case",
      (MISMATCH, "            faults.append((min(case.baseline.position, case.candidate.position),"
       " PairedRefusal.MISMATCH))")),
    m("R4-32", "a mismatched case is accepted", (MISMATCH, "            pass")),
    m("R4-33", "an unpaired episode is skipped silently",
      ("            faults.append((lone.position, PairedRefusal.UNPAIRED))\n            continue",
       "            continue")),
    m("R4-34", "the advisor skip tests the label only",
      ("        if ref is None or climatology is None:  # an advisor case: no label, no climatology",
       "        if ref is None:  # an advisor case: no label, no climatology")),
    m("R4-35", "the holdout is read before the cases are paired",
      ("    _journal(criteria, runs, attempts)\n    cases = _cases(runs)",
       "    _journal(criteria, runs, attempts)\n    tuple(holdout)\n    cases = _cases(runs)")),
    m("R4-36", "OPEN_WINDOW after the holdout is read (R3-04 on the current text)",
      (OPEN_WINDOW, ""),
      (LABELS_THEN_SIDES,
       "    labels = _holdout(cases, holdout, as_of_ms)\n" + OPEN_WINDOW + "    sides = {")),
    m("R4-37", "MISLABELLED after the holdout is read (R3-05 on the current text)",
      (MISLABELLED, ""),
      (LABELS_THEN_SIDES,
       "    labels = _holdout(cases, holdout, as_of_ms)\n"
       "    for late in sorted(runs.values(), key=lambda run: run.position):\n"
       "        if criteria.evidence is EvidenceSource.FORWARD_SHADOW"
       " and late.record.asked_after_label:\n"
       "            _refuse(PairedRefusal.MISLABELLED, _record(late.position))\n"
       "    sides = {")),
    m("R4-38", "FAILED rows must equal every failed run (R3-07 on the current text)",
      ("            if score.n_failed > sum(side.count(outcome) for outcome in _FAILURES):",
       "            if score.n_failed != sum(side.count(outcome) for outcome in _FAILURES):")),
    m("R4-39", "the cadence grid is absolute (R3-01 on the current text)",
      ("            and (as_of_ms - start) % (self.cadence_s * SECOND_MS) == 0\n",
       "            and as_of_ms % (self.cadence_s * SECOND_MS) == 0\n")),
    m("R4-40", "EARLY from the window end (R3-11 on the current text)",
      ("        if label.resolved_ms < case.key.label_available_after_ms:",
       "        if label.resolved_ms < case.key.as_of_ms + case.key.horizon_s * SECOND_MS:")),
    m("R4-41", "as_of 0 is INPUT (R3-13 on the current text)",
      ("    if type(criteria) is not PairedCriteria or not _in_range(as_of_ms, 0):",
       "    if type(criteria) is not PairedCriteria or not _in_range(as_of_ms, 1):")),
    m("R4-42", "the paired lag is 0", (LAG, "    lag = 0")),
    m("R4-43", "the paired lag counted in cycles of two symbols",
      (LAG, "    lag = 2 * (hac_lag(criteria.horizon_s, criteria.cadence_s) + 1) - 1")),
    m("R4-44", "Brier at 12 digits before 1E-9 (RV24 on the current text)",
      ("_CTX: Final = Context(prec=50, rounding=ROUND_HALF_EVEN)",
       "_CTX: Final = Context(prec=12, rounding=ROUND_HALF_EVEN)")),
]


PAIRED_KEYS = (
    "symbol", "as_of_ms", "pack_sha256", "non_card_request_bytes_sha256",
    "calibration_snapshot_ref", "routing_snapshot_ref", "climatology",
    "label_available_after_ms", "later_label_ref",
)
PAIRED_BLOCK = "_PAIRED: Final = (\n" + "".join(f'    "{key}",\n' for key in PAIRED_KEYS) + ")"
R5 = [
    *[
        m(f"R5-PAIR-{key}", f"{key} is not a pairing key (PAIR-* on the current text)",
          (PAIRED_BLOCK, PAIRED_BLOCK.replace(f'    "{key}",\n', "")))
        for key in PAIRED_KEYS
    ],
    m("R5-07", "a case with one side passes the pairing (PE07)",
      ("        if len(sides) < len(Variant):", "        if not sides:")),
    m("R5-08", "an attempt without a record is accepted (PE08)",
      ("        if key not in by_run:\n            _refuse(PairedRefusal.DROPPED, item)",
       "        if False:\n            _refuse(PairedRefusal.DROPPED, item)")),
    m("R5-34", "one card may run one case twice (PE34)",
      ("        if key in runs:", "        if False:")),
    m("R5-35", "a journal entry may repeat (PE35)",
      ("        if key in seen:", "        if False:")),
    m("R5-RV34", "a duplicate holdout row is accepted",
      ("        if label.label_id in labels:", "        if False:")),
    m("R5-RV35", "DROPPED without its item",
      ("        _refuse(PairedRefusal.DROPPED, item)", "        _refuse(PairedRefusal.DROPPED)")),
    m("R5-RV45", "UNATTEMPTED at the last position",
      ("_record(min(unattempted))", "_record(max(unattempted))")),
    m("R5-RV46", "MISSING_LABEL at the last position",
      ("_record(min(missing))", "_record(max(missing))")),
    m("R5-RV48", "a pairing fault without its item",
      (FAULTS, FAULTS.replace("_refuse(code, _record(position))", "_refuse(code)"))),
    m("R5-RV49", "a slot or label DUPLICATE at the earlier run of the later case",
      ("            _refuse(PairedRefusal.DUPLICATE, _record(case.position))",
       "            _refuse(PairedRefusal.DUPLICATE,"
       " _record(min(case.baseline.position, case.candidate.position)))")),
    m("R5-FX28", "failed runs are left out of the scores",
      ("            sides[variant].add(row, label.outcome, paired=paired)",
       "            if record.scored:\n                sides[variant].add(row, label.outcome, paired=paired)")),
    m("R5-FX41", "VOID and EXCLUDED_LATE cases go on to be scored",
      ("        if label.outcome is None:  # VOID or EXCLUDED_LATE\n            continue\n", "")),
    m("R5-R3-08", "a failed run on a VOID/EXCLUDED_LATE case goes on",
      ("        if label.outcome is None:  # VOID or EXCLUDED_LATE",
       "        if label.outcome is None and all(r.scored for r in"
       " (case.baseline.record, case.candidate.record)):")),
    m("R5-R3-15", "a forward run must also be ANSWERED before its window ends",
      (ASKED, "        return self.requested_ms + (self.latency_ms or 0)"
       " >= self.as_of_ms + self.horizon_s * SECOND_MS")),
    m("R5-R3-18", "a FORECAST row's climatology is uniform",
      ("        clim=clim,",
       "        clim=clim if triplet is None else (Fraction(1, 3), Fraction(1, 3), Fraction(1, 3)),")),
]


def table() -> list[dict[str, object]]:
    found: list[dict[str, object]] = []
    for item in json.loads(R2.read_text(encoding="utf-8")):
        found.append(
            {"id": item["id"], "edit": item.get("edit", ""), "edits": [[item["old"], item["new"]]]}
        )
    found.extend(reviewer_r3())
    found.extend(R4)
    found.extend(R5)
    return found


def pytest(env: dict[str, str], name: str, *extra: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [PYTHON, "-m", "pytest", "-q", "-p", "no:cacheprovider",
         "--basetemp=" + str(HERE / "pt" / name), *extra],
        cwd=TREE, env=env, capture_output=True, text=True, timeout=900, check=False,
    )


def main() -> None:
    chosen = set(sys.argv[1:])
    entries = table()
    (HERE / "mutations.json").write_text(json.dumps(entries, indent=1), encoding="utf-8")
    if COPY.exists():
        shutil.rmtree(COPY)
    shutil.copytree(TREE / "src", COPY, ignore=shutil.ignore_patterns("__pycache__"))
    env = {**os.environ, "PYTHONPATH": str(COPY), "PYTHONDONTWRITEBYTECODE": "1"}
    original = MODULE.read_bytes()
    text = original.decode("utf-8")
    lines: list[str] = []
    try:
        for mutation in entries:
            if chosen and mutation["id"] not in chosen:
                continue
            mutated = text
            stale = None
            for old, new in mutation["edits"]:  # type: ignore[union-attr]
                count = mutated.count(old)
                if count != 1:
                    stale = count
                    break
                mutated = mutated.replace(old, new)
            if stale is not None:
                lines.append(f"{mutation['id']} STALE_{stale} :: {mutation['edit']}")
                print(lines[-1], flush=True)
                continue
            MODULE.write_bytes(mutated.encode("utf-8"))
            run = pytest(env, str(mutation["id"]), TESTS)
            fails = [
                ln.split("::", 1)[-1].split(" - ")[0]
                for ln in run.stdout.splitlines()
                if ln.startswith(("FAILED", "ERROR"))
            ]
            tail = [ln for ln in run.stdout.splitlines() if ln.strip()][-1:]
            verdict = "KILLED" if run.returncode != 0 else "SURVIVED"
            lines.append(
                f"{mutation['id']} {verdict} rc={run.returncode} :: {mutation['edit']} :: "
                f"{tail[0] if tail else ''} :: {fails[:3]}"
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
