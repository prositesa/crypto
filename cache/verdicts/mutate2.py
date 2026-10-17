"""Second batch of mutations (scratch). Same harness as mutate.py, different list."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import mutate  # noqa: E402

CHECKS = mutate.CHECKS
GATHER = "src/trader/sys/preflight/gather.py"
REPORT = mutate.REPORT
READONLY = "src/trader/adapters/base/readonly.py"
PARSE_MARKET = "src/trader/adapters/binance/parse_market.py"

M = mutate.Mutation
mutate.MUTATIONS[:] = [
    M("B01", "listing: a delivery contract dated today counts as expired", CHECKS,
      "        elif due < today:\n", "        elif due <= today:\n"),
    M("B02", "listing: an empty listing is UNKNOWN instead of FAIL", CHECKS,
      '            check_id,\n            _LISTING_TITLE,\n            CheckStatus.FAIL,\n            observed="0 symbols",',
      '            check_id,\n            _LISTING_TITLE,\n            CheckStatus.UNKNOWN,\n            observed="0 symbols",'),
    M("B03", "gather: a key-refusal code no longer halts the later reads", GATHER,
      "            or outcome.exchange_code in REFUSAL_HINTS\n", "            or False\n"),
    M("B04", "key model: Futures OFF under SINGLE_KEY_FUTURES is a PASS", CHECKS,
      "_EXPECTED_ON: Final = _Stance(on=CheckStatus.PASS, off=CheckStatus.WARN)",
      "_EXPECTED_ON: Final = _Stance(on=CheckStatus.PASS, off=CheckStatus.PASS)"),
    M("B05", "key model: Futures OFF under SINGLE_KEY_FULL_TRADING is a PASS", CHECKS,
      "_FUTURES_NEEDED: Final = _Stance(on=CheckStatus.WARN, off=CheckStatus.WARN)",
      "_FUTURES_NEEDED: Final = _Stance(on=CheckStatus.WARN, off=CheckStatus.PASS)"),
    M("B06", "bookTicker parser: a repeated symbol is not left out", PARSE_MARKET,
      "    return _ROW_DUPLICATE_NOTE if row.symbol in seen else row\n", "    return row\n"),
    M("B07", "read-only view: an adapter without a COIN-M read answers 'flat'", READONLY,
      "        raise ExchangeReadError(\n            COIN_M_OPERATION, ClassifiedOutcome(OutcomeClass.REJECTED, RULE_COIN_M_UNSUPPORTED)\n        )\n",
      "        return CoinMHoldings(positions=(), working_orders=(), as_of_utc_ns=1)\n"),
    M("B08", "gather: stop_all_requests (HTTP 418 ban) no longer halts the run", GATHER,
      "            outcome.stop_all_requests\n            or outcome.outcome_class in HALTING_CLASSES\n",
      "            outcome.outcome_class in HALTING_CLASSES\n"),
    M("B09", "report: a successful apiTradingStatus read no longer answers BX-PROBE-14", REPORT,
      "            facts.working_orders,\n            facts.trading_status,\n",
      "            facts.working_orders,\n"),
    M("B10", "check_coinm_flat: a COIN-M read with no position rows and no orders is not a PASS", CHECKS,
      "    held = holdings.held_positions\n    if holdings.is_flat:\n",
      "    held = holdings.held_positions\n    if holdings.is_flat and holdings.positions:\n"),
    M("B11", "listing: a WARN-class mismatch no longer wins over nothing (PASS despite not_listed)", CHECKS,
      "    if cross.not_listed:\n        problems.append(",
      "    if False and cross.not_listed:\n        problems.append("),
    M("B12", "apiTradingStatus: the whole-account read is narrowed to the traded symbols only", "src/trader/sys/preflight/gather.py",
      "    trading_status = await collector.read(OP_TRADING_STATUS, adapter.api_trading_status)\n",
      "    trading_status = await collector.read(OP_TRADING_STATUS, lambda: adapter.api_trading_status(scope[0] if scope else None))\n"),
]

if __name__ == "__main__":
    mutate.main()
