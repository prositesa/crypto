"""Throwaway mutation check: every mutation of my modules must make a test fail.

Runs against a COPY of src/ in .cache/exchange-core/mut, never against the shared tree.
"""

import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path("C:/Users/NSDAA/CRYPTO")
WORK = ROOT / ".cache" / "exchange-core" / "mut"
PY = str(ROOT / ".venv" / "Scripts" / "python.exe")

MUTATIONS = [
    ("trader_domain/clock.py", "if abs(best.offset_ns) >= alarm_ns:", "if abs(best.offset_ns) > alarm_ns:"),
    ("trader_domain/clock.py", "best = min(usable, key=lambda sample: (sample.rtt_ns, -sample.anchor_mono_ns))", "best = usable[-1]"),
    ("trader_domain/clock.py", "best = min(usable, key=lambda sample: (sample.rtt_ns, -sample.anchor_mono_ns))", "best = min(usable, key=lambda sample: sample.rtt_ns)"),
    ("trader_domain/clock.py", "uncertainty_ns=(rtt_ns + SERVER_TIME_RESOLUTION_NS + 1) // _HALF,", "uncertainty_ns=(SERVER_TIME_RESOLUTION_NS + 1) // _HALF,"),
    ("trader_domain/clock.py", "        if abs(skew_ns) > self._allowance_ns(age_ns):\n            return OffsetReason.CLOCK_STEPPED\n        return None", "        return None"),
    ("trader_domain/clock.py", "if age_ns > self._policy.max_sample_age_s * NS_PER_S:", "if age_ns >= self._policy.max_sample_age_s * NS_PER_S:"),
    ("trader_domain/clock.py", "moment_ns = self._clock.now_utc_ns() + estimate.offset_ns - estimate.uncertainty_ns", "moment_ns = self._clock.now_utc_ns() + estimate.offset_ns"),
    ("trader_domain/clock.py", "if abort or self._consecutive_failures >= MAX_CONSECUTIVE_FAILURES:", "if abort:"),
    ("trader_domain/clock.py", "if type(server_time_ms) is not int or server_time_ms <= 0:", "if False:"),
    ("trader_domain/clock.py", "if abs(wall_ns - rtt_ns) > self._allowance_ns(rtt_ns):", "if False:"),
    ("trader_domain/clock.py", "elif abs(best.offset_ns) >= int(alarm_ns * policy.degraded_fraction):", "elif abs(best.offset_ns) > int(alarm_ns * policy.degraded_fraction):"),
    ("trader_domain/clock.py", "if age_ns >= policy.resync_interval_s * NS_PER_S:", "if age_ns > policy.resync_interval_s * NS_PER_S:"),
    ("trader_domain/clock.py", "midpoint_utc_ns = utc_ns - rtt_ns // _HALF", "midpoint_utc_ns = utc_ns"),
    ("trader_domain/outcomes.py", 'return _indeterminate("code:unknown", http_status, code)', 'return ClassifiedOutcome(OutcomeClass.ACCEPTED, "code:unknown", http_status, code)'),
    ("trader_domain/outcomes.py", "    known = _CLASS_BY_CODE.get(code)\n    if known is not None:\n        return ClassifiedOutcome(known, f\"code:{code}\", http_status, code)\n", "    known = None\n"),
    ("trader_domain/outcomes.py", "if text == _SERVICE_UNAVAILABLE_TEXT:", "if True:"),
    ("trader_domain/outcomes.py", "if HTTP_CLIENT_ERROR_FIRST <= http_status <= HTTP_CLIENT_ERROR_LAST:", "if True:"),
    ("trader_domain/outcomes.py", "    if http_status in {HTTP_TOO_MANY_REQUESTS, HTTP_TEAPOT_BAN}:", "    if http_status in {HTTP_TOO_MANY_REQUESTS}:"),
    ("trader_domain/outcomes.py", 'return ClassifiedOutcome(OutcomeClass.RETRYABLE_FAILURE, "transport:connect")', 'return ClassifiedOutcome(OutcomeClass.ACCEPTED, "transport:connect")'),
    ("trader_domain/outcomes.py", "-1130, -1100", "-1129, -1100"),
    ("trader_domain/outcomes.py", "        return _indeterminate(\"input:success_code_without_200\", http_status, exchange_code)", "        return ClassifiedOutcome(OutcomeClass.ACCEPTED, \"x\", http_status, exchange_code)"),
    ("trader_domain/exchange_models.py", "    if isinstance(value, bool | float):", "    if isinstance(value, float):\n        return Decimal(str(value))\n    if isinstance(value, bool):"),
    ("trader_domain/exchange_models.py", "model_config = ConfigDict(frozen=True, extra=\"forbid\", allow_inf_nan=False)", "model_config = ConfigDict(frozen=True, allow_inf_nan=False)"),
    ("trader_domain/exchange_models.py", "model_config = ConfigDict(frozen=True, extra=\"forbid\", allow_inf_nan=False)", "model_config = ConfigDict(extra=\"forbid\", allow_inf_nan=False)"),
    ("trader_domain/exchange_models.py", "            flag is False\n            for flag in (\n                self.enable_withdrawals,", "            not flag\n            for flag in (\n                self.enable_withdrawals,"),
    ("trader_domain/exchange_models.py", "            return fallback\n", "            return next(iter(enum_type))\n"),
    ("trader_domain/exchange_models.py", "if self.executed_quantity > self.original_quantity:", "if False:"),
    ("trader_domain/exchange_models.py", "if len({order.order_id for order in self.normal}) != len(self.normal):", "if False:"),
    ("trader_domain/exchange_models.py", "if not number.is_finite():", "if False:"),
    ("trader_domain/exchange_models.py", "def _non_negative(value: Decimal) -> Decimal:§    if value < 0:", "def _non_negative(value: Decimal) -> Decimal:§    if False:"),
    ("trader_domain/exchange_models.py", "def _positive(value: Decimal) -> Decimal:§    if value <= 0:", "def _positive(value: Decimal) -> Decimal:§    if False:"),
    ("trader_domain/exchange_models.py", "or value != value.upper()", "or False"),
    ("trader_domain/exchange_models.py", "if _DECIMAL_TEXT.fullmatch(text) is None:", "if False:"),
    ("trader/adapters/base/readonly.py", '    "cancel",\n', ""),
    ("trader/adapters/base/readonly.py", '"amend", "replace", "set", "sets",', '"amend", "replace",'),
    ("trader/adapters/base/readonly.py", 'if "__getattr__" in vars(klass) or "__getattribute__" in vars(klass):', "if False:"),
    ("trader/adapters/base/readonly.py", "            raise ValueError(\"a read-only capability cannot list a write name: \" + str(offending))", "            pass"),
    ("trader/adapters/base/readonly.py", 'if self.surface_sha256 != _surface_hash(self.public_names):', "if False:"),
    ("trader/adapters/base/interface.py", '    "api_permissions",\n)', ")"),
]


