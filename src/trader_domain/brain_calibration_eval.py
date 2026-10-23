"""Offline evaluation of a cell's calibration: raw against mapped on held-out days (L0).

"Would this cell's power map have helped on days it had not seen, and how do its raw and mapped
forecasts compare?" A reducer over rows the caller supplies; it activates nothing, calls no
provider and reads no clock. Brain plan task B3 and the decision-quality requirement "Calibrate
reported confidence" (2026-10-22 table):

* Input: one cell's resolved FORECAST rows (``brain_scoring.ScoredForecast``), each resolved at or
  before ``as_of_ms``, and an explicit ``EvidenceQualification``. Any other row is REFUSED
  (``CalibrationEvalError``), never silently dropped, so the cohort hash covers exactly the rows
  evaluated: a label resolved after ``as_of_ms`` (FUTURE), EXCLUDED_LATE (LATE), VOID, PENDING,
  an ABSTAIN or a technical failure (NOT_FORECAST), a (cycle, symbol) given twice (DUPLICATE).
* The cohort is scored once by ``cell_score``; its ``n_eff`` (Kish and HAC, never a raw count or a
  caller's guess) feeds ``calibrate_cell``, which applies the B3 rule unchanged: fitted from
  n_eff 150 (with a predecessor's 30% prior), accepted on a walk-forward gain of 0.002 nats,
  otherwise the prior or the identity.
* The held-out comparison uses the folds of ``walk_forward``: each UTC day of the cohort is mapped
  by ``fit_power`` over the rows whose labels were resolved at or before that day began, once at
  least 150 such rows exist, and the day's own rows are mapped by ``power_map``. The raw and the
  mapped rows of those days are scored by ``cell_score`` (Brier, log loss, ECE, Murphy REL, RES
  and UNC, with n_eff from the same rows) and ``confidence_review`` (stated against realised,
  shown from n_eff 30). ``eval_rows`` and ``gain_nats`` are the walk-forward values of
  ``calibrate_cell``. It is INSUFFICIENT_DATA when ``calibrate_cell`` scored no walk-forward day.
* A recommendation (the ``CellCalibration`` of ``calibrate_cell``) is given for QUALIFIED
  evidence only; UNQUALIFIED evidence is evaluated and never recommends a map. It is a proposal
  for the learning plan's governance (LE3), never an activation.

The stated-confidence buckets of ``confidence_review`` read the stated confidence and whether the
outcome was the unique top class. A power map keeps both (it never rewrites a stated confidence,
C7, and ``p^a`` keeps the order of the classes), so the mapped buckets show what the raw ones
show; the map's effect on the probabilities is in the Brier score, the log loss, the ECE and
Murphy REL.

Floors: 150 (``brain_calibration.DEFAULT_MIN_N_EFF``), 30 (``brain_pack.MIN_CALIBRATION_N_EFF``,
inside ``confidence_review``) and 0.002 (``brain_calibration.MIN_GAIN_NATS``, inside
``calibrate_cell``) are reused; this module adds no threshold and no second fitter. Inputs never
include trade PnL (M57). The order of the rows never changes a byte of the report or its hash.

Owner document: the brain plan of 2026-10-15, task B3 (calibration; walk-forward by UTC day) and
    AMENDMENT 3 (c) (n_eff 30, INSUFFICIENT_DATA); docs/spec/decision-quality-requirements
    -2026-10-19.md, the 2026-10-22 row "Calibrate reported confidence"; the calibration gap map
    of 2026-10-22 (acceptance item "Measure calibration and reduce overconfidence").
Filled in: the early brain (decision-quality task DQ-CAL-EVAL, 2026-10-23), after Stage A.

Qualification: rows derived from the recorded cohort (``brain_calibration_cohort``: every
observation TIMING_UNQUALIFIED and CLI_MAJOR_UNQUALIFIED) are UNQUALIFIED. Nothing in the tree
proves yet that a label was available at decision time, so no caller holds QUALIFIED evidence
today; the flag exists so that a later owner of that proof can say so explicitly.

Pure L0: no I/O, no clock, no randomness.
"""

