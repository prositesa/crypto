"""B4/B9 candidate gate owner: a finished cycle's journaled POOLs become CANDIDATE or SKIP records.

"Which pooled symbol of this cycle is worth a discussion, and does a replay give the same answer?"
The runtime calls a BULL, BEAR, RISK or FINAL brain only on exactly one durable CANDIDATE of the
episode (``runtime.CoreInvocationProducer._scope``, DURABLE_CANDIDATE_REQUIRED); this module is
the producer of that record, between ``pool.ForecastPool`` and the discussion (``debate``).

THE KERNEL (``candidate_plan``), over the journal's entries for one finished v2 cycle; pure apart
from the injected pack loader:

* the cycle and its pools are recomputed by ``pool.py``'s own ``_cycle`` and ``_results``
  (read-only reuse, never a copy), and each result is bound to its journaled POOL by
  ``pool._matches`` (one per subject, after the cycle's finish, the same ``pool_sha256``): a
  missing pool is CANDIDATE_POOL_REQUIRED, a foreign one CANDIDATE_POOL_BINDING_REFUSED;
* the data-quality verdict and the session of each symbol come from the cycle's original pack
  (``SymbolFacts.quality.verdict`` and ``SymbolFacts.session``);
* LATE GATING: a cycle with no CANDIDATE/SKIP record of its own is refused
  (CANDIDATE_LATE_GATING_REFUSED, nothing appended) when a cycle with a later boundary (the one
  of its START) already has one. Gated after it, the earlier cycle would be counted by neither:
  the later cycle's counters end at its own first record, and the earlier one leaves out every
  later boundary, so together they could pass ``debate.max_per_day`` or ``debate.dedupe_s`` (the
  plan's C8 discussion quota). A cycle that already has a record of its own is never refused by
  this guard: its replay reads the journal only up to that record (the HISTORY CUT below);
* the debate counters (``DebateCounters``) are derived from the journal at the cycle's exchange
  time, ``boundary_exch_ms``, over the CANDIDATE verdicts of the cycles whose boundary is
  earlier: ``started_today`` counts those of the same UTC day; ``last_side`` and
  ``last_start_ms`` are those of the symbol's latest CANDIDATE by exchange time (never by
  journal position), whatever its day. They are read from the journal up to the cycle's first
  own CANDIDATE/SKIP record, or from the whole journal while it has none (the HISTORY CUT). The
  first gating reads the whole journal and appends after it without an await, and the journal
  is append-only, so the first gating and every replay, a partial publish included, read the
  same CANDIDATE records (the journal itself may insert its CHECKPOINT and DAY_ANCHOR before the
  first record at a UTC day change, never a CANDIDATE) and a replay gives the same bytes. The
  CANDIDATEs an earlier cycle journals late (gated by ``recover`` before any later cycle, or the
  rest of a partial publish cut off by a crash) count for every cycle whose first record follows
  them, even one that STARTED before they were journaled, and never move the replay of a cycle
  whose first record precedes them;
* ``brain_ensemble.candidate_gate`` judges each pool with the injected ``EnsemblePolicy``
  (``min_edge``, ``debate_max_per_day``, ``debate_dedupe_s``; nothing is read from a
  configuration) in content order: ``START.symbols`` (sorted), then the horizons ascending.
  After an admitted CANDIDATE the counters move by ``debate.counters_after``.

ONE EPISODE PER (CYCLE, SYMBOL). ``brain_ids.episode_id_of`` has no horizon, so a symbol has at
most one discussion per cycle. A later horizon on the same side is DEDUPED by the gate itself (the
symbol's last start is now). A later horizon the gate would admit (the flipped side, or the same
side when ``debate_dedupe_s`` is 0) is recorded as SKIP ``EPISODE_TAKEN``, a reason appended to
``brain_ensemble.SkipReason`` for this owner: never a second CANDIDATE of the same episode, which
would make the runtime refuse the first one too.

EPISODE_TAKEN WIDENS A DURABLE DOMAIN. It is a new value of the closed ``skip_reason`` of the
durable CANDIDATE/version1 record, with no reader revision: a reader from before it refuses such
a CANDIDATE line as BAD_RECORD (``brain_records.read_entry``), so its ``BrainJournal`` latches
JOURNAL_BROKEN on restore, and ``RECORD_READER_REVISION`` 6 and ``record_capability_sha256`` name
readers by kind/version pairs only. BLOCKING: no release may compose ``CandidateBook`` into a
deployed runtime until a reader-revision bump covering this value lands (the proposed hunk for
``brain_records.py``: docs/evidence/phase-9/candidate-skip-reason-reader-hunk.md).

REPLAY (idempotent). The CANDIDATE records already journaled for the cycle must be exactly the
recomputation (every byte but ``at_utc_ns``), one per pool, after the finish and after their
pool; otherwise CANDIDATE_REPLAY_BINDING_REFUSED and nothing is appended. Only the missing ones
are offered. The gate policy is injected, not journaled: a replay under another policy that
changes a verdict is refused, never rewritten (journaling the gate policy with the cycle is left
to a later slice).

THE OWNER (``CandidateBook``) holds the ``BrainJournal`` (``ForecastPool``'s
pattern): ``persist(cycle_id)`` replays the journal, runs the kernel, validates every new record
BEFORE the first append and appends them at the injected clock's time, never before the cycle's
finish; ``recover()`` does it for every finished cycle in journal order, records a refused one (a
late one included) in ``last_refusal`` and goes on with the next. ``recover`` still walks the
whole history: the composition must bound it to the recent cycles, and the discussion engine
ends an episode past its deadline LATE before any call (``debate.step``, ``discussion.is_late``).
The composition must serialize every ``persist`` and ``recover`` on one journal: a single writer
of CANDIDATE records, never two books or a worker thread interleaved between a replay and its
appends (the HISTORY CUT and the LATE GATING guard hold only then). Refusals are typed codes
(``last_refusal``); there is no timer, no provider call and no trading authority.

Owner document: the brain plan of 2026-10-15, task B4 (``candidate_gate``, DiscussionState
    POOLED -> CANDIDATE), task B9 (on a CANDIDATE: ``debate.max_per_day`` 12 and
    ``debate.dedupe_s`` 3600 s unless the side flips), C6 (a forecaster pool plus a gated
    discussion) and section 5.4 (``ensemble.candidate.min_edge``, ``debate.*``).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Final

from trader.agent.brain.debate import counters_after
from trader.agent.brain.pool import PoolRefusedError, _cycle, _matches, _results
from trader_domain.brain_ensemble import (
    Candidate,
    DebateCounters,
    EnsemblePolicy,
    PoolResult,
    Skip,
    SkipReason,
    candidate_gate,
)
from trader_domain.brain_ids import MAX_INT64, cycle_id_of, episode_id_of
from trader_domain.brain_outputs import PlanSide
from trader_domain.brain_pack import PackSession
from trader_domain.brain_records import (
    CandidateRecord,
    CycleFinishedRecord,
    CycleStartedRecord,
    CycleStartedRecordV2,
    CycleStartedRecordV3,
    GateVerdict,
    JournalEntry,
)
from trader_domain.brain_targets import DAY_MS
from trader_domain.canonical_json import canonical_bytes
from trader_domain.market_quality import VerdictStatus

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping, Sequence

    from trader.agent.brain.journal import BrainJournal
    from trader.agent.brain.pool import _Cycle
    from trader_domain.brain_pack import EvidencePack
    from trader_domain.clock import Clock

type _Subject = tuple[str, int]
type _Last = tuple[PlanSide | None, int | None]

_DIRECTIONAL: Final = frozenset({PlanSide.LONG, PlanSide.SHORT})


class CandidateRefusedError(RuntimeError):
    """The candidate records are refused; ``code`` names the reason."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


