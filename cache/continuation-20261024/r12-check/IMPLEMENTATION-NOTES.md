# R12 continuation evidence

The claimed work is the existing R12-2 slice; R12-1 limit reporting was reused. No credentials,
signed/account reads, live mode, real network, git/sync operations or Linux processes were used by
this owner. The parent coordinates canonical Linux acceptance and final gates.

## Scenario format reconciliation

The slice names three strict TradeIntent documents and `book_four_longs.json`. The latter is an
explicit array of strict VirtualStaticPosition construction rows, not a fourth TradeIntent or a
donated account snapshot. All financial JSON values are bounded decimal strings. This clerical
reconciliation was approved by the parent before writing the four fixtures.

## Current implementation

The CLI validates all files and PAPER/SIMULATION mode before constructing public resources. An
explicit LIVE intent is refused even with a PAPER/SIMULATION override. The native factory loads
the same transient scenario rows and static book before genesis. Its sole clock bundle supplies
the public MarketHub, market source, native Stage A and R11 engine. Preview selects the existing
OFFLINE guard label and never returns an executable approval/reservation. No ceiling is written.

`risk_wiring.py` preserves the hub's automatic benchmark/reference watches. The fake injects
public HTTP/stream observations and explicitly measured market/health/funding reader inputs;
it never supplies a RiskVerdict, Stage A, account, repository or genesis result.

## Verification and limits

- The earlier 18 distinct offline-preview cases have terminal Windows pass evidence across the
  preserved 17-pass run plus the corrected LIVE-case pass. They were not repeated.
- Two additional copy/hash boundary cases: 2 passed, 18 deselected in 0.96 s; see
  `offline-preview-new-boundaries-windows.txt`.
- Final Ruff check, Ruff format check and mypy all passed over the final eight Python files;
  the terminal outputs are recorded in `final-static-results.json`.
- Parser's earlier 22-case AST-isolated proof is not canonical pytest acceptance. The parent
  will run the actual command module on Linux; its existing app import remains Linux dependent.
- Native full-pipeline calibration initially produced real REJECTED CALC_FAILURE and
  LIQUIDITY_UNKNOWN, weight154. All failed calibration logs remain RED evidence. Subsequent logs
  diagnose async fake starvation, coherent quality inputs, and depth snapshot/update alignment.
  The final actual native command probe passed APPROVED/EXIT0 with the measured last-trade
  operand: `native-command-probe-windows-measured-last.txt`. Its real gate report is open,
  source Stage A supplied the derived hash, and all three native books built successfully.
  This cache probe is calibration, not a replacement for canonical Linux pytest acceptance.
- The remaining actual Windows native scenarios passed: SIMULATION approval (exit 0, weight
  178), all four explicit native positions present and read by the real collector (expected
  refusal exit 1), and production missing-observation refusal with all three reported gaps.
  See `remaining-native-checks-windows.txt`. PAPER approval was not repeated.
- Final owned source/fixture hashes and the scoped check ledger are in
  `final-source-manifest.json`. Canonical Linux command/architecture acceptance remains pending
  with the parent; source is frozen for its immutable snapshot.

## Open production data availability

Phase 3 currently has no rolling 24h quote-volume or last-trade observation, and its single mark
funding field does not provide both independent predicted and last-settled FundingSample rates.
The production projection returns missing values and the real engine refuses them. The result
reports these three gaps. The last-trade requirement was confirmed by the unchanged native
`risk_book.pool_cost_per_unit_usd` error in `math-trace-windows.txt`. No favorable volume/rate
default, copied funding prediction or synthetic production currentness was added. Public
adapter extensions and final gate acceptance remain
separate parent-owned work; this is not a production-ready or all-R12-complete claim.
