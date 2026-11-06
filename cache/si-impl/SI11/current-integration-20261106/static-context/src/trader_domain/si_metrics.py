"""The metric vocabulary of the self-improvement pipeline: metric ids, the hard-guard metrics, the
v1 catalogue rows, and the direction and the test of a pre-registered gain (L0).

Owner document: the self-improvement and safe-box plan (.cache/si-design/PLAN.md), task SI11 (SI
    L0 vocabulary; its file list names si_metrics.py), section 4.10 F3 (the metric is in the
    catalogue) and 4.10.1 (SIProposal v1: gain {claim, primary {metric_id, direction, mde,
    horizon_events, horizon_days_max, test (MSPRT, BOOTSTRAP_LCB, HL_CI, BINOMIAL or
    POISSON_RATIO)}, guardrails[], alpha "0.05"}; "Metric catalogue v1 (ADV-18)").
Filled in: the self-improvement pipeline, task SI11 (after SI0; worktree-eligible).

What is fixed here:

* A metric id is ``DOMAIN.NAME``, optionally followed by one label value in braces
  (``SYS.CPU_PCT{core}``). A catalogue row names the label it takes (``SYS.CPU_PCT{service}``);
  an id refers to a row when its ``DOMAIN.NAME`` part is the row's and it carries a label value
  exactly when the row has a label.
* ``HARD_GUARD_METRICS`` is the closed list of 4.10.1. The authoritative copy is frozen safe-box
  data (the safe box keeps its own copies of these names, SI12, with a parity test); this one is
  the program side's.
* ``CATALOGUE_V1`` holds the plan's v1 rows of the append-only sictl catalogue. At runtime the
  catalogue is src/trader/si/data/metrics.toml (task SI17), which starts from these rows and only
  appends; a row is never removed or renamed.
* ``MetricDirection`` is the direction the change is expected to move its primary metric;
  ``GainTest`` is the pre-registered test; ``GAIN_ALPHA`` is the one alpha the plan allows.

Fail closed: a malformed id raises ``ValueError`` (a value of the wrong type ``TypeError``). No
I/O, no clock, no randomness, no float.
"""

import re
from dataclasses import dataclass
from decimal import Decimal
from enum import StrEnum
from typing import Final

METRIC_ID_MAX_CHARS: Final = 96
"""An upper bound on a metric id with its label value (4.10.1 fields are bounded)."""
_METRIC_ID: Final = re.compile(
    r"\A(?P<base>[A-Z][A-Z0-9_]*\.[A-Z][A-Z0-9_]*)(?:\{(?P<label>[A-Za-z0-9_]{1,48})\})?\Z"
)
_ROW: Final = re.compile(
    r"\A(?P<base>[A-Z][A-Z0-9_]*\.[A-Z][A-Z0-9_]*)(?:\{(?P<label>[a-z_]+)\})?\Z"
)

GAIN_ALPHA: Final = Decimal("0.05")
"""4.10.1: alpha "0.05" (one-sided, 4.10 F3 and P9)."""


class MetricDirection(StrEnum):
    """The direction the change is expected to move its primary metric (4.10.1 ``direction``)."""

    INCREASE = "INCREASE"
    DECREASE = "DECREASE"


class GainTest(StrEnum):
    """The pre-registered test of the primary metric (4.10.1, verbatim)."""

    MSPRT = "MSPRT"
    BOOTSTRAP_LCB = "BOOTSTRAP_LCB"
    HL_CI = "HL_CI"
    BINOMIAL = "BINOMIAL"
    POISSON_RATIO = "POISSON_RATIO"


@dataclass(frozen=True, slots=True)
class MetricRow:
    """One catalogue row: ``DOMAIN.NAME`` and the name of its label (None when it has none)."""

    base: str
    label: str | None

    def __post_init__(self) -> None:
        base: object = self.base
        label: object = self.label
        if not isinstance(base, str) or (label is not None and not isinstance(label, str)):
            raise TypeError("a metric row is a string base and an optional string label")
        match = _ROW.fullmatch(self.text)
        if match is None or match["base"] != self.base:
            raise ValueError(f"not a catalogue row: {self.text!r}")

    @property
    def text(self) -> str:
        """The row as the plan writes it (``SYS.CPU_PCT{service}``)."""
        return self.base if self.label is None else f"{self.base}{{{self.label}}}"


