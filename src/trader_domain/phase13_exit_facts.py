"""BT22b: the L0 producers of the Phase 13 exit facts (plan BT22).

Owner document: the Phase 12/13 plan (.cache/p12-design/PLAN.md), task BT22 as simplified:
one transport-spy session over paper, shadow and calibration, with the existing static write
confinement reused. C15 removes ``paper_soak_days``; BT18 keeps calibration labels on paper rows.

``phase13_exit.evaluate_exit`` judges one frozen ``Phase13ExitFacts``; this module produces that
record from observed DATA:

* ``audit_requests`` counts, per origin, what a transport spy recorded over one session: every
  request, the non-GET ones and the order-creating ones;
* ``label_census`` counts the paper rows and the rows without a calibration label;
* ``void_soak_absent`` checks that no setting key names the void soak;
* ``assemble_exit_facts`` combines those observations with the existing client-ID and recovery
  evidence facts, without launching duplicate twin-collision or gap-replay campaigns.

A source given as ``None`` (not measured) gives a ``None`` fact, which ``evaluate_exit`` judges
UNKNOWN; it never becomes 0, and a soak scan that did not run never becomes "absent".

Observation is independent of positive HTTP traffic. Explicit ``OriginCoverage`` describes
actual operation execution and settled owned cleanup: a complete local operation can observe
zero requests. Missing, pending, failed or recording-incomplete coverage cannot attest zero.
For compatibility, request-only callers without coverage retain their original interpretation:
a nonempty request observation covers that origin, an empty one does not. Observed writes and
policy denials always remain measured failures beside missing or incomplete coverage.

Order-creating. A request is order-creating when its method is not GET and its path equals, or
lies under (``path + "/"``), the path of a ``WriteRow`` whose operation creates an order
(ORDER_NEW, ALGO_NEW). The sub-path rule catches a venue's test endpoint below its order path by
its place in the venue table, without this module naming it. Any non-GET method on such a path
counts, not only the row's own, and paths are compared without ASCII case: a zero key is judged
conservatively and the venue's routing is not assumed. The rows are an explicit input: this
module holds no endpoint table.

Completeness. ``shadow_order_creating_requests`` is only as complete as the ``WriteRow`` set it
is given: a request on an order-creating path that no given row names (a subset table, or a
venue batch endpoint, which the current venue write table has no row for) is not counted as
order-creating. ``paper_non_get_requests`` does not depend on the rows: it counts every non-GET
of every origin, so such a request still FAILS the exit (pinned by the tests). The BT22 shell
must feed the complete order-creating row set for the SHADOW key's own fact to be exact.

Grammar. A method is the exact token ``[A-Z]{1,16}``: HTTP methods are case-sensitive (RFC 9110
section 9.1), so a lower case ``get`` is not GET and is refused, never folded. A path is ``/`` or
``/segment`` repeated, each segment of RFC 3986 unreserved characters, at most one trailing ``/``
(a venue row has none), no ``.`` segment, no ``..`` anywhere and at most ``MAX_PATH_LENGTH``
characters. White space, ``?``, ``#``, ``%`` (an encoded ``/``, ``.`` or ``?`` could hide a
sub-path or a parent step) and ``\\`` are refused, never normalised.

What is deliberately NOT here (recorded debt, never invented): proof that the spy was attached for
the whole session is the shell's (BT22 ``tests/security/test_paper_zero_writes.py``); this kernel
counts what it is given. ``audit_requests`` counts an empty session as zeros, and
``assemble_exit_facts`` turns those unobserved zeros into ``None`` (above).
``paper_to_account_paths`` is the observed account-path count. ``twin_collisions`` and
``gap_replay_goldens_green`` cite the existing completed client-ID and recovery evidence;
missing evidence stays UNKNOWN. Readiness is not an exit requirement.

This module reads no clock, does no I/O and unlocks nothing: its facts are DATA for the phase
acceptance record, not a permission.
"""

