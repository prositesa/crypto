import json
from pathlib import Path

B = "src/trader/adapters/binance/"
T = "src/trader/adapters/base/transport/"
D = "src/trader_domain/"
V = "src/trader/admin/vault/"
C = "src/trader/admin/ctl/"
P = "src/trader/sys/preflight/"
BR = ["tests/unit/binance_read"]
EC = ["tests/unit/exchange_core"]
CTL = ["tests/unit/ctl"]
TR = ["tests/unit/transport", "tests/contract/transport"]
VA = ["tests/unit/vault"]
M = []
def add(id_, file, old, new, tests, **kw):
    M.append(dict(id=id_, file=file, old=old, new=new, tests=tests, **kw))

add("V02_pem_not_masked", V+"scrub.py", "        if _PRIVATE_PEM.search(text):\n            return REDACTED\n", "", VA+CTL)
add("X01_emitter_unmasked", V+"scrub.py", 'self._stream.write(self._masker.mask(text) + "\n")', 'self._stream.write(text + "\n")', VA+CTL)
add("X04_ping_zero_symbols_ok", P+"checks.py", "    if not info.symbols:\n        return _result(\n            CHECK_PING_INFO,", "    if False:\n        return _result(\n            CHECK_PING_INFO,", CTL)
add("X09_connect_failure_continues", P+"gather.py", '        collector.halt(f"the adapter could not connect ({failure.summary})")', "        pass", CTL)
add("X13_no_403_backoff", B+"client.py", "if outcome.outcome_class is OutcomeClass.RATE_LIMITED or response.status == HTTP_WAF_LIMIT:", "if outcome.outcome_class is OutcomeClass.RATE_LIMITED:", BR)
add("X14_connect_fault_indeterminate", D+"outcomes.py", 'return ClassifiedOutcome(OutcomeClass.RETRYABLE_FAILURE, "transport:connect")', 'return ClassifiedOutcome(OutcomeClass.INDETERMINATE, "transport:connect")', EC+BR)
add("X16_urlsafe_b64", T+"signing.py", "return base64.b64encode(self._signer.sign(payload)).decode(\"ascii\")", "return base64.urlsafe_b64encode(self._signer.sign(payload)).decode(\"ascii\")", TR+BR+CTL)
add("X18_sync_on_connect_true", C+"real_wiring.py", "        sync_clock_on_connect=False,", "        sync_clock_on_connect=True,", CTL)
add("X19_scrubber_without_masker", C+"real_wiring.py", "return PatternScrubber(secrets=registered, extra=(self._masker.mask,))", "return PatternScrubber(secrets=registered)", CTL)
add("X20_exit_unverified_value", C+"exit_codes.py", "EXIT_UNVERIFIED: Final = 3", "EXIT_UNVERIFIED: Final = 1", CTL)
add("X21_exit_not_run_value", C+"exit_codes.py", "EXIT_NOT_RUN: Final = 4", "EXIT_NOT_RUN: Final = 1", CTL)
add("X22_exit_failed_value", C+"exit_codes.py", "EXIT_CHECK_FAILED: Final = 1", "EXIT_CHECK_FAILED: Final = 0", CTL)
add("X23_clock_degraded_is_pass_exit", P+"checks.py", "    if offset.state is ClockOffsetState.DEGRADED:\n        return _result(\n            CHECK_CLOCK,\n            title,\n            CheckStatus.WARN,", "    if offset.state is ClockOffsetState.DEGRADED:\n        return _result(\n            CHECK_CLOCK,\n            title,\n            CheckStatus.FAIL,", CTL)
add("X24_info_trading_zero_ok", P+"checks.py", "    trading = sum(1 for spec in info.symbols if spec.status is SymbolStatus.TRADING)\n    if not info.symbols:", "    trading = 0\n    if not info.symbols:", CTL)
Path(r"C:\Users\NSDAA\CRYPTO\.cache\review-conf\spec4.json").write_text(json.dumps(M, indent=1), encoding="utf-8")
print(len(M))
