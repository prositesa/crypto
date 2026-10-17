import json
from pathlib import Path

B = "src/trader/adapters/binance/"
T = "src/trader/adapters/base/transport/"
D = "src/trader_domain/"
V = "src/trader/admin/vault/"
BR = ["tests/unit/binance_read"]
CL = ["tests/unit/clock", "tests/unit/exchange_core"]
CTL = ["tests/unit/ctl"]
TR = ["tests/unit/transport", "tests/contract/transport"]
VA = ["tests/unit/vault"]

M = []
def add(id_, file, old, new, tests, **kw):
    M.append(dict(id=id_, file=file, old=old, new=new, tests=tests, **kw))

add("S01_fraction_literal", B+"adapter.py",
    "                HostKind.FUTURES: WeightBudget(\n                    clock,\n                    limit_per_minute=settings.ip_weight_limit_per_minute,\n                    non_protect_fraction=settings.ip_weight_fraction,",
    "                HostKind.FUTURES: WeightBudget(\n                    clock,\n                    limit_per_minute=settings.ip_weight_limit_per_minute,\n                    non_protect_fraction=0.5,", BR)
add("S02_limit_literal", B+"adapter.py",
    "limit_per_minute=settings.ip_weight_limit_per_minute,", "limit_per_minute=2400,", BR)
add("S03_write_ms_is_read_ms", B+"settings.py", "write_ms=self.write_ms,", "write_ms=self.read_ms,", BR+TR)
add("S05_connect_ms_is_total", B+"settings.py", "connect_ms=self.connect_ms,", "connect_ms=self.total_ms,", BR+TR)
add("S06_clock_policy_ignored", B+"adapter.py",
    "else ClockOffsetEstimator(clock, settings.clock_policy)", "else ClockOffsetEstimator(clock)", BR)
add("S07_send_follow_redirects", T+"httpx2_transport.py",
    "response = await client.send(request, stream=True, follow_redirects=False)",
    "response = await client.send(request, stream=True, follow_redirects=True)", TR)
add("S10_gather_two_failures", "src/trader/sys/preflight/gather.py",
    "MAX_CONSECUTIVE_FAILURES: Final = 2", "MAX_CONSECUTIVE_FAILURES: Final = 3", CTL)
add("S11_cap_inclusive", B+"budget.py",
    "if self._used(now) + weight > cap:", "if self._used(now) + weight >= cap:", BR)
add("S15_foreign_ignores_positions", "src/trader/sys/preflight/checks.py",
    "scoped_positions = [p for p in positions if in_scope(p.symbol)]", "scoped_positions = []", CTL)
add("S16_scope_ignores_algo", "src/trader/sys/preflight/gather.py",
    "        names.update(order.symbol for order in working.algo)\n", "", CTL)
add("S18_adopt_any_interval", B+"adapter.py",
    "                and limit.interval_num == 1\n", "", BR)
add("S20_truncated_body_ok", T+"wire.py",
    "    if declared is not None and received != declared:", "    if False:", TR)
add("S22_trust_env", T+"httpx2_transport.py", "trust_env=False,", "trust_env=True,", TR)
add("S23_hostname_check_off", T+"tls.py", "    context.check_hostname = True\n", "    context.check_hostname = False\n", TR)
add("S24_tls_min_version", T+"tls.py", "context.minimum_version = ssl.TLSVersion.TLSv1_2", "context.minimum_version = ssl.TLSVersion.TLSv1", TR)
add("S25_x509_strict_off", T+"tls.py", "context.verify_flags |= ssl.VERIFY_X509_STRICT | ssl.VERIFY_X509_PARTIAL_CHAIN", "context.verify_flags |= ssl.VERIFY_X509_PARTIAL_CHAIN", TR)
add("S26_eku_filter_off", T+"tls.py",
    "trust is True or (isinstance(trust, set | frozenset) and server_auth in trust)", "True", TR)
add("S27_keylog_not_disabled", T+"tls.py", "    context.keylog_filename = None  # type: ignore[assignment]\n", "", TR)
add("V01_ids_need_not_match", V+"commands.py",
    "    if hmac.compare_digest(first.encode(\"utf-8\"), second.encode(\"utf-8\")):", "    if True:", VA)
add("V02_pem_not_masked", V+"scrub.py", "    if _PRIVATE_PEM.search(text):\n        return REDACTED\n", "", VA)
add("V03_no_tty_check", V+"console.py", "        if stdin is None or not stdin.isatty():", "        if False:", VA)
add("V05_signer_skips_match", V+"keypairs.py",
    "        if public_key_der(key.public_key()) != record.public_key_der():\n            raise KeyMismatchError(\"the stored private key does not belong to the stored record\")\n        return Ed25519Signer(",
    "        return Ed25519Signer(", VA+CTL)
add("S30_http_status_503_text", D+"outcomes.py",
    "        if text == _SERVICE_UNAVAILABLE_TEXT:", "        if text.startswith('service'):", CL+BR)
Path(r"C:\Users\NSDAA\CRYPTO\.cache\review-conf\spec3.json").write_text(json.dumps(M, indent=1), encoding="utf-8")
print(len(M))