import re
from collections.abc import Iterable
from dataclasses import dataclass
from enum import StrEnum
from typing import Final

from trader_domain.fill_calibration import CalibrationLabel
from trader_domain.phase13_exit import MAX_COUNT, Phase13ExitFacts
from trader_domain.venue_write_binding import WriteOperation, WriteRow

MAX_PATH_LENGTH: Final = 512
"""The longest path a spy record may carry; longer is refused, never cut."""

_GET: Final = "GET"
_METHOD: Final = re.compile(r"[A-Z]{1,16}")
_SEGMENTS: Final = r"(?:/[A-Za-z0-9._~-]+)+"
_REQUEST_PATH: Final = re.compile(_SEGMENTS + r"/?|/")
_ROW_PATH: Final = re.compile(_SEGMENTS)
_PARENT_STEP: Final = ".."
_CURRENT_STEP: Final = "."
_SEPARATOR: Final = "/"
_KEY_SEPARATOR: Final = "."
_SOAK: Final = "paper_soak_days"
_CREATING_OPERATIONS: Final = frozenset({WriteOperation.ORDER_NEW, WriteOperation.ALGO_NEW})


class RequestOrigin(StrEnum):
    """The part of the BT22 session a recorded request came from."""

    PAPER = "PAPER"
    SHADOW = "SHADOW"
    CALIBRATION = "CALIBRATION"


_ORIGINS: Final = tuple(RequestOrigin)


def _method(value: object) -> None:
    if type(value) is not str or _METHOD.fullmatch(value) is None:
        raise ValueError("method must be an exact upper case token of 1 to 16 letters A-Z")


def _path_ok(value: str, grammar: re.Pattern[str]) -> bool:
    return (
        len(value) <= MAX_PATH_LENGTH
        and grammar.fullmatch(value) is not None
        and _PARENT_STEP not in value
        and _CURRENT_STEP not in value.split(_SEPARATOR)
    )


def _request_path(value: object) -> None:
    if type(value) is not str or not _path_ok(value, _REQUEST_PATH):
        raise ValueError(
            f"path must start with /, hold only unreserved characters, no . or .. step and at "
            f"most {MAX_PATH_LENGTH} characters"
        )


@dataclass(frozen=True, slots=True)
class SpyRequest:
    """One request the transport spy recorded: its origin, exact method token and path."""

    origin: RequestOrigin
    method: str
    path: str
    policy_allowed: bool | None = None
    """The recorded original policy verdict, not an inferred endpoint classification."""

    def __post_init__(self) -> None:
        if type(self.origin) is not RequestOrigin:
            raise ValueError("origin must be a RequestOrigin")
        _method(self.method)
        _request_path(self.path)
        if self.policy_allowed is not None and type(self.policy_allowed) is not bool:
            raise ValueError("policy_allowed must be a bool or None")


_COUNT_FIELDS: Final = ("requests", "non_get", "order_creating")


def _count(value: object, name: str) -> None:
    if type(value) is not int or not 0 <= value <= MAX_COUNT:
        raise ValueError(f"{name} must be an int from 0 to {MAX_COUNT}")


@dataclass(frozen=True, slots=True)
class OriginCounts:
    """Recorded per-origin requests, writes, order creation and original policy denials.

    A missing policy observation stays None; a denial stays measured even beside
    unknown decisions. Zero requires complete operation coverage or the legacy nonempty
    request-only observation, and no unknown policy decision.
    """

    origin: RequestOrigin
    requests: int
    non_get: int
    order_creating: int
    non_allowlisted: int | None = None

    def __post_init__(self) -> None:
        if type(self.origin) is not RequestOrigin:
            raise ValueError("origin must be a RequestOrigin")
        for name in _COUNT_FIELDS:
            _count(getattr(self, name), name)
        if not self.order_creating <= self.non_get <= self.requests:
            raise ValueError("counts must keep order_creating <= non_get <= requests")
        if self.non_allowlisted is not None:
            _count(self.non_allowlisted, "non_allowlisted")
            if self.non_allowlisted > self.requests:
                raise ValueError("non_allowlisted must not exceed requests")


