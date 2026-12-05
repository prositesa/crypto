"""Phase gate: the exit checks a phase must pass and the software live lock.

Owner document: ARCHITECTURE.md AR-P-00 (exit names ``phase.<nn>.exit.<name>``, results go to
    ``phase_gate``), AR-P-01 (the Phase 1 exit names), AR-D-04 (GO LIVE and live writes refused
    until ``phase_gate`` holds passed rows for phases 1 to ``phase.live_requires``), RD-Q-03.
Filled in: Phase 1 (AR-P-01, Step 1b) for the two pure checks below. Writing ``phase_gate`` rows is
    the ``Store``'s job; refusing GO LIVE is ``Sys``'s (Phase 5).

Gate RESULTS are not configuration. Configuration cannot represent "not passed": a config key that
defaulted to true would read as a passed gate in ``Settings`` on a fresh start. The exit names and
the value each must record live in code (``keys.PHASE_EXIT_NAMES``, ``keys.REQUIRED_EXIT_RESULT``);
the recorded outcomes arrive from outside (``phase_gate`` rows) as the ``results`` argument.

Both checks fail closed: a missing result, a non-boolean result and an unknown result name all
count against the gate, and a phase with no registered exit names cannot be evaluated at all.

Formal exit of phases 6-20 waits only on ``PHASE_EXIT_DEPENDENCIES``
(PHASE-EXIT-DEPENDENCY-ONLY-20261202). A lower phase number is not a predecessor. ``live_lock_open``
is a separate check and still requires every phase from 1 through ``phase.live_requires``.
"""

from collections.abc import Collection, Mapping
from dataclasses import dataclass
from types import MappingProxyType
from typing import Final

from trader.config import keys
from trader.config.errors import IssueKind, single_issue


@dataclass(frozen=True, slots=True)
class PhaseExitVerdict:
    """Outcome of comparing recorded results with the required result of each exit check."""

    phase: int
    passed: bool
    missing: tuple[str, ...]
    failed: tuple[str, ...]
    unexpected: tuple[str, ...]


def exit_names(phase: int) -> tuple[str, ...]:
    """The exit names registered for ``phase``.

    Raises:
        ConfigError: no exit name of that phase is registered yet (its phase adds them).
    """
    names = keys.PHASE_EXIT_NAMES.get(phase)
    if names is None:
        raise single_issue(
            IssueKind.UNKNOWN_KEY,
            keys.phase_exit_key_name(phase, "<name>"),
            "no exit checks are registered for this phase; the phase that owns it adds them",
        )
    return names


def evaluate_phase_exit(phase: int, results: Mapping[str, object]) -> PhaseExitVerdict:
    """Compare ``results`` (exit name to recorded outcome) with the required result.

    A result passes only if it is exactly the boolean ``keys.REQUIRED_EXIT_RESULT``. Extra names do
    not pass anything and make the verdict fail: an unknown result must be explained, not ignored.
    """
    names = exit_names(phase)
    missing: list[str] = []
    failed: list[str] = []
    for name in names:
        if name not in results:
            missing.append(name)
            continue
        actual = results[name]
        if not isinstance(actual, bool) or actual is not keys.REQUIRED_EXIT_RESULT:
            failed.append(name)
    unexpected = tuple(sorted(set(results) - set(names)))
    passed = not missing and not failed and not unexpected
    return PhaseExitVerdict(phase, passed, tuple(missing), tuple(failed), unexpected)


# Formal-exit predecessors only (PHASE-EXIT-DEPENDENCY-ONLY-20261202). A phase appears here when
# this phase's acceptance uses that phase's contract. Closed phases 3 and 5 are already satisfied.
# Empty means no phase exit is a predecessor. This map is not the software live lock.
PHASE_EXIT_DEPENDENCIES: Final[Mapping[int, tuple[int, ...]]] = MappingProxyType(
    {
        6: (5,),
        7: (),
        8: (),
        9: (),
        10: (),
        11: (5,),
        12: (3,),
        13: (5,),
        14: (5,),
        15: (12,),
        16: (15,),
        17: (5,),
        18: (),
        19: (5,),
        20: (5,),
    }
)


def formal_exit_dependencies(phase: int) -> tuple[int, ...]:
    """The phases whose contracts ``phase`` must already have closed.

    Raises:
        ConfigError: ``phase`` is outside 6-20. Phases 1-5 keep their own exit records and are
            not re-derived from this map.
    """
    dependencies = PHASE_EXIT_DEPENDENCIES.get(phase)
    if dependencies is None:
        raise single_issue(
            IssueKind.UNKNOWN_KEY,
            keys.phase_exit_key_name(phase, "<dependency>"),
            "formal-exit dependencies are registered for phases 6 to 20 only",
        )
    return dependencies


def unmet_formal_exit_dependencies(phase: int, closed: Collection[int]) -> tuple[int, ...]:
    """Required phases that are absent from ``closed``, in ascending order.

    This does not open or consult the software live lock.
    """
    return tuple(required for required in formal_exit_dependencies(phase) if required not in closed)


def live_lock_open(passed_phases: Collection[int], live_requires: int) -> bool:
    """True when every phase from 1 to ``live_requires`` has a passed ``phase_gate`` row (AR-D-04).

    ``live_requires`` below the roadmap decision (19) is refused outright: the lock is not
    weakened by a smaller number, by an empty set, or by a hole in the sequence.
    """
    if live_requires < keys.LIVE_LOCK_PHASE or live_requires > keys.PHASE_COUNT:
        return False
    return all(phase in passed_phases for phase in range(1, live_requires + 1))
