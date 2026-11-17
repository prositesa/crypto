"""The start self-test of the sbox process (task SI5, selftest.py).

Owner document: .cache/si-design/PLAN.md 4.3 ("selftest.py: the start self-test"), 4.13 g (the
    local start health check: internal facts only, never exchange reachability), 4.18 (a cut
    journal tail is a notice, not a start failure) and 4.4 rule 3 (RLIMIT_NOFILE 1024 with at
    least 900 descriptors kept free).

Every check reads only image DATA and sbox's own state; nothing here opens a socket or reads a
secret. The result names fixed check codes only. The signer known-answer vectors belong to SI4's
selftest hooks and join this list when the signers are composed into sbox.
"""

import resource
from dataclasses import dataclass
from pathlib import Path
from typing import Final

from trader_safebox import venues, wire
from trader_safebox.codes import GuardCode, RefusalKind
from trader_safebox.gate import journal
from trader_safebox.gate.conn import FrameError, decode_write, encode_reply
from trader_safebox.gate.peers import PolicyError, socket_policy
from trader_safebox.guard.money import GuardInputError
from trader_safebox.guard.rules import parse_ceiling_defaults
from trader_safebox.ledger import Ledger, LedgerError
from trader_safebox.vault.clock import Clock

SOCKETS: Final = ("sbox.sock", "sbgk.sock", "attest.sock", "web.sock", "root.sock")
NOFILE: Final = 1_024
FD_FREE_MIN: Final = 900
_DATA: Final = Path(__file__).resolve().parent / "data"
_KAT_REQUEST: Final = (
    b'{"payload":{"client_id":"SELFTEST","endpoint_id":"SELFTEST","envelope":null,'
    b'"intent_id":null,"params":{},"request_id":"SELFTEST","segment":"USD_M",'
    b'"venue":"BINANCE"},"v":1,"verb":"gate.write"}'
)
_KAT_REPLY: Final = (
    b'{"payload":{"fault_phase":null,"not_ready":null,"outcome":"REFUSED","refusal":'
    b'{"code":"GUARD.ALLOWLIST","kind":"CATEGORICAL","retry_after_ms":null},'
    b'"request_id":"SELFTEST","sent":null},"v":1,"verb":"gate.write"}'
)


@dataclass(frozen=True, slots=True)
class SelftestReport:
    failures: tuple[str, ...]
    notices: tuple[str, ...]

    @property
    def ok(self) -> bool:
        return not self.failures


def _matrix() -> bool:
    try:
        for name in SOCKETS:
            socket_policy(name)
    except (PolicyError, KeyError, ValueError):
        return False
    return True


def _allowlist() -> bool:
    try:
        for venue in wire.Venue:
            venues.table(venue)
    except (venues.AllowlistDataError, ValueError, OSError):
        return False
    return True


def _ceilings() -> bool:
    try:
        parse_ceiling_defaults(
            (_DATA / "ceilings.default.json").read_bytes(),
            (_DATA / "allowlist" / "kraken.json").read_bytes(),
        )
    except (GuardInputError, ValueError, OSError):
        return False
    return True


def _codec() -> bool:
    outcome = wire.GateOutcome(
        request_id="SELFTEST",
        outcome=wire.GateOutcomeKind.REFUSED,
        sent=None,
        refusal=wire.GateRefusal(
            code=GuardCode.ALLOWLIST, kind=RefusalKind.CATEGORICAL, retry_after_ms=None
        ),
        not_ready=None,
        fault_phase=None,
    )
    try:
        request = decode_write(_KAT_REQUEST)
        reply = encode_reply(outcome)
    except (FrameError, wire.WireError):
        return False
    return request.request_id == "SELFTEST" and reply == len(_KAT_REPLY).to_bytes(4, "big") + (
        _KAT_REPLY
    )


def _descriptors() -> bool:
    soft, _ = resource.getrlimit(resource.RLIMIT_NOFILE)
    try:
        open_now = sum(1 for _ in Path("/proc/self/fd").iterdir())
    except OSError:
        return False
    return soft >= NOFILE and soft - open_now >= FD_FREE_MIN


def run(
    *, journal_dir: Path | None = None, ledger_path: Path | None = None, clock: Clock | None = None
) -> SelftestReport:
    """Run every check; the failures and notices are fixed codes."""
    failures: list[str] = []
    notices: list[str] = []
    for code, check in (
        ("PEER_MATRIX", _matrix),
        ("ALLOWLIST", _allowlist),
        ("CEILINGS", _ceilings),
        ("CODEC_KAT", _codec),
        ("FD_HEADROOM", _descriptors),
    ):
        if not check():
            failures.append(code)
    if journal_dir is not None and journal_dir.exists():
        try:
            if journal.inspect(journal_dir) is not None:
                notices.append("JOURNAL_TAIL_CUT")
        except journal.JournalError:
            failures.append("JOURNAL")
    if ledger_path is not None and ledger_path.exists() and clock is not None:
        try:
            Ledger(ledger_path, clock=clock).close()
        except (LedgerError, OSError, ValueError):
            failures.append("LEDGER")
    return SelftestReport(tuple(failures), tuple(notices))