@dataclass(frozen=True, slots=True)
class OriginCoverage:
    """Observed operation lifecycle DATA, independent of whether HTTP was needed.

    The runtime source counts actual executions and settled owned cleanup. This DATA grants no
    phase, mode or financial authority. No operation, pending/failed work or lost recording
    cannot attest zero violations.
    """

    origin: RequestOrigin
    completed_operations: int
    pending_operations: int
    failed_operations: int
    trace_complete: bool

    def __post_init__(self) -> None:
        for name in ("completed_operations", "pending_operations", "failed_operations"):
            _count(getattr(self, name), name)
        if type(self.trace_complete) is not bool:
            raise ValueError("trace_complete must be a bool")


def _origin_observed(
    origin: RequestOrigin, requests: int, coverage: tuple[OriginCoverage, ...] | None
) -> bool:
    if coverage is None:
        return requests > 0  # Preserve the original request-only API.
    selected = tuple(row for row in coverage if row.origin == origin)
    return sum(row.completed_operations for row in selected) > 0 and all(
        row.pending_operations == 0 and row.failed_operations == 0 and row.trace_complete
        for row in selected
    )


@dataclass(frozen=True, slots=True)
class RequestAudit:
    """The per-origin counts of one session: every origin once, in ``RequestOrigin`` order."""

    counts: tuple[OriginCounts, ...]
    coverage: tuple[OriginCoverage, ...] | None = None

    def __post_init__(self) -> None:
        if type(self.counts) is not tuple or any(
            type(counts) is not OriginCounts for counts in self.counts
        ):
            raise ValueError("counts must be a tuple of OriginCounts")
        if tuple(counts.origin for counts in self.counts) != _ORIGINS:
            raise ValueError("an audit holds every origin once, in order")

    def for_origin(self, origin: RequestOrigin) -> OriginCounts:
        """The counts of ``origin``."""
        if type(origin) is not RequestOrigin:
            raise TypeError("origin must be a RequestOrigin")
        return self.counts[_ORIGINS.index(origin)]

    def observed(self, origin: RequestOrigin) -> bool:
        return _origin_observed(origin, self.for_origin(origin).requests, self.coverage)


def _creating_bases(write_rows: Iterable[WriteRow]) -> frozenset[str]:
    rows = tuple(write_rows)
    if not rows:
        raise ValueError("write_rows is empty: which request creates an order cannot be judged")
    for row in rows:
        if type(row) is not WriteRow or type(row.operation) is not WriteOperation:
            raise TypeError("write_rows must hold WriteRow records with a WriteOperation")
        if type(row.path) is not str or not _path_ok(row.path, _ROW_PATH):
            raise ValueError("a write row path must be /segment repeated, without a trailing /")
    bases = frozenset(row.path.lower() for row in rows if row.operation in _CREATING_OPERATIONS)
    if not bases:
        raise ValueError("write_rows creates no order: which request does cannot be judged")
    return bases


def _is_non_get(method: str) -> bool:
    return method != _GET


def _creating(request: SpyRequest, bases: frozenset[str]) -> bool:
    if not _is_non_get(request.method):
        return False
    path = request.path.lower()
    return any(path == base or path.startswith(base + _SEPARATOR) for base in bases)


def _policy_denials(
    requests: int, denied: int, unknown: int, *, observed: bool | None = None
) -> int | None:
    # A real denial cannot be undone by an unknown request or an unobserved origin.
    if denied > 0:
        return denied
    covered = requests > 0 if observed is None else observed
    return 0 if covered and unknown == 0 else None


