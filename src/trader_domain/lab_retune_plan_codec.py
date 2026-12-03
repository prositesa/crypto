"""The canonical bytes of a pre-registered re-tune study plan, and their strict reader (L0).

Owner document: .cache/learning-design/PLAN.md, task LE12 "Lab bridge" (PLAN.md:1384-1399):
    "Every evaluated candidate is a trial in the ledger, failures included"; its delivery note
    (PLAN.md:1788): "Every attempted trial counts in the existing ledger and multiple-testing
    budget; pin data/code/seed"; the Phase 12 plan (.cache/p12-design/PLAN.md:372 and :966): "the
    pre-registration is chained BEFORE the job" and "ExperimentRegistry chains a pre-registration
    (spec hash, grid, window, universe rule, models, seed, success keys) BEFORE the job file is
    spooled"; .cache/ROADMAP.md:450 (LE-12).
Filled in: Phase 15 (LE12), the study plan codec slice.

"Which exact bytes carry a pre-registered study plan into a Lab job, and which plan do they hold?"
``study_plan_bytes`` writes ``canonical_bytes(plan.to_payload())``: the very payload whose
``content_id`` is the plan's ``study_id`` (``lab_retune_plan``), so the bytes are the pre-image of
the id and one pre-registration. ``decode_study_plan(data, study_id=...)`` gives back exactly that
plan, or refuses, in this order:

1. the argument types: ``data`` exactly ``bytes`` and ``study_id`` exactly ``str``;
2. the byte bound ``MAX_STUDY_PLAN_BYTES``, checked BEFORE the bytes are parsed;
3. ``canonical_json.loads_strict``;
4. the keys: the eight required keys (``PLAN_KEYS``) and optional ``source_event_ref``, and in
   ``design`` exactly the field names of ``RetuneStudyDesign`` (``DESIGN_KEYS``, read through
   ``dataclasses.fields``, so a field added to the design is a key here too);
5. the JSON types: an int field (``window_end_ns``, ``window_start_ns``, an int
   ``slot_start_ns`` and every design field but ``stress_multiple``) is exactly a JSON integer,
   so ``true`` and ``false`` are refused; ``stress_multiple`` (``DECIMAL_DESIGN_KEYS``) is a JSON
   string read as a ``Decimal``; ``reason`` is a string read through ``RetuneReason(value)``;
   ``slot_start_ns`` is ``null`` or an integer; ``candidate_ids`` is an array of strings;
   ``lineage_id`` and ``status_quo_id`` are strings; ``source_event_ref`` is a string or null;
6. ``RetuneStudyDesign`` and ``RetuneStudyPlan`` are built through their constructors, so every
   rule of the record applies (a lineage id, a due reason, the slot rules, the window, the
   roster and the candidate cap);
7. the payload's ``window_start_ns`` must be the plan's (its window end minus
   ``design.window_ns``); the bytes must be exactly ``canonical_bytes(plan.to_payload())`` (white
   space, key order, number and decimal spelling and escapes included); and the plan's
   ``study_id`` must be the ``study_id`` the caller pre-registered. An absent event reference
   preserves the old wire. Its explicit null is not canonical: the plan omits a None reference.

Every refusal caused by the bytes is one ``RetunePlanCodecError`` (a ``ValueError``), chained to
the refusal of the reader or constructor that caused it, when one did (``CanonicalJsonError``,
``InvalidOperation``, the ``ValueError`` of ``RetuneReason``, ``RetuneDesignError`` or
``RetuneStudyPlanError``). A wrong argument type is a ``TypeError``.

Decisions the plans leave open, taken here (each only tightens or is neutral):

1. ``MAX_STUDY_PLAN_BYTES`` is 8,192 bytes. The largest plan whose candidate ids are grid ids (81
   ids of 30 characters, a 40-character lineage id, QUIET_DAYS, every instant at the year-9999
   bound and the widest design values) without an event reference is 3,103 bytes. The optional
   reference uses the existing 160-character Ref bound, so produced plans still fit with room
   to spare; only a plan built by hand with longer ids can exceed the bound, and
   ``study_plan_bytes`` refuses such a plan too, so the writer never forms bytes its own reader
   refuses.
2. A decimal is read back as its canonical value, not the spelling the plan was built with: the
   default ``stress_multiple`` ``Decimal("2.0")`` is written ``"2"`` and read as ``Decimal("2")``,
   an equal design with the same id (``2.0`` and ``2`` are one canonical decimal).
3. The window start is not an input of the record. It is compared on its own before the bytes
   are, so a forged window start is named as such.
4. A refusal shows at most ``ID_TEXT_MAX`` characters of one foreign text and names at most
   ``NAMED_IDS_MAX`` foreign keys (the bounds of ``lab_retune_plan``).

What its output is: DATA only. A decoded plan carries no authority beyond the plan it is; it is
the plan the caller pre-registered under ``study_id``, nothing more.

No I/O, no clock read, no float, no randomness.
"""

