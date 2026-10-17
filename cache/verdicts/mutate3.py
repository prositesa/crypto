"""Third batch (scratch): the key model, the entry points and exit-code constants."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import mutate  # noqa: E402

M = mutate.Mutation
mutate.TEST_DIRS[:] = [
    "tests/unit/ctl",
    "tests/unit/config",
    "tests/unit/binance_read",
    "tests/unit/exchange_core",
]
mutate.MUTATIONS[:] = [
    M("K01", "config: the registry default of the key model becomes SINGLE_KEY_FUTURES",
      "src/trader/config/keys.py",
      "    default=ExchangeKeyModel.SINGLE_KEY_FULL_TRADING,\n",
      "    default=ExchangeKeyModel.SINGLE_KEY_FUTURES,\n"),
    M("K02", "wiring: production_key_model ignores the configuration and returns SEPARATE",
      "src/trader/admin/ctl/real_wiring.py",
      "    return (RegistryDefaults() if config is None else config).get(SEC_EXCHANGE_KEY_MODEL)\n",
      "    return ExchangeKeyModel.SEPARATE_READ_TRADE\n"),
    M("K03", "exchange status ignores the wiring and always judges as SEPARATE_READ_TRADE",
      "src/trader/admin/ctl/exchange.py",
      "    key_model = wiring.key_model()\n",
      "    key_model = __import__('trader_domain.key_model', fromlist=['x']).ExchangeKeyModel.SEPARATE_READ_TRADE\n"),
    M("K04", "is_single_key is only true for SINGLE_KEY_FULL_TRADING", "src/trader_domain/key_model.py",
      "        return self is not ExchangeKeyModel.SEPARATE_READ_TRADE\n",
      "        return self is ExchangeKeyModel.SINGLE_KEY_FULL_TRADING\n"),
    M("K05", "the subject line never says single key", "src/trader/sys/preflight/report.py",
      "    return SUBJECT_STATUS_SINGLE_KEY if key_model.is_single_key else SUBJECT_STATUS\n",
      "    return SUBJECT_STATUS\n"),
    M("K06", "single-key checks no longer cite the answer that recorded the departure",
      "src/trader/sys/preflight/checks.py",
      "    return (*base, ANSWER_KEY_MODEL) if key_model.is_single_key else base\n",
      "    return base\n"),
    M("K07", "exchange status no longer requires an interactive console", "src/trader/admin/ctl/exchange.py",
      "    ctx.console.require_interactive(STATUS_ACTION)\n", "    pass\n"),
    M("K08", "gather: an unusable clock offset no longer halts the signed reads",
      "src/trader/sys/preflight/gather.py",
      '    elif not offset.usable_for_signing:\n        collector.halt("no usable clock offset: signing is refused (fail closed)")\n',
      "    elif not offset.usable_for_signing:\n        pass\n"),
    M("K09", "exit code for UNKNOWN becomes 2 (collides with usage)", "src/trader/admin/ctl/exit_codes.py",
      "EXIT_UNVERIFIED: Final = 3\n", "EXIT_UNVERIFIED: Final = 2\n"),
    M("K10", "position mode: hedge mode becomes a WARN", "src/trader/sys/preflight/checks.py",
      '        CheckStatus.FAIL,\n        observed="hedge mode (dualSidePosition true)",',
      '        CheckStatus.WARN,\n        observed="hedge mode (dualSidePosition true)",'),
    M("K11", "foreign state: a short USD-M position is not foreign", "src/trader/sys/preflight/checks.py",
      "    positions = [p for p in facts.positions or () if p.is_open]\n",
      "    positions = [p for p in facts.positions or () if p.position_amount > 0]\n"),
    M("K12", "USD-M Position.is_open ignores shorts", "src/trader_domain/exchange_models.py",
      '        """True when the net quantity is not zero."""\n        return self.position_amount != 0\n',
      '        """True when the net quantity is not zero."""\n        return self.position_amount > 0\n'),
]

if __name__ == "__main__":
    mutate.main()