def audit_requests(
    requests: Iterable[SpyRequest],
    write_rows: Iterable[WriteRow],
    *,
    coverage: Iterable[OriginCoverage] | None = None,
) -> RequestAudit:
    """Count the recorded requests per origin; the result does not depend on any order.

    A request is non-GET when its method is not exactly ``GET``; it is order-creating when it is
    non-GET and its path equals, or lies under, the path of an order-creating ``WriteRow``.
    Original per-request policy decisions are counted independently: observed False stays a
    denial, all observed True decisions permit zero, and any missing decision leaves that
    origin unknown unless a denial was actually observed. No endpoint policy is recreated here.

    Raises:
        TypeError: an element is not a ``SpyRequest``, or a row is not a ``WriteRow``.
        ValueError: ``write_rows`` is empty or creates no order (nothing to judge against), a row
            path is malformed, or a recorded request fails its own validation.
    """
    bases = _creating_bases(write_rows)
    captured_coverage = None if coverage is None else tuple(coverage)
    totals = dict.fromkeys(_ORIGINS, 0)
    non_get = dict.fromkeys(_ORIGINS, 0)
    creating = dict.fromkeys(_ORIGINS, 0)
    denied = dict.fromkeys(_ORIGINS, 0)
    unknown_policy = dict.fromkeys(_ORIGINS, 0)
    for request in requests:
        if type(request) is not SpyRequest:
            raise TypeError("requests must hold SpyRequest records")
        totals[request.origin] += 1
        if request.policy_allowed is False:
            denied[request.origin] += 1
        elif request.policy_allowed is None:
            unknown_policy[request.origin] += 1
        if _is_non_get(request.method):
            non_get[request.origin] += 1
        if _creating(request, bases):
            creating[request.origin] += 1
    return RequestAudit(
        counts=tuple(
            OriginCounts(
                origin=origin,
                requests=totals[origin],
                non_get=non_get[origin],
                order_creating=creating[origin],
                non_allowlisted=_policy_denials(
                    totals[origin],
                    denied[origin],
                    unknown_policy[origin],
                    observed=_origin_observed(origin, totals[origin], captured_coverage),
                ),
            )
            for origin in _ORIGINS
        ),
        coverage=captured_coverage,
    )


def label_census(labels: Iterable[CalibrationLabel | None]) -> tuple[int, int]:
    """``(total, unlabelled)`` over the paper rows' calibration labels.

    ``None`` is a row without a label. Every ``CalibrationLabel``, UNCALIBRATED included, is a
    label: a v1 row keeps UNCALIBRATED until BT19 (plan BT18) and is labelled.

    Raises:
        TypeError: an element is neither a ``CalibrationLabel`` nor ``None``.
    """
    total = 0
    unlabelled = 0
    for label in labels:
        if label is None:
            unlabelled += 1
        elif type(label) is not CalibrationLabel:
            raise TypeError("labels must hold CalibrationLabel or None")
        total += 1
    return total, unlabelled


def void_soak_absent(setting_keys: Iterable[str]) -> bool:
    """Whether the registered settings omit the removed ``paper_soak_days`` gate.

    Dotted spellings and a phase-exit namespace name the same removed gate. Unrelated setting
    names are not forbidden merely because they contain the word ``soak``.

    Raises:
        TypeError: ``setting_keys`` is a single string, or an element is not a non-empty string.
        ValueError: ``setting_keys`` is empty (an empty scan is no evidence of absence).
    """
    if isinstance(setting_keys, str):
        raise TypeError("setting_keys must be a collection of keys, not one string")
    seen = 0
    absent = True
    for key in setting_keys:
        if type(key) is not str or not key:
            raise TypeError("setting_keys must hold non-empty strings")
        seen += 1
        normalised = key.casefold().replace(_KEY_SEPARATOR, "_")
        if normalised == _SOAK or normalised.endswith(f"_{_SOAK}"):
            absent = False
    if seen == 0:
        raise ValueError("setting_keys is empty: the absence of the soak cannot be judged")
    return absent