from collections.abc import Iterable
from dataclasses import fields
from decimal import Decimal, InvalidOperation
from typing import Any, Final

from trader_domain.canonical_json import CanonicalJsonError, canonical_bytes, loads_strict
from trader_domain.lab_retune_design import RetuneDesignError, RetuneStudyDesign
from trader_domain.lab_retune_plan import (
    ID_TEXT_MAX,
    NAMED_IDS_MAX,
    RetuneStudyPlan,
    RetuneStudyPlanError,
)
from trader_domain.lab_retune_schedule import RetuneReason

MAX_STUDY_PLAN_BYTES: Final = 8 * 1024
"""Engineering bound, no document id: the most bytes of one study plan (decision 1)."""

PLAN_KEYS: Final = frozenset(
    {
        "candidate_ids",
        "design",
        "lineage_id",
        "reason",
        "slot_start_ns",
        "status_quo_id",
        "window_end_ns",
        "window_start_ns",
    }
)
"""The required top-level keys, unchanged for plans without a source event reference."""

OPTIONAL_PLAN_KEYS: Final = frozenset({"source_event_ref"})

DESIGN_KEYS: Final = frozenset(field.name for field in fields(RetuneStudyDesign))
"""The keys of the ``design`` object: every field of ``RetuneStudyDesign`` by name."""

DECIMAL_DESIGN_KEYS: Final = frozenset({"stress_multiple"})
"""The design fields written as a decimal string; every other design field is an int."""


class RetunePlanCodecError(ValueError):
    """Bytes that do not hold exactly the pre-registered study plan, or a plan too big to write."""


def _named(names: Iterable[str]) -> str:
    """The count of ``names`` and the first ``NAMED_IDS_MAX`` in sorted order, each cut."""
    ordered = sorted(names)
    if not ordered:
        return "0"
    shown = ", ".join(repr(name[:ID_TEXT_MAX]) for name in ordered[:NAMED_IDS_MAX])
    rest = len(ordered) - NAMED_IDS_MAX
    more = f" and {rest} more" if rest > 0 else ""
    return f"{len(ordered)} ({shown}{more})"


def _require_within_bound(data: bytes) -> None:
    if len(data) > MAX_STUDY_PLAN_BYTES:
        raise RetunePlanCodecError(
            f"a study plan is at most {MAX_STUDY_PLAN_BYTES} bytes, not {len(data)}"
        )


def _parse(data: bytes) -> object:
    try:
        return loads_strict(data)
    except CanonicalJsonError as error:
        raise RetunePlanCodecError(f"the bytes are not strict JSON: {error}") from error


def _object(
    name: str,
    value: object,
    keys: frozenset[str],
    *,
    optional_keys: frozenset[str] = frozenset(),
) -> dict[str, object]:
    """``value`` when it has all required keys and only the admitted optional keys."""
    if type(value) is not dict:
        raise RetunePlanCodecError(f"{name} must be a JSON object, not {type(value).__name__}")
    missing = keys - value.keys()
    extra = value.keys() - keys
    extra -= optional_keys
    if missing or extra:
        raise RetunePlanCodecError(
            f"{name} must have exactly its keys: missing {_named(missing)}; extra {_named(extra)}"
        )
    return value


def _int(name: str, value: object) -> int:
    """``value`` when it is exactly a JSON integer: ``true`` and ``false`` are refused."""
    if type(value) is not int:
        raise RetunePlanCodecError(f"{name} must be a JSON integer, not {type(value).__name__}")
    return value


def _str(name: str, value: object) -> str:
    if type(value) is not str:
        raise RetunePlanCodecError(f"{name} must be a JSON string, not {type(value).__name__}")
    return value


def _decimal(name: str, value: object) -> Decimal:
    """A JSON string read as a ``Decimal``; its canonical spelling is checked in step 7."""
    text = _str(name, value)
    try:
        return Decimal(text)
    except InvalidOperation as error:
        raise RetunePlanCodecError(f"{name} is not a decimal: {text[:ID_TEXT_MAX]!r}") from error


def _reason(value: object) -> RetuneReason:
    text = _str("reason", value)
    try:
        return RetuneReason(text)
    except ValueError as error:
        raise RetunePlanCodecError(f"not a re-tune reason: {text[:ID_TEXT_MAX]!r}") from error


def _slot(value: object) -> int | None:
    return None if value is None else _int("slot_start_ns", value)


