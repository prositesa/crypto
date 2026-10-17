import json
from pathlib import Path

B = "src/trader/adapters/binance/"
T = "src/trader/adapters/base/transport/"
S = "src/trader/sys/preflight/"
V = "src/trader/admin/vault/"
CTL = ["tests/unit/ctl"]
BR = ["tests/unit/binance_read"]
M = []


def add(id_, file, old, new, tests, **kw):
    M.append(dict(id=id_, file=file, old=old, new=new, tests=tests, **kw))


# --- SAFE-07
add("S1_drop_auth_or_clock_halt", S + "gather.py",
    "HALTING_CLASSES: Final = frozenset({OutcomeClass.AUTH_OR_CLOCK, OutcomeClass.RATE_LIMITED})",
    "HALTING_CLASSES: Final = frozenset({OutcomeClass.RATE_LIMITED})", CTL)
add("S1b_drop_rate_limited_halt", S + "gather.py",
    "HALTING_CLASSES: Final = frozenset({OutcomeClass.AUTH_OR_CLOCK, OutcomeClass.RATE_LIMITED})",
    "HALTING_CLASSES: Final = frozenset({OutcomeClass.AUTH_OR_CLOCK})", CTL)
add("S1c_no_class_halt_at_all", S + "gather.py",
    "or outcome.outcome_class in HALTING_CLASSES\n", "or False\n", CTL)
add("S2_faults_import_broken", T + "faults.py",
    '"""', '"""\nraise ImportError("broken on purpose")\n', ["tests/unit/exchange_core/test_outcomes.py"])
add("S3_credman_unusable_required", V + "windows.py",
    "    def targets(self, prefix: str)",
    "    def targets(self, prefix: str) -> tuple[str, ...]:\n        raise VaultUnavailableError('mutant: store unusable')\n\n    def _orig_targets(self, prefix: str)",
    ["tests/unit/vault/test_windows_real.py"], env={"RUN_REQUIRE_CREDMAN": "1"})
add("S3b_credman_unusable_not_required_is_a_skip", V + "windows.py",
    "    def targets(self, prefix: str)",
    "    def targets(self, prefix: str) -> tuple[str, ...]:\n        raise VaultUnavailableError('mutant: store unusable')\n\n    def _orig_targets(self, prefix: str)",
    ["tests/unit/vault/test_windows_real.py"])
add("S4_pywin32_missing", T + "faults.py", '"""', '"""', ["tests/unit/vault/test_windows_real.py"],
    shadow={"win32cred.py": "raise ImportError('pywin32 missing')\n"})

# --- F6
add("F6a_recv_window_literal", B + "adapter.py", "                settings.recv_window_ms,\n", "                5000,\n", BR)
add("F6b_fraction_literal_futures", B + "adapter.py",
    "                    limit_per_minute=settings.ip_weight_limit_per_minute,\n                    non_protect_fraction=settings.ip_weight_fraction,\n",
    "                    limit_per_minute=settings.ip_weight_limit_per_minute,\n                    non_protect_fraction=0.5,\n", BR)
add("F6b2_fraction_literal_spot", B + "adapter.py",
    "                    limit_per_minute=settings.spot_weight_limit_per_minute,\n                    non_protect_fraction=settings.ip_weight_fraction,\n",
    "                    limit_per_minute=settings.spot_weight_limit_per_minute,\n                    non_protect_fraction=0.5,\n", BR)
add("F6b3_pool_limit_literal", B + "adapter.py",
    "limit_per_minute=settings.ip_weight_limit_per_minute,", "limit_per_minute=2400,", BR)
add("F6c_write_is_read", B + "settings.py", "write_ms=self.write_ms,", "write_ms=self.read_ms,", BR)
add("F6d_connect_is_total", B + "settings.py", "connect_ms=self.connect_ms,", "connect_ms=self.total_ms,", BR)
add("F6d2_read_is_write", B + "settings.py", "read_ms=self.read_ms,", "read_ms=self.write_ms,", BR)
add("F6d3_total_is_connect", B + "settings.py", "total_ms=self.total_ms,", "total_ms=self.connect_ms,", BR)
add("F6e_interval_num_not_required", B + "adapter.py", "                and limit.interval_num == 1\n", "", BR)
add("F6e2_interval_not_required", B + "adapter.py", "                and limit.interval is RateLimitInterval.MINUTE\n", "", BR)
add("F6f_algo_store_ignored_in_scope", S + "gather.py",
    "        names.update(order.symbol for order in working.algo)\n", "", CTL)
