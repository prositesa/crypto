"""Reviewer scratch: safety-relevant mutants on a COPY of the tree (.cache/review-safety/mut)."""
import os, subprocess, sys, shutil, time
from pathlib import Path

ROOT = Path(r"C:\Users\NSDAA\CRYPTO")
COPY = ROOT / ".cache" / "review-safety" / "mut"
PY = str(ROOT / ".venv" / "Scripts" / "python.exe")
T = "src/trader/adapters/base/transport"
B = "src/trader/adapters/binance"

TR = ["tests/unit/transport", "tests/contract/transport"]
CTL = ["tests/unit/ctl"]
BR = ["tests/unit/binance_read"]
EXC = ["tests/unit/exchange_core"]
VAULT = ["tests/unit/vault", "-m", "not windows_credman"]

M = [
 ("M1 skip origin allow-list", f"{T}/wire.py", "if request.origin not in settings.allowed_origins:", "if False:", TR),
 ("M2 httpx2 trust_env=True", f"{T}/httpx2_transport.py", "trust_env=False,", "trust_env=True,", TR),
 ("M3 httpx2 follow redirects (send)", f"{T}/httpx2_transport.py", "response = await client.send(request, stream=True, follow_redirects=False)", "response = await client.send(request, stream=True, follow_redirects=True)", TR),
 ("M4 tls check_hostname off", f"{T}/tls.py", "context.check_hostname = True", "context.check_hostname = False", TR),
 ("M5 signer: drop key-header preset refusal", f"{T}/signing.py", 'if any(name.lower() == API_KEY_HEADER.lower() for name, _ in request.headers):', 'if False:', TR),
 ("M6 client: no cross-host ban", f"{B}/client.py", "other.ban(retry_after)", "pass", BR + CTL),
 ("M7 withdrawal: None counts as off", "src/trader/sys/preflight/checks.py", "if unsaid or not restrictions.withdrawal_disabled:", "if False:", CTL),
 ("M8 trading scope: None counts as off", "src/trader/sys/preflight/checks.py", "if unsaid or not restrictions.trading_scope_clean:", "if False:", CTL),
 ("M9 withdrawal_disabled: not-True", "src/trader_domain/exchange_models.py", "flag is False\n            for flag in (\n                self.enable_withdrawals,", "flag is not True\n            for flag in (\n                self.enable_withdrawals,", EXC + CTL),
 ("M10 gather: AUTH no longer halts", "src/trader/sys/preflight/gather.py", "HALTING_CLASSES: Final = frozenset({OutcomeClass.AUTH_OR_CLOCK, OutcomeClass.RATE_LIMITED})", "HALTING_CLASSES: Final = frozenset({OutcomeClass.RATE_LIMITED})", CTL),
 ("M11 client: always refund on fault", f"{B}/client.py", "if not fault.request_may_have_been_sent:\n                budget.refund(ticket)", "budget.refund(ticket)", BR),
 ("M12 render: control chars pass", "src/trader/admin/ctl/render.py", "printable = \"\".join(char if char.isprintable() else _REPLACEMENT for char in text)", "printable = text", CTL),
 ("M13 json: floats", f"{B}/parsing.py", "parse_float=Decimal,", "parse_float=float,", BR + EXC + CTL),
 ("M14 exit code: UNKNOWN passes", "src/trader/admin/ctl/exit_codes.py", "if report.unknown or not report.passed:", "if not report.passed and False:", CTL),
 ("M15 transport scrub: signature regex off", f"{T}/scrub.py", 'result = _SIGNATURE.sub(_GROUP_ONE, result)', 'pass', TR),
 ("M16 stdlib: rescrub passthrough", f"{T}/common.py", "self._scrubber.scrub(fault.description),", "fault.description,", TR),
 ("M17 vault: key delete w/o confirm", "src/trader/admin/vault/commands.py", "ctx.keys.delete(label)", "ctx.keys.delete(label)", VAULT),  # control (no-op)
 ("M18 secret list shows key_ entries", "src/trader/admin/vault/commands.py", "names = tuple(name for name in ctx.vault.names() if not name.startswith(KEY_ENTRY_PREFIX))", "names = tuple(ctx.vault.names())", VAULT),
 ("M19 clock refused no invalidate", f"{B}/client.py", "self._on_clock_refused()", "pass", BR + CTL),
 ("M20 read outcome: 403 trusted", "src/trader_domain/outcomes.py", "def _code_outcome(http_status: int, code: int) -> ClassifiedOutcome:", "def _code_outcome(http_status: int, code: int) -> ClassifiedOutcome:\n    if http_status == 403:\n        return ClassifiedOutcome(OutcomeClass.ACCEPTED, 'x', http_status, code)", EXC + BR),
]

def run(name, rel, old, new, tests):
    f = COPY / rel
    orig = f.read_text(encoding="utf-8")
    if old not in orig:
        return name, "PATTERN NOT FOUND", ""
    f.write_text(orig.replace(old, new, 1), encoding="utf-8")
    env = dict(os.environ, PYTHONPATH=str(COPY / "src"))
    env.pop("PYTHONUTF8", None)
    t0 = time.time()
    try:
        p = subprocess.run([PY, "-m", "pytest", *tests, "-p", "no:cacheprovider", "-q", "-x", "--no-header", "-W", "ignore"],
                           cwd=str(COPY), env=env, capture_output=True, text=True, encoding="utf-8", timeout=900)
        out = (p.stdout or "")[-400:]
        verdict = "KILLED" if p.returncode != 0 else "SURVIVED"
    finally:
        f.write_text(orig, encoding="utf-8")
    return name, verdict, f"{time.time()-t0:.0f}s " + out.strip().splitlines()[-1] if out.strip() else ""

only = set(sys.argv[1:])
for m in M:
    if only and m[0].split()[0] not in only: continue
    print(*run(*m), flush=True)