@dataclass(frozen=True, slots=True)
class GateFacts:
    """What the gate reads of one symbol in the cycle's pack: its data-quality verdict and its
    trading session.

    Raises:
        TypeError: a field is not a member of its enumeration.
    """

    dq: VerdictStatus
    session: PackSession

    def __post_init__(self) -> None:
        given: tuple[object, object] = (self.dq, self.session)
        if not isinstance(given[0], VerdictStatus) or not isinstance(given[1], PackSession):
            raise TypeError("dq is a VerdictStatus and session a PackSession")


@dataclass(frozen=True, slots=True)
class DebateStart:
    """One discussion already started: its symbol, its side and its start in exchange time (the
    boundary of its cycle, so its episode is ``episode_id_of(cycle_id_of(start_ms), symbol)``).

    Raises:
        ValueError: the side is not LONG or SHORT, the start is not exchange milliseconds or the
            symbol is malformed.
    """

    symbol: str
    side: PlanSide
    start_ms: int

    def __post_init__(self) -> None:
        side: object = self.side
        if not isinstance(side, PlanSide) or side not in _DIRECTIONAL:
            raise ValueError("a discussion starts on the side LONG or SHORT")
        start: object = self.start_ms
        if type(start) is not int or not 0 <= start <= MAX_INT64:
            raise ValueError("start_ms is exchange milliseconds")
        episode_id_of(cycle_id_of(self.start_ms), self.symbol)

    @property
    def episode_id(self) -> str:
        """The discussion's id (``brain_ids.episode_id_of`` of its cycle and symbol)."""
        return episode_id_of(cycle_id_of(self.start_ms), self.symbol)


