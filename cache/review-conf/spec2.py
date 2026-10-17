import json
from pathlib import Path

B = "src/trader/adapters/binance/"
T = "src/trader/adapters/base/transport/"
D = "src/trader_domain/"
BR = ["tests/unit/binance_read"]
EC = ["tests/unit/exchange_core"]
CL = ["tests/unit/clock", "tests/unit/exchange_core"]
CTL = ["tests/unit/ctl"]
TR = ["tests/unit/transport", "tests/contract/transport"]
VA = ["tests/unit/vault"]

M = []
def add(id_, file, old, new, tests, **kw):
    M.append(dict(id=id_, file=file, old=old, new=new, tests=tests, **kw))

add("T01_origin_allowlist_off", T+"wire.py",
    "    if request.origin not in settings.allowed_origins:\n        raise RequestRefusedError(f\"origin {request.origin} is not in the allowed origins\")",
    "    if False:\n        raise RequestRefusedError(\"x\")", TR)
add("T02_follow_redirects", T+"httpx2_transport.py",
    "            follow_redirects=False,\n            timeout=timeout,", "            follow_redirects=True,\n            timeout=timeout,", TR)
add("T04_encoding_check_off", T+"wire.py",
    "    if any(item not in (\"\", _IDENTITY) for item in encodings):", "    if False:", TR)
add("T05_connect_fault_counts_as_sent", T+"faults.py",
    "        return self.phase is not FaultPhase.CONNECT", "        return True", TR+BR)
add("T07_signature_not_scrubbed", T+"scrub.py",
    "        result = _SIGNATURE.sub(_GROUP_ONE, result)\n", "", TR)
add("T11_exchange_info_cap", B+"settings.py",
    "max_response_bytes=max(self.max_response_bytes, self.exchange_info_max_bytes),",
    "max_response_bytes=self.max_response_bytes,", BR+CTL)
add("T12_ban_min", B+"budget.py", "BAN_MINIMUM_S: Final = 120", "BAN_MINIMUM_S: Final = 12", BR)
add("T13_throttle_default", B+"budget.py", "THROTTLE_DEFAULT_S: Final = WEIGHT_WINDOW_S", "THROTTLE_DEFAULT_S: Final = 6", BR)
add("T14_symbol_check_off", B+"adapter.py",
    "    if not all(char.isalnum() or char in SYMBOL_EXTRA_CHARS for char in checked):\n        raise ValueError(\"not a valid exchange symbol\")\n",
    "", BR)
add("T15_step_detection_off", D+"clock.py",
    "        if abs(skew_ns) > self._allowance_ns(age_ns):\n            return OffsetReason.CLOCK_STEPPED",
    "        if False:\n            return OffsetReason.CLOCK_STEPPED", CL+BR)
add("T16_stale_off", D+"clock.py",
    "        if age_ns > self._policy.max_sample_age_s * NS_PER_S:\n            return OffsetReason.SAMPLES_STALE",
    "        if False:\n            return OffsetReason.SAMPLES_STALE", CL+BR)
add("T18_alarm_unknown_not_fail", "src/trader/sys/preflight/checks.py",
    "CheckStatus.UNKNOWN if only_no_sample else CheckStatus.FAIL,", "CheckStatus.UNKNOWN,", CTL)
add("T21_secret_whitespace_ok", "src/trader/admin/vault/commands.py",
    "    if entered != entered.strip():", "    if False:", VA)
add("T23_signature_plus_unencoded", T+"encoding.py",
    "    return quote(text, safe=\"\")", "    return quote(text, safe=\"/+=\")", TR+BR+CTL)
add("T24_preset_ok", T+"signing.py",
    "            if name.lower() in _RESERVED_PARAMS:\n                raise SigningRefusedError(f\"the request already has the parameter {name}\")",
    "            pass", TR)
add("T26_leverage_default", B+"parse_account.py",
    "\"leverage\": required(obj, \"leverage\"),", "\"leverage\": obj.get(\"leverage\", 1),", BR+CTL)
add("T27_cantrade_default", B+"parse_account.py",
    "\"can_trade\": _required_flag(obj, \"canTrade\"),", "\"can_trade\": obj.get(\"canTrade\", True),", BR+CTL)
add("T29_leverage_cap_inclusive", "src/trader/sys/preflight/checks.py",
    "by_symbol[s].leverage > cap]", "by_symbol[s].leverage >= cap]", CTL)
add("T31_5028_not_resync", D+"outcomes.py",
    "CLOCK_RESYNC_CODES: Final = frozenset({-1021, -5028})", "CLOCK_RESYNC_CODES: Final = frozenset({-1021})", EC+BR)
add("T32_reject_range_edge", D+"outcomes.py",
    "REJECTED_RANGES: Final = ((-1130, -1100), (-2028, -2024), (-4061, -4003))",
    "REJECTED_RANGES: Final = ((-1130, -1101), (-2028, -2024), (-4061, -4003))", EC+BR)
add("T33_refund_noop", B+"budget.py",
    "        self._charges = deque(c for c in self._charges if c.number != ticket.number)", "        pass", BR)
add("T35_apikeyid_not_masked", "src/trader/admin/ctl/exchange.py",
    "    ctx.masker.add(key.api_key_id)\n", "", CTL)
add("T37_public_adapter_keeps_spot", "src/trader/admin/ctl/real_wiring.py",
    "update={\"spot_origin\": None, \"clock_policy\": policy}", "update={\"clock_policy\": policy}", CTL)
add("T40_ping_unverified_exit", "src/trader/sys/preflight/report.py",
    "        not_verified=public_not_verified_items(),", "        not_verified=(),", CTL)
add("T41_wrong_signed_flag_time", B+"endpoints.py",
    "SERVER_TIME: Final = _endpoint(\n    \"server_time\",\n    \"/fapi/v1/time\",\n    signed=False,",
    "SERVER_TIME: Final = _endpoint(\n    \"server_time\",\n    \"/fapi/v1/time\",\n    signed=True,", BR+CTL)
add("T42_balance_path_v2", B+"endpoints.py", "\"/fapi/v3/balance\"", "\"/fapi/v2/balance\"", BR)
add("T43_algo_path", B+"endpoints.py", "\"/fapi/v1/openAlgoOrders\"", "\"/fapi/v1/openOrders\"", BR+CTL)
add("T44_spot_host_is_futures", B+"endpoints.py", "    host=HostKind.SPOT,\n", "    host=HostKind.FUTURES,\n", BR+CTL)
add("T45_recvwindow_ignored", B+"adapter.py", "                settings.recv_window_ms,\n            )\n        )\n        self._budgets", "                5000,\n            )\n        )\n        self._budgets", BR)
Path(r"C:\Users\NSDAA\CRYPTO\.cache\review-conf\spec2.json").write_text(json.dumps(M, indent=1), encoding="utf-8")
print(len(M))
