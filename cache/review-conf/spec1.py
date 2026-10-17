import json
from pathlib import Path

B = "src/trader/adapters/binance/"
D = "src/trader_domain/"
BR = ["tests/unit/binance_read"]
EC = ["tests/unit/exchange_core"]
CL = ["tests/unit/clock", "tests/unit/exchange_core"]
CTL = ["tests/unit/ctl"]

M = []
def add(id_, file, old, new, tests, **kw):
    M.append(dict(id=id_, file=file, old=old, new=new, tests=tests, **kw))

add("M01_account_weight", B+"endpoints.py",
    '"/fapi/v3/account",\n    signed=True,\n    weight=5,', '"/fapi/v3/account",\n    signed=True,\n    weight=1,', BR)
add("M02_openorders_weight40", B+"endpoints.py",
    'weight_without_symbol=_WEIGHT_ALL_SYMBOLS_ORDERS,\n    source="BX-DC-06, BX section 4.2 (weights: connector, A-02)",',
    'weight_without_symbol=1,\n    source="BX-DC-06, BX section 4.2 (weights: connector, A-02)",', BR)
add("M03_swallow_algo_failure", B+"adapter.py",
    "        algo_payload = await self._get(WORKING_ALGO_ORDERS, params)\n",
    "        try:\n            algo_payload = await self._get(WORKING_ALGO_ORDERS, params)\n        except ExchangeReadError:\n            algo_payload = []\n", BR+CTL)
add("M04_unknown_code_rejected", D+"outcomes.py",
    'return _indeterminate("code:unknown", http_status, code)',
    'return ClassifiedOutcome(OutcomeClass.REJECTED, f"code:{code}", http_status, code)', EC+BR)
add("M05_unlisted_status_retryable", D+"outcomes.py",
    'return _indeterminate("http:unlisted", http_status, None)',
    'return ClassifiedOutcome(OutcomeClass.RETRYABLE_FAILURE, "http:unlisted", http_status)', EC+BR)
add("M06_503_unknown_retryable", D+"outcomes.py",
    'return _indeterminate("http:503_unknown_error", http_status, None)',
    'return ClassifiedOutcome(OutcomeClass.RETRYABLE_FAILURE, "http:503_unknown_error", http_status)', EC+BR)
add("M07_clock_max_rtt", D+"clock.py",
    "best = min(usable, key=lambda sample: (sample.rtt_ns, -sample.anchor_mono_ns))",
    "best = max(usable, key=lambda sample: (sample.rtt_ns, -sample.anchor_mono_ns))", CL+BR)
add("M08_clock_midpoint_end", D+"clock.py",
    "midpoint_utc_ns = utc_ns - rtt_ns // _HALF", "midpoint_utc_ns = utc_ns", CL+BR)
add("M09_alarm_strict", D+"clock.py",
    "if abs(best.offset_ns) >= alarm_ns:", "if abs(best.offset_ns) > alarm_ns:", CL+BR+CTL)
add("M10_uncertainty_halved", D+"clock.py",
    "uncertainty_ns=(rtt_ns + SERVER_TIME_RESOLUTION_NS + 1) // _HALF,",
    "uncertainty_ns=rtt_ns // _HALF,", CL+BR)
add("M11_no_half_ms", D+"clock.py",
    "exchange_ns = server_time_ms * NS_PER_MS + SERVER_TIME_RESOLUTION_NS // _HALF",
    "exchange_ns = server_time_ms * NS_PER_MS", CL+BR)
add("M12_lane_cap_ignores_fraction", B+"budget.py",
    "return int(Decimal(limit_per_minute) * Decimal(str(fraction)))", "return limit_per_minute", BR)
add("M13_protect_throttled", B+"budget.py",
    "        if lane is not Lane.PROTECT:\n            if self._throttled_until is not None:",
    "        if True:\n            if self._throttled_until is not None:", BR)
add("M14_stale_reading_replaces", B+"budget.py",
    "                or ticket.number >= held.ticket_number\n", "                or True\n", BR)
add("M15_unknown_exit_zero", "src/trader/admin/ctl/exit_codes.py",
    "    if report.unknown or not report.passed:\n        return EXIT_UNVERIFIED",
    "    if False:\n        return EXIT_UNVERIFIED", CTL)
add("M16_unknown_counts_as_pass", "src/trader/sys/preflight/model.py",
    "PASSING_STATUSES: Final = frozenset({CheckStatus.PASS, CheckStatus.WARN})",
    "PASSING_STATUSES: Final = frozenset({CheckStatus.PASS, CheckStatus.WARN, CheckStatus.UNKNOWN})", CTL)
add("M17_unsaid_flag_passes", "src/trader/sys/preflight/checks.py",
    "    if unsaid or not restrictions.withdrawal_disabled:", "    if False:", CTL+EC)
add("M18_foreign_ignores_algo", "src/trader/sys/preflight/checks.py",
    "scoped_orders = sorted(s for s in (set(normal) | set(algo)) if in_scope(s))",
    "scoped_orders = sorted(s for s in set(normal) if in_scope(s))", CTL)
add("M19_margin_unreadable_ok", "src/trader/sys/preflight/checks.py",
    "    unreadable = [\n        s for s in scope if s not in by_symbol or by_symbol[s].margin_type is MarginType.UNKNOWN\n    ]",
    "    unreadable = []", CTL)
add("M20_no_halt_on_rate_limit", "src/trader/sys/preflight/gather.py",
    "HALTING_CLASSES: Final = frozenset({OutcomeClass.AUTH_OR_CLOCK, OutcomeClass.RATE_LIMITED})",
    "HALTING_CLASSES: Final = frozenset()", CTL)
add("M21_refund_after_write", B+"client.py",
    "            if not fault.request_may_have_been_sent:\n                budget.refund(ticket)",
    "            budget.refund(ticket)", BR)
add("M22_no_429_throttle", B+"client.py",
    "                budget.record_throttle(HTTP_TOO_MANY_REQUESTS, retry_after)", "                pass", BR)
add("M23_trading_symbol_skipped", B+"parse_market.py",
    "if status in {_STATUS_TRADING, _UNREADABLE_STATUS}:", "if status in {_UNREADABLE_STATUS}:", BR)
add("M24_float_json", B+"parsing.py",
    "json.loads(text, parse_float=Decimal, parse_constant=_refuse_constant)",
    "json.loads(text, parse_constant=_refuse_constant)", BR)
add("M25_no_adopt_limit", B+"adapter.py",
    "                self._budgets[HostKind.FUTURES].adopt_limit(limit.limit)\n", "                pass\n", BR)
add("M26_sign_payload_without_recvwindow", "src/trader/adapters/base/transport/signing.py",
    "        revealed += [\n            (RECV_WINDOW_PARAM, str(self._recv_window_ms)),\n            (TIMESTAMP_PARAM, str(timestamp_ms)),\n        ]",
    "        revealed += [\n            (TIMESTAMP_PARAM, str(timestamp_ms)),\n        ]", BR+CTL+["tests/unit/transport"])
add("M27_is_open_long_only", D+"exchange_models.py",
    "        return self.position_amount != 0", "        return self.position_amount > 0", EC+BR+CTL)
add("M28_clock_refused_not_invalidated", B+"adapter.py",
    "            on_clock_refused=self._estimator.invalidate,", "            on_clock_refused=lambda: None,", BR)
Path(r"C:\Users\NSDAA\CRYPTO\.cache\review-conf\spec1.json").write_text(json.dumps(M, indent=1), encoding="utf-8")
print(len(M))