@dataclass(frozen=True, slots=True)
class Gated:
    """One pool and the gate's verdict on it."""

    result: PoolResult
    verdict: Candidate | Skip


@dataclass(frozen=True, slots=True)
class GatePlan:
    """The gate's verdicts on one cycle's pools in content order, and the CANDIDATE record
    already journaled for each of them (None where it is missing).

    Not ``discussion.CandidatePlan``, the forecasters' median plan an ``Episode`` carries.
    """

    cycle_id: str
    finish_utc_ns: int
    gated: tuple[Gated, ...]
    journaled: tuple[JournalEntry | None, ...]

    @property
    def complete(self) -> bool:
        """True when every verdict is already journaled."""
        return all(entry is not None for entry in self.journaled)

    def pending(self, *, at_utc_ns: int) -> tuple[CandidateRecord, ...]:
        """The records still missing from the journal, in content order, written at
        ``at_utc_ns``.

        Raises:
            pydantic.ValidationError: a record breaks a rule.
        """
        return tuple(
            CandidateRecord.of(
                item.result, item.verdict, cycle_id=self.cycle_id, at_utc_ns=at_utc_ns
            )
            for item, entry in zip(self.gated, self.journaled, strict=True)
            if entry is None
        )


@dataclass(frozen=True, slots=True)
class CandidateRun:
    """What ``CandidateBook.persist`` did: the record hash of each pool's verdict in content
    order, or the reason of a refusal (and no hash)."""

    cycle_id: str
    record_hashes: tuple[str, ...]
    reason: str | None


# --- the gate over one cycle's pools --------------------------------------------------------------


def _subject(result: PoolResult) -> _Subject:
    return result.subject.symbol, result.subject.horizon_s


def _started_at(start: DebateStart) -> tuple[int, str]:
    return start.start_ms, start.symbol


