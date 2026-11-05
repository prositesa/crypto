"""H4-D5: a foreign position on a symbol we neither trade nor hold freezes and halts the venue.

Plan: .cache/p5-design/PLAN.md 7.5 D3 "foreign position or order: on a symbol we trade or hold:
FREEZE that symbol, alert, never touched ... Elsewhere: record only"; N11.

Product: src/trader_domain/recon_model.py ``_compare_positions`` (~lines 2548-2556) judges every
position the read lists, and ``_compare_position`` (~2466-2504) finds a foreign position's
appearance unexplained: D2 MISMATCH RC-O07, NTC.UNKNOWN_POSITION_STATE (the whole venue is then
inconsistent: entries are refused on EVERY symbol), the EXCHANGE_FAULT input, and HALTED at
recon.max_resolve_s. A manual web trade on any other symbol of the account stops the book.
(It is never protected or closed: N11 holds.)
"""

from _rig import boot, verdict

boot()

from tests.hardening.h4.drift import COIN_KEY, Shown, h4_rig, outside_entry  # noqa: E402
from trader_domain.exec_ids import Ownership  # noqa: E402
from trader_domain.risk_codes import RiskCode  # noqa: E402

h4 = h4_rig()
h4.settle()
assert h4.recon.entries_allowed()
request = outside_entry(h4.coin, serial=7, price=None, quantity="1", inverse=True)
h4.coin_reads.rename[request.client_id] = Shown("web_FOREIGN_2", Ownership.FOREIGN)
runs = []
for _ in range(3):
    h4.advance_s(61)
    runs.append(h4.must_full())
first = runs[0]
present = (
    RiskCode.UNKNOWN_POSITION_STATE in first.verdicts.ntc
    or first.exchange_fault
    or not h4.recon.entries_allowed()
)
verdict(
    "H4-D5",
    present,
    f"{COIN_KEY.symbol} (not traded, not held) foreign position: ntc="
    f"{[c.value for c in first.verdicts.ntc]}, exchange_fault={first.exchange_fault}, "
    f"BTCUSDT entry_code={h4.recon.entry_code(h4.key)}, halted={h4.recon.halted}",
    "recorded only (D3 MATCH): the venue stays consistent, BTCUSDT entries allowed, no "
    "EXCHANGE_FAULT input, never HALTED",
)