add("F6f2_normal_store_ignored_in_scope", S + "gather.py",
    "        names.update(order.symbol for order in working.normal)\n", "", CTL)
add("F6g_ban_minimum_12", B + "budget.py", "BAN_MINIMUM_S: Final = 120", "BAN_MINIMUM_S: Final = 12", BR)
add("F6g2_ban_maximum_1day", B + "budget.py", "BAN_MAXIMUM_S: Final = 3 * 86_400", "BAN_MAXIMUM_S: Final = 86_400", BR)
add("F6g3_throttle_default_6", B + "budget.py", "THROTTLE_DEFAULT_S: Final = WEIGHT_WINDOW_S", "THROTTLE_DEFAULT_S: Final = 6", BR)
add("F6g4_window_6", B + "budget.py", "WEIGHT_WINDOW_S: Final = 60", "WEIGHT_WINDOW_S: Final = 6", BR)

# --- F8
CT = ["tests/contract/transport/test_lifecycle.py"]
add("F8a_begin_write_ignores_abort", T + "stdlib_transport.py",
    "            if self.aborted.is_set():\n                return False\n            self.phase = FaultPhase.WRITE",
    "            self.phase = FaultPhase.WRITE", CT)
add("F8a2_guard_removed_in_write", T + "stdlib_transport.py",
    "        if not job.begin_write():\n            raise self._faults.build(\n                FaultPhase.CONNECT,\n                FaultClass.TIMEOUT,\n                FaultReason.DEADLINE_EXPIRED,\n                prepared.description,\n            )\n",
    "        job.begin_write()\n", CT)
add("F8a3_guard_and_remaining_ignore_abort", T + "stdlib_transport.py", "X", "X", CT,
    edits=[
        dict(file=T + "stdlib_transport.py",
             old="        if not job.begin_write():\n            raise self._faults.build(\n                FaultPhase.CONNECT,\n                FaultClass.TIMEOUT,\n                FaultReason.DEADLINE_EXPIRED,\n                prepared.description,\n            )\n",
             new="        job.begin_write()\n"),
        dict(file=T + "stdlib_transport.py",
             old="        if left_ns <= 0 or job.aborted.is_set():", new="        if left_ns <= 0:"),
    ])
add("F8b_no_refund_on_request_refused", B + "client.py",
    "        except RequestRefusedError:\n            budget.refund(ticket)\n",
    "        except RequestRefusedError:\n            pass\n", BR)
add("F8b2_request_refused_not_rejected", B + "client.py",
    "operation, local_outcome(OutcomeClass.REJECTED, RULE_REQUEST_REFUSED)",
    "operation, local_outcome(OutcomeClass.RETRYABLE_FAILURE, RULE_REQUEST_REFUSED)", BR)
TLS = ["tests/unit/transport/test_wire_and_tls.py"]
add("F8c_empty_store_not_refused", T + "tls.py", "    if not context.get_ca_certs():", "    if False:", TLS)
add("F8c2_any_trust_accepted", T + "tls.py",
    "                trust is True or (isinstance(trust, set | frozenset) and server_auth in trust)",
    "                True", TLS)
add("F8c3_any_encoding_accepted", T + "tls.py", "if encoding == _X509_ASN and (", "if (", TLS)
add("F8c4_only_root_store", T + "tls.py", '_WINDOWS_STORES: Final = ("ROOT", "CA")', '_WINDOWS_STORES: Final = ("ROOT",)', TLS)

Path(r"C:\Users\NSDAA\CRYPTO\.cache\review-tests\spec.json").write_text(json.dumps(M, indent=1), encoding="utf-8")
print(len(M), "mutants")