def _checked(audit: RequestAudit) -> RequestAudit:
    if type(audit) is not RequestAudit:
        raise TypeError("audit must be a RequestAudit")
    return audit


def _non_get_total(audit: RequestAudit) -> int:
    return sum(counts.non_get for counts in audit.counts)


def _non_get_fact(audit: RequestAudit) -> int | None:
    total = _non_get_total(audit)
    if total > 0:
        # Observed writes are a measured count: an unobserved origin cannot remove them.
        return total
    if all(audit.observed(counts.origin) for counts in audit.counts):
        return 0
    # At least one origin has no complete observation of its possible egress.
    return None


def _shadow_creating_fact(audit: RequestAudit) -> int | None:
    shadow = audit.for_origin(RequestOrigin.SHADOW)
    if shadow.order_creating > 0:
        return shadow.order_creating
    if not audit.observed(RequestOrigin.SHADOW):
        return None
    return shadow.order_creating


def _shadow_non_allowlisted_fact(audit: RequestAudit) -> int | None:
    shadow = audit.for_origin(RequestOrigin.SHADOW)
    if shadow.non_allowlisted is not None and shadow.non_allowlisted > 0:
        return shadow.non_allowlisted
    if not audit.observed(RequestOrigin.SHADOW):
        return None
    return shadow.non_allowlisted


def _request_facts(audit: RequestAudit | None) -> tuple[int | None, int | None, int | None]:
    if audit is None:
        return None, None, None
    checked = _checked(audit)
    return (
        _non_get_fact(checked),
        _shadow_creating_fact(checked),
        _shadow_non_allowlisted_fact(checked),
    )


def assemble_exit_facts(
    *,
    audit: RequestAudit | None,
    twin_collisions: int | None,
    labels: Iterable[CalibrationLabel | None] | None,
    setting_keys: Iterable[str] | None,
    paper_to_account_paths: int | None,
    gap_replay_goldens_green: bool | None,
) -> Phase13ExitFacts:
    """The Phase 13 exit facts from their sources; a source given as ``None`` gives ``None``.

    * ``paper_non_get_requests``: the non-GET requests of every origin (PAPER, SHADOW and
      CALIBRATION) of ``audit``; ``None`` when that total is 0 and an origin is unobserved;
    * ``shadow_order_creating_requests``: the order-creating requests of SHADOW, as complete as
      the rows ``audit`` was judged against; ``None`` when SHADOW is unobserved;
    * ``shadow_non_allowlisted_requests``: original SHADOW policy denials; unknown unless
      SHADOW was observed and every verdict was known, except that observed denials stay FAIL;
    * ``twin_collisions``: the existing client-ID evidence fact, not a new collision campaign;
    * ``paper_rows_total`` and ``paper_rows_unlabelled``: ``label_census`` over ``labels``;
    * ``void_soak_absent``: ``void_soak_absent`` over ``setting_keys``;
    * ``paper_to_account_paths`` and ``gap_replay_goldens_green``: the observed account-path
      count and existing recovery evidence fact; ``Phase13ExitFacts`` validates them and the
      twin-collision count once.

    Raises:
        TypeError: a source holds a foreign type.
        ValueError: a source or a pass-through fact fails its validation.
    """
    non_get, shadow_creating, shadow_non_allowlisted = _request_facts(audit)
    rows: tuple[int | None, int | None] = (None, None) if labels is None else label_census(labels)
    soak_absent = None if setting_keys is None else void_soak_absent(setting_keys)
    return Phase13ExitFacts(
        paper_non_get_requests=non_get,
        shadow_order_creating_requests=shadow_creating,
        shadow_non_allowlisted_requests=shadow_non_allowlisted,
        paper_to_account_paths=paper_to_account_paths,
        twin_collisions=twin_collisions,
        gap_replay_goldens_green=gap_replay_goldens_green,
        void_soak_absent=soak_absent,
        paper_rows_total=rows[0],
        paper_rows_unlabelled=rows[1],
    )
