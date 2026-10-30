"""HALT: who may set it and what clears it (task SI7; CA-01, PC2-22).

Owner document: .cache/si-design/PLAN.md task SI7 ("HALT from portal, deploy, root, and core
    forwarding his presses only; venue STOP from the same peers; START only through web.sock
    (CA-01)"; tests "halt or venue.stop from uid 1007 is refused; GO LIVE clears HALT; START never
    clears a HALT left by STOP LIVE"; mutation "HALT cleared without his act") and 4.8 (after a
    STOP LIVE, GO LIVE is what clears HALT and re-mints the lva_).

HALT is replayed from the ledger: it holds when the newest of the HALT and LIVE_GO rows is a HALT.
Only his GO LIVE press (a LIVE_GO row, written by consent/live.py for web.sock's golive) clears it.
"""

from typing import Final

from trader_safebox.ledger import Ledger, LedgerKind

HALT_PEERS: Final = frozenset({"portal", "deploy", "root", "core", "sbweb"})
"""The peers whose halt is accepted (core only when it forwards his live.stop or emergency.stop;
the matrix of data/peers.toml enforces that and keeps sictl, uid 1007, out)."""
S1_HALT_SOURCES: Final = frozenset({"core", "portal"})
"""A HALT from these inside the watch window of a release that changed the halt path is S1."""
HALT_SOURCE_VERBS: Final = frozenset({"halt", "live.stop", "emergency.stop"})


class HaltPeerError(ValueError):
    """A halt from a peer outside HALT_PEERS."""


def halted_from(ledger: Ledger) -> bool:
    """True when the newest HALT is newer than the newest LIVE_GO."""
    rows = ledger.timeline((LedgerKind.HALT, LedgerKind.LIVE_GO))
    return bool(rows) and rows[-1][1] == LedgerKind.HALT