def metric_row(text: str) -> MetricRow:
    """The catalogue row written as ``text`` (``SYS.CPU_PCT{service}``); ValueError if malformed."""
    if not isinstance(text, str):
        raise TypeError("a catalogue row is a string")
    match = _ROW.fullmatch(text)
    if match is None:
        raise ValueError(f"not a catalogue row: {text!r}")
    return MetricRow(match["base"], match["label"])


HARD_GUARD_METRICS: Final = frozenset(
    {
        "PROT.UNPROTECTED_SECONDS",
        "RECON.MISMATCH_COUNT",
        "RISK.UNEXPECTED_DECISION_DIFF",
        "GUARD.REFUSALS",
    }
)
"""4.10.1 "Hard-guard metrics, frozen safe-box data (closed list)"."""

CATALOGUE_V1: Final = tuple(
    metric_row(text)
    for text in (
        "EXEC.ENTRY_SLIPPAGE_BPS",
        "EXEC.FILL_RATIO",
        "EXEC.ORDER_RTT_P99_MS",
        "EXEC.REJECT_RATE",
        "RISK.DECIDE_P99_MS",
        "CORE.LOOP_LAG_P99_MS",
        "CORE.FIRE_TO_WIRE_P99_MS",
        "CORE.EXCEPTIONS_PER_DAY{signature}",
        "CORE.RSS_MB",
        "DATA.STREAM_GAP_S_PER_DAY",
        "BRAIN.SCHEMA_FAIL_RATE",
        "BRAIN.BRIER_SKILL",
        "STRAT.NET_R_PER_TRADE",
        "OPP.CATCH_RATE",
        "OPP.MISSED_RATE{reason}",
        "NOTIFY.DELIVERY_FAIL",
        "PORTAL.SSE_LAG_P95_MS",
        "SYS.CPU_PCT{service}",
        "SYS.DISK_GROWTH_GB_DAY",
        "LAB.TRIALS_PER_DAY",
    )
)
"""4.10.1 "The rest, an append-only sictl catalogue": the v1 rows, in the plan's order."""


@dataclass(frozen=True, slots=True)
class MetricId:
    """A parsed metric id: the ``DOMAIN.NAME`` part and the label value (None when absent)."""

    base: str
    label_value: str | None


def parse_metric_id(text: str) -> MetricId:
    """Split ``text`` into its ``DOMAIN.NAME`` part and its label value; ValueError if malformed."""
    if not isinstance(text, str):
        raise TypeError("a metric id is a string")
    if len(text) > METRIC_ID_MAX_CHARS:
        raise ValueError(f"a metric id has at most {METRIC_ID_MAX_CHARS} characters")
    match = _METRIC_ID.fullmatch(text)
    if match is None:
        raise ValueError(f"not a metric id: {text!r}")
    return MetricId(match["base"], match["label"])


def catalogue_row(text: str, rows: tuple[MetricRow, ...] = CATALOGUE_V1) -> MetricRow | None:
    """The row of ``rows`` that the metric id ``text`` refers to, or None.

    The id refers to a row when its ``DOMAIN.NAME`` is the row's and it carries a label value
    exactly when the row has a label (``SYS.CPU_PCT{core}`` refers to ``SYS.CPU_PCT{service}``;
    ``SYS.CPU_PCT`` alone refers to no row)."""
    metric = parse_metric_id(text)
    for row in rows:
        if row.base == metric.base and (row.label is None) == (metric.label_value is None):
            return row
    return None


def is_hard_guard(text: str) -> bool:
    """True when the metric id ``text`` is one of the hard-guard metrics (they take no label)."""
    metric = parse_metric_id(text)
    return metric.label_value is None and metric.base in HARD_GUARD_METRICS


def in_catalogue(text: str, rows: tuple[MetricRow, ...] = CATALOGUE_V1) -> bool:
    """4.10 F3 "the metric is in the catalogue": a hard-guard metric or a row of ``rows``."""
    return is_hard_guard(text) or catalogue_row(text, rows) is not None