def _counted(history: Sequence[DebateStart], now_ms: int) -> tuple[int, dict[str, _Last]]:
    """``started_today`` at ``now_ms`` and each symbol's latest discussion (exchange time).

    Raises:
        TypeError: an item is not a ``DebateStart``.
        CandidateRefusedError: a discussion repeats or does not start before ``now_ms``.
    """
    if not all(isinstance(start, DebateStart) for start in history):
        raise TypeError("history must be DebateStart values")
    keys = {(start.symbol, start.start_ms) for start in history}
    if len(keys) != len(history) or any(start.start_ms >= now_ms for start in history):
        raise CandidateRefusedError("CANDIDATE_HISTORY_REFUSED")
    today = now_ms // DAY_MS
    started = sum(1 for start in history if start.start_ms // DAY_MS == today)
    last: dict[str, _Last] = {}
    for start in sorted(history, key=_started_at):
        last[start.symbol] = (start.side, start.start_ms)
    return started, last


def gate_pools(
    results: Sequence[PoolResult],
    facts: Mapping[str, GateFacts],
    history: Sequence[DebateStart],
    *,
    cycle_id: str,
    boundary_exch_ms: int,
    policy: EnsemblePolicy,
) -> tuple[Gated, ...]:
    """The gate's verdict on each pool of cycle ``cycle_id``, in content order.

    ``facts`` holds each symbol's market facts, ``history`` the discussions started before the
    cycle. Any order of ``results`` and ``history`` gives the same verdicts.

    Raises:
        TypeError: a result is not a ``PoolResult`` or a history item not a ``DebateStart``.
        CandidateRefusedError: the policy is not an ``EnsemblePolicy``
            (CANDIDATE_POLICY_REQUIRED), the cycle is not the boundary's
            (CANDIDATE_CYCLE_REFUSED), two pools share a subject or their packs differ
            (CANDIDATE_POOL_BINDING_REFUSED), a symbol has no market facts
            (CANDIDATE_MARKET_UNAVAILABLE), or the history is not earlier and unique
            (CANDIDATE_HISTORY_REFUSED).
    """
    if type(policy) is not EnsemblePolicy:
        raise CandidateRefusedError("CANDIDATE_POLICY_REQUIRED")
    if cycle_id != cycle_id_of(boundary_exch_ms):
        raise CandidateRefusedError("CANDIDATE_CYCLE_REFUSED")
    if not all(isinstance(result, PoolResult) for result in results):
        raise TypeError("results must be PoolResult values")
    ordered = sorted(results, key=_subject)
    subjects = {_subject(result) for result in ordered}
    if len(subjects) != len(ordered) or len({item.subject.pack_ref for item in ordered}) > 1:
        raise CandidateRefusedError("CANDIDATE_POOL_BINDING_REFUSED")
    started, last = _counted(history, boundary_exch_ms)
    taken: set[str] = set()
    gated: list[Gated] = []
    for result in ordered:
        symbol = result.subject.symbol
        market = facts.get(symbol)
        if type(market) is not GateFacts:
            raise CandidateRefusedError("CANDIDATE_MARKET_UNAVAILABLE")
        side, start_ms = last.get(symbol, (None, None))
        counters = DebateCounters(boundary_exch_ms, started, side, start_ms)
        verdict = candidate_gate(result, market.dq, market.session, counters, policy=policy)
        if isinstance(verdict, Candidate) and symbol in taken:
            verdict = Skip(SkipReason.EPISODE_TAKEN)
        elif isinstance(verdict, Candidate):
            after = counters_after(counters, verdict)
            started = after.started_today
            last[symbol] = (after.last_side, after.last_start_ms)
            taken.add(symbol)
        gated.append(Gated(result, verdict))
    return tuple(gated)


# --- the journal ----------------------------------------------------------------------------------


def debate_history(entries: Sequence[JournalEntry], *, before_ms: int) -> tuple[DebateStart, ...]:
    """Every discussion journaled in ``entries`` that started before ``before_ms``: each
    CANDIDATE verdict of a cycle whose boundary is earlier, started at that boundary. A SKIP
    started nothing; a CANDIDATE of a cycle at or after ``before_ms`` is bound like every other
    one, then left out (in ``candidate_plan`` the HISTORY CUT and the LATE GATING guard already
    keep it out of a journal this owner wrote; one written without them may hold it). In journal
    order.

    Raises:
        CandidateRefusedError: a CANDIDATE has not exactly one START of its cycle, journaled
            before it with the same pack (CANDIDATE_HISTORY_REFUSED).
    """
    starts: dict[
        str, list[tuple[int, CycleStartedRecord | CycleStartedRecordV2 | CycleStartedRecordV3]]
    ] = {}
    for index, entry in enumerate(entries):
        record = entry.record
        if isinstance(record, (CycleStartedRecord, CycleStartedRecordV2, CycleStartedRecordV3)):
            starts.setdefault(record.cycle_id, []).append((index, record))
    found: list[DebateStart] = []
    for index, entry in enumerate(entries):
        record = entry.record
        if not isinstance(record, CandidateRecord) or record.verdict is not GateVerdict.CANDIDATE:
            continue
        cycle = starts.get(record.cycle_id, [])
        side = record.side
        if (
            len(cycle) != 1
            or cycle[0][0] >= index
            or cycle[0][1].pack_ref != record.pack_ref
            or side is None
        ):
            raise CandidateRefusedError("CANDIDATE_HISTORY_REFUSED")
        boundary = cycle[0][1].boundary_exch_ms
        if boundary < before_ms:
            found.append(DebateStart(record.symbol, side, boundary))
    return tuple(found)


def _history_cut(entries: tuple[JournalEntry, ...], cycle_id: str) -> tuple[JournalEntry, ...]:
    """The entries the cycle's debate counters are read from (the module docstring's HISTORY
    CUT): those before its first own CANDIDATE/SKIP record, or all of them while it has none."""
    for index, entry in enumerate(entries):
        record = entry.record
        if isinstance(record, CandidateRecord) and record.cycle_id == cycle_id:
            return entries[:index]
    return entries


def _late_gating(entries: tuple[JournalEntry, ...], cycle: _Cycle) -> bool:
    """True when the cycle has no CANDIDATE/SKIP record of its own while a cycle with a later
    boundary already has one (the module docstring's LATE GATING).

    A gated cycle's boundary is the one of its START. A record whose cycle has no START in
    ``entries`` is not later: as a CANDIDATE it fails ``debate_history``'s binding, and a SKIP
    started nothing.
    """
    gated: set[str] = set()
    boundaries: dict[str, int] = {}
    for entry in entries:
        record = entry.record
        if isinstance(record, CandidateRecord):
            gated.add(record.cycle_id)
        elif isinstance(record, (CycleStartedRecord, CycleStartedRecordV2, CycleStartedRecordV3)):
            boundaries[record.cycle_id] = record.boundary_exch_ms
    if cycle.start.cycle_id in gated:
        return False
    boundary = cycle.start.boundary_exch_ms
    return any(boundaries.get(other, boundary) > boundary for other in gated)


def _gate_facts(cycle: _Cycle) -> dict[str, GateFacts]:
    """Each symbol's data-quality verdict and session in the cycle's original pack."""
    facts: dict[str, GateFacts] = {}
    for symbol in cycle.start.symbols:
        row = cycle.pack.facts_of(symbol)
        if row is None:
            raise CandidateRefusedError("CANDIDATE_MARKET_UNAVAILABLE")
        facts[symbol] = GateFacts(row.quality.verdict, row.session)
    return facts


def _bound_pools(
    entries: tuple[JournalEntry, ...], cycle: _Cycle, results: tuple[PoolResult, ...]
) -> dict[_Subject, int]:
    """The journal position of each result's POOL record (``pool._matches``)."""
    try:
        matches = _matches(entries, cycle, results)
    except PoolRefusedError:
        raise CandidateRefusedError("CANDIDATE_POOL_BINDING_REFUSED") from None
    if any(match is None for match in matches):
        raise CandidateRefusedError("CANDIDATE_POOL_REQUIRED")
    where = {entry.record_hash: index for index, entry in enumerate(entries)}
    return {
        _subject(result): where[match.record_hash]
        for result, match in zip(results, matches, strict=True)
        if match is not None
    }


def _journaled(
    entries: tuple[JournalEntry, ...],
    cycle: _Cycle,
    gated: tuple[Gated, ...],
    pools: Mapping[_Subject, int],
) -> tuple[JournalEntry | None, ...]:
    """The CANDIDATE record already journaled for each verdict, or None (module docstring)."""
    cycle_id = cycle.start.cycle_id
    found: dict[_Subject, list[tuple[int, CandidateRecord, JournalEntry]]] = {}
    for index, entry in enumerate(entries):
        record = entry.record
        if isinstance(record, CandidateRecord) and record.cycle_id == cycle_id:
            found.setdefault((record.symbol, record.horizon_s), []).append((index, record, entry))
    subjects = {_subject(item.result) for item in gated}
    if any(key not in subjects or len(rows) != 1 for key, rows in found.items()):
        raise CandidateRefusedError("CANDIDATE_REPLAY_BINDING_REFUSED")
    journaled: list[JournalEntry | None] = []
    for item in gated:
        key = _subject(item.result)
        if key not in found:
            journaled.append(None)
            continue
        index, record, entry = found[key][0]
        expected = CandidateRecord.of(
            item.result, item.verdict, cycle_id=cycle_id, at_utc_ns=record.at_utc_ns
        )
        if (
            index <= pools[key]
            or record.at_utc_ns < cycle.finish.at_utc_ns
            or canonical_bytes(record.body()) != canonical_bytes(expected.body())
        ):
            raise CandidateRefusedError("CANDIDATE_REPLAY_BINDING_REFUSED")
        journaled.append(entry)
    return tuple(journaled)


def candidate_plan(
    entries: Sequence[JournalEntry],
    cycle_id: str,
    *,
    load_pack: Callable[[str], EvidencePack | None],
    policy: EnsemblePolicy,
) -> GatePlan:
    """The gate's verdicts on the pools of the finished cycle ``cycle_id`` and the CANDIDATE
    records already journaled for them (the module docstring).

    Raises:
        PoolRefusedError: ``pool.py`` refuses the cycle or its pools (its own codes).
        CandidateRefusedError: the policy is not an ``EnsemblePolicy``, the cycle is gated late
            (CANDIDATE_LATE_GATING_REFUSED), a pool is missing or foreign, or the history or a
            journaled CANDIDATE record does not bind.
    """
    if type(policy) is not EnsemblePolicy:
        raise CandidateRefusedError("CANDIDATE_POLICY_REQUIRED")
    journal = tuple(entries)
    cycle = _cycle(journal, cycle_id, load_pack)
    if _late_gating(journal, cycle):
        raise CandidateRefusedError("CANDIDATE_LATE_GATING_REFUSED")
    results = _results(cycle)
    pools = _bound_pools(journal, cycle, results)
    history = debate_history(
        _history_cut(journal, cycle.start.cycle_id), before_ms=cycle.start.boundary_exch_ms
    )
    gated = gate_pools(
        results,
        _gate_facts(cycle),
        history,
        cycle_id=cycle.start.cycle_id,
        boundary_exch_ms=cycle.start.boundary_exch_ms,
        policy=policy,
    )
    return GatePlan(
        cycle_id=cycle.start.cycle_id,
        finish_utc_ns=cycle.finish.at_utc_ns,
        gated=gated,
        journaled=_journaled(journal, cycle, gated, pools),
    )


# --- the owner ------------------------------------------------------------------------------------


class CandidateBook:
    """The journal owner of the CANDIDATE records (``ForecastPool``'s custody pattern).

    The composition serializes every ``persist`` and ``recover`` on one journal: one writer of
    CANDIDATE records, never two books or a worker thread interleaved (the module docstring's
    THE OWNER).
    """

    def __init__(
        self,
        journal: BrainJournal,
        clock: Clock,
        *,
        load_pack: Callable[[str], EvidencePack | None],
        policy: EnsemblePolicy,
    ) -> None:
        ports: tuple[object, object] = (load_pack, policy)
        if not callable(ports[0]) or type(ports[1]) is not EnsemblePolicy:
            raise CandidateRefusedError("CANDIDATE_OWNER_REQUIRED")
        self.journal, self.clock = journal, clock
        self._load, self._policy = load_pack, policy
        self.last_refusal: str | None = None

    def recover(self) -> tuple[CandidateRun, ...]:
        """``persist`` every finished cycle of the journal, in the journal order of the FINISH
        records: the CANDIDATEs of a cycle gated here count for each later cycle gated after it
        (the module docstring's HISTORY CUT). A refused cycle (a late one included) does not
        stop the walk: ``last_refusal`` is then the walk's last refusal, None when none was
        refused. The walk covers the whole history (the module docstring's THE OWNER)."""
        entries = self.journal.replay()
        ids = tuple(
            entry.record.cycle_id
            for entry in entries
            if isinstance(entry.record, CycleFinishedRecord)
        )
        runs = tuple(self.persist(cycle_id) for cycle_id in ids)
        refused = [run.reason for run in runs if run.reason is not None]
        self.last_refusal = refused[-1] if refused else None
        return runs

    def persist(self, cycle_id: str, *, policy: EnsemblePolicy | None = None) -> CandidateRun:
        """Append the missing CANDIDATE/SKIP records of the finished cycle ``cycle_id``."""
        try:
            entries = self.journal.replay()
            plan = candidate_plan(
                entries, cycle_id, load_pack=self._load, policy=self._policy if policy is None else policy
            )
            pending = () if plan.complete else plan.pending(at_utc_ns=self._now(plan))
            # Every new record is validated BEFORE the first append.
            hashes = self._publish(plan, pending)
        except (ValueError, TypeError, ArithmeticError):
            self.last_refusal = "CANDIDATE_NATIVE_DATA_REFUSED"
        except (PoolRefusedError, CandidateRefusedError) as error:
            self.last_refusal = error.code
        else:
            self.last_refusal = None
            return CandidateRun(cycle_id, hashes, None)
        return CandidateRun(cycle_id, (), self.last_refusal)

    def _now(self, plan: GatePlan) -> int:
        reading: tuple[object] = (self.clock.now_utc_ns(),)
        now = reading[0]
        if type(now) is not int or not plan.finish_utc_ns <= now <= MAX_INT64:
            raise CandidateRefusedError("CANDIDATE_CLOCK_REFUSED")
        return now

    def _publish(self, plan: GatePlan, pending: tuple[CandidateRecord, ...]) -> tuple[str, ...]:
        records = iter(pending)
        hashes: list[str] = []
        for journaled in plan.journaled:
            entry = journaled if journaled is not None else self.journal.append(next(records))
            hashes.append(entry.record_hash)
        return tuple(hashes)