def run(mutation: tuple[str, str, str]) -> bool:
    """True if the mutation was caught (tests failed)."""
    rel, old, new = mutation
    old = old.replace("§", "\n")
    new = new.replace("§", "\n")
    if WORK.exists():
        shutil.rmtree(WORK)
    shutil.copytree(ROOT / "src", WORK / "src")
    target = WORK / "src" / rel
    text = target.read_text(encoding="utf-8")
    if text.count(old) < 1:
        raise SystemExit(f"mutation did not apply: {rel}: {old[:60]!r}")
    target.write_text(text.replace(old, new, 1), encoding="utf-8", newline="\n")
    env = {**os.environ, "PYTHONPATH": str(WORK / "src")}
    result = subprocess.run(  # noqa: S603
        [PY, "-m", "pytest", "tests/unit/clock", "tests/unit/exchange_core", "-x", "-q", "-p", "no:cacheprovider"],
        cwd=ROOT,
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )
    return result.returncode != 0


def main() -> int:
    survivors = []
    start = int(sys.argv[1]) if len(sys.argv) > 1 else 0
    for index, mutation in enumerate(MUTATIONS):
        if index < start:
            continue
        caught = run(mutation)
        print(f"{index:2d} {'CAUGHT  ' if caught else 'SURVIVED'} {mutation[0]}: {mutation[1][:70]!r}", flush=True)
        if not caught:
            survivors.append(index)
    print("survivors:", survivors)
    return 1 if survivors else 0


if __name__ == "__main__":
    sys.exit(main())
