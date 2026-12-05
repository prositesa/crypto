"""Turns what the hub shows into the facts of the check (pure assembly, no I/O).

"How does the picture of a running hub become ``ConnectionFacts`` and ``ProbeCell``?" The hub's
public ``diagnostics()`` lists its links with LIVE counters (they keep counting while the hub runs),
so a snapshot taken at the start of the observation window has to be a COPY: ``LinkSnapshot``
freezes the counts that the probes need, and the difference to a later snapshot is what arrived in
the window. Everything here is synchronous and reads no clock: the moments are arguments.

Owner document: MARKET_INTELLIGENCE.md section 3 (the route of each stream) and section 11 (MD-01,
    MD-02: the canary of a link, the first frame); the Phase 3 design of 2026-10-10 (plan section
    1.2, decisions D7 and D17, task T15).
Filled in: Phase 3 (AR-P-03), READ SIDE ONLY.

A per-symbol cell (depth or kline of the watch set, bookTicker on dstream) is only expected on a
host that a watched symbol rides. The host of a watched symbol is the host of the link that carries
its local book (``BookHealth.link``): that is how a hub with ``stream.coinm_host`` set to
``fstream`` and a hub with ``dstream`` are both probed correctly without the check knowing the
setting.
"""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from types import MappingProxyType
from typing import Final

from trader.admin.ctl.marketcheck.facts import (
    EXPECTED_CELLS,
    LINK_SEPARATOR,
    CellKind,
    ConnectionFacts,
    ProbeCell,
    link_order_key,
)
from trader.marketdata.ingest import LinkCounters
from trader.marketdata.session import HubDiagnostics
from trader.marketdata.supervisor import LinkStatus
from trader_domain.clock import NS_PER_MS
from trader_domain.market_quality import ConnectionVerdict, InputVerdict


@dataclass(frozen=True, slots=True)
class LinkSnapshot:
    """The counts of one link at one moment, copied (the hub's counters keep moving)."""

    frames: int
    bytes_received: int
    kinds: Mapping[CellKind, int]


NO_SNAPSHOT: Final = LinkSnapshot(frames=0, bytes_received=0, kinds=MappingProxyType({}))
"""What a link that did not exist yet had counted: nothing."""


def kind_counts(counters: LinkCounters) -> dict[CellKind, int]:
    """The frames of each kind of stream that a link has counted."""
    return {
        CellKind.BOOK_TOP: counters.book_tops,
        CellKind.DEPTH: counters.depth_events,
        CellKind.MARK: counters.mark_frames,
        CellKind.KLINE: counters.klines,
        CellKind.SESSION: counters.sessions,
    }


def snapshot_links(diagnostics: HubDiagnostics) -> dict[str, LinkSnapshot]:
    """A copy of the counts of every link now, by link name."""
    return {
        status.connection_id: LinkSnapshot(
            frames=status.frames,
            bytes_received=status.bytes_received,
            kinds=kind_counts(status.counters),
        )
        for status in diagnostics.links
    }


def watched_hosts(diagnostics: HubDiagnostics) -> frozenset[str]:
    """The hosts that carry the per-symbol streams of a watched symbol (from the books' links)."""
    return frozenset(
        book.link.split(LINK_SEPARATOR, 1)[0] for book in diagnostics.books if not book.standby
    )


def probe_cells(
    status: LinkStatus, before: LinkSnapshot, hosts_with_symbols: frozenset[str]
) -> tuple[ProbeCell, ...]:
    """The first-frame probes of one link: a cell for each kind of stream it is expected to carry.

    ``before`` is the snapshot at the start of the window. A per-symbol kind is expected only when
    ``hosts_with_symbols`` names the host of the link.
    """
    host = status.host.value
    route = status.route
    totals = kind_counts(status.counters)
    cells: list[ProbeCell] = []
    for spec in EXPECTED_CELLS:
        if spec.host != host or spec.route != route:
            continue
        if spec.per_symbol and host not in hosts_with_symbols:
            continue
        frames = totals[spec.kind]
        earlier = min(before.kinds.get(spec.kind, 0), frames)
        cells.append(
            ProbeCell(
                host=spec.host,
                route=spec.route,
                kind=spec.kind,
                dense=spec.dense,
                carries_canary=spec.carries_canary,
                frames=frames,
                window_frames=frames - earlier,
            )
        )
    return tuple(cells)


def _age_ms(now_mono_ns: int, stamp_mono_ns: int | None) -> int | None:
    """Milliseconds from a monotonic stamp to ``now`` (never negative), or None without a stamp."""
    if stamp_mono_ns is None:
        return None
    return max(0, now_mono_ns - stamp_mono_ns) // NS_PER_MS


def connection_facts(
    status: LinkStatus,
    *,
    before: LinkSnapshot,
    verdict: InputVerdict | None,
    hosts_with_symbols: frozenset[str],
    now_mono_ns: int,
) -> ConnectionFacts:
    """The facts of one link at ``now_mono_ns``, with the frames of the window since ``before``."""
    failure = status.last_failure
    return ConnectionFacts(
        link=status.connection_id,
        host=status.host.value,
        route=status.route,
        phase=status.phase,
        streams=status.streams,
        canary=status.canary,
        frames=status.frames,
        window_frames=max(0, status.frames - before.frames),
        bytes_received=status.bytes_received,
        window_bytes=max(0, status.bytes_received - before.bytes_received),
        control_replies=status.counters.control_replies,
        canary_frames=status.counters.canary_frames,
        sequence_gaps=status.sequence_gaps,
        reconnects_1h=status.reconnects_1h,
        last_frame_age_ms=_age_ms(now_mono_ns, status.last_frame_mono_ns),
        last_canary_age_ms=_age_ms(now_mono_ns, status.last_canary_mono_ns),
        compression=status.compression,
        failure=None if failure is None else failure.kind,
        failure_detail="" if failure is None else failure.detail,
        flags=tuple(sorted(status.flags)),
        verdict=verdict,
        cells=probe_cells(status, before, hosts_with_symbols),
    )


def connection_verdicts(verdicts: Iterable[ConnectionVerdict]) -> dict[str, InputVerdict]:
    """The hub's CONNECTION verdict of each link, by link name."""
    return {item.connection_id: item.verdict for item in verdicts}


def all_connection_facts(
    diagnostics: HubDiagnostics,
    *,
    before: Mapping[str, LinkSnapshot],
    verdicts: Mapping[str, InputVerdict],
    now_mono_ns: int,
) -> tuple[ConnectionFacts, ...]:
    """The facts of every link of the hub at ``now_mono_ns``, in the order of the report."""
    hosts = watched_hosts(diagnostics)
    return tuple(
        connection_facts(
            status,
            before=before.get(status.connection_id, NO_SNAPSHOT),
            verdict=verdicts.get(status.connection_id),
            hosts_with_symbols=hosts,
            now_mono_ns=now_mono_ns,
        )
        for status in sorted(diagnostics.links, key=lambda item: link_order_key(item.connection_id))
    )