def _candidate_ids(value: object) -> tuple[str, ...]:
    if type(value) is not list:
        raise RetunePlanCodecError(
            f"candidate_ids must be a JSON array, not {type(value).__name__}"
        )
    return tuple(_str("a candidate id", item) for item in value)


def _design_values(value: object) -> dict[str, Any]:
    """Step 5 for the design: every field by its JSON type, in key order."""
    design = _object("design", value, DESIGN_KEYS)
    return {
        name: (
            _decimal(f"design.{name}", design[name])
            if name in DECIMAL_DESIGN_KEYS
            else _int(f"design.{name}", design[name])
        )
        for name in sorted(DESIGN_KEYS)
    }


def _built_design(values: dict[str, Any]) -> RetuneStudyDesign:
    try:
        return RetuneStudyDesign(**values)
    except RetuneDesignError as error:
        raise RetunePlanCodecError(f"the study design refuses the bytes: {error}") from error


def _require_canonical(plan: RetuneStudyPlan, data: bytes) -> None:
    try:
        expected = canonical_bytes(plan.to_payload())
    except CanonicalJsonError as error:
        raise RetunePlanCodecError(
            f"the plan the bytes hold has no canonical form: {error}"
        ) from error
    if expected != data:
        raise RetunePlanCodecError("the bytes are not the canonical form of the plan they hold")


def study_plan_bytes(plan: RetuneStudyPlan) -> bytes:
    """The canonical bytes of ``plan``: exactly the bytes its ``study_id`` hashes.

    Raises:
        TypeError: ``plan`` is not exactly a ``RetuneStudyPlan``.
        CanonicalJsonError: the plan has no canonical form (a plan built by hand with a lone
            surrogate in an id, or a ``stress_multiple`` of more than 40 digits); its
            ``study_id`` gives the same refusal.
        RetunePlanCodecError: its bytes exceed ``MAX_STUDY_PLAN_BYTES`` (decision 1).
    """
    if type(plan) is not RetuneStudyPlan:
        raise TypeError("plan must be a RetuneStudyPlan")
    written = canonical_bytes(plan.to_payload())
    _require_within_bound(written)
    return written


def decode_study_plan(data: bytes, *, study_id: str) -> RetuneStudyPlan:
    """The plan ``data`` holds, when it is exactly the plan pre-registered as ``study_id``.

    See the module docstring for the order of the checks.

    Raises:
        TypeError: ``data`` is not exactly ``bytes`` or ``study_id`` not exactly a ``str``.
        RetunePlanCodecError: the bytes exceed the bound, are not strict JSON, do not have
            exactly the keys and JSON types of a plan, hold a design or a plan its record
            refuses, carry another window start, are not the canonical bytes of the plan they
            hold, or hold another study than ``study_id``.
    """
    if type(data) is not bytes:
        raise TypeError(f"data must be bytes, not {type(data).__name__}")
    if type(study_id) is not str:
        raise TypeError(f"study_id must be a str, not {type(study_id).__name__}")
    _require_within_bound(data)
    top = _object("the study plan", _parse(data), PLAN_KEYS, optional_keys=OPTIONAL_PLAN_KEYS)
    design_values = _design_values(top["design"])
    candidate_ids = _candidate_ids(top["candidate_ids"])
    lineage_id = _str("lineage_id", top["lineage_id"])
    reason = _reason(top["reason"])
    slot_start_ns = _slot(top["slot_start_ns"])
    status_quo_id = _str("status_quo_id", top["status_quo_id"])
    window_end_ns = _int("window_end_ns", top["window_end_ns"])
    window_start_ns = _int("window_start_ns", top["window_start_ns"])
    event_ref = top.get("source_event_ref")
    source_event_ref = None if event_ref is None else _str("source_event_ref", event_ref)
    design = _built_design(design_values)
    try:
        plan = RetuneStudyPlan(
            lineage_id=lineage_id,
            reason=reason,
            slot_start_ns=slot_start_ns,
            window_end_ns=window_end_ns,
            design=design,
            candidate_ids=candidate_ids,
            status_quo_id=status_quo_id,
            source_event_ref=source_event_ref,
        )
    except RetuneStudyPlanError as error:
        raise RetunePlanCodecError(f"the study plan record refuses the bytes: {error}") from error
    if window_start_ns != plan.window_start_ns:
        raise RetunePlanCodecError(
            f"window_start_ns is not the plan's {plan.window_start_ns}: "
            "its window end minus design.window_ns"
        )
    _require_canonical(plan, data)
    if plan.study_id != study_id:
        raise RetunePlanCodecError(
            f"the bytes hold study {plan.study_id}, not {study_id[:ID_TEXT_MAX]!r}"
        )
    return plan
