"""Throwaway independent mutation spot-check by the verify engineer.

Copies src/, tests/ and the config files to .cache/verify/mut/, applies ONE text mutation at a time
to the copy (never to the real tree), runs the named tests there with PYTHONPATH pointing at the
copy's src, and reports KILLED (tests failed) or SURVIVED (tests still pass). Run from the root:
    .venv/Scripts/python.exe .cache/verify/mutate_verify.py [id ...]
"""

import os
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
WORK = ROOT / ".cache" / "verify" / "mut"
PY = ROOT / ".venv" / "Scripts" / "python.exe"
FILES = ("pyproject.toml", "bootstrap.example.toml")
DIRS = ("src", "tests", "scripts", "tools", "config", "docs", "deps")


@dataclass(frozen=True)
class Mutant:
    ident: str
    why: str
    path: str
    old: str
    new: str
    tests: tuple[str, ...]


MUTANTS = (
    Mutant(
        "M01-method-post",
        "a POST method becomes buildable (live lock)",
        "src/trader/adapters/base/transport/model.py",
        '    GET = "GET"\n',
        '    GET = "GET"\n    POST = "POST"\n',
        ("tests/unit/transport", "tests/contract/transport"),
    ),
    Mutant(
        "M02-secret-str",
        "Secret.__str__ shows the value",
        "src/trader/adapters/base/transport/secret.py",
        '    def __str__(self) -> str:\n        """``***``."""\n        return REDACTED',
        '    def __str__(self) -> str:\n        """``***``."""\n        return self.reveal()',
        ("tests/unit/transport", "tests/contract/transport"),
    ),
    Mutant(
        "M03-follow-redirects",
        "httpx2 follows redirects",
        "src/trader/adapters/base/transport/httpx2_transport.py",
        "client.send(request, stream=True, follow_redirects=False)",
        "client.send(request, stream=True, follow_redirects=True)",
        ("tests/contract/transport",),
    ),
    Mutant(
        "M04-open-orders-one-store",
        "open_orders skips the algo store",
        "src/trader/adapters/binance/adapter.py",
        "        algo_payload = await self._get(WORKING_ALGO_ORDERS, params)\n",
        "        algo_payload: object = []\n",
        ("tests/unit/binance_read", "tests/unit/ctl"),
    ),
    Mutant(
        "M05-signed-payload-order",
        "timestamp before recvWindow in the signed payload",
        "src/trader/adapters/base/transport/signing.py",
        "        revealed += [\n"
        "            (RECV_WINDOW_PARAM, str(self._recv_window_ms)),\n"
        "            (TIMESTAMP_PARAM, str(timestamp_ms)),\n"
        "        ]",
        "        revealed += [\n"
        "            (TIMESTAMP_PARAM, str(timestamp_ms)),\n"
        "            (RECV_WINDOW_PARAM, str(self._recv_window_ms)),\n"
        "        ]",
        ("tests/unit/transport", "tests/unit/ctl/test_integration_binance.py"),
    ),
    Mutant(
        "M06-extra-endpoint",
        "a write path appears in the endpoint table",
        "src/trader/adapters/binance/endpoints.py",
        'MULTI_ASSETS_MODE: Final = _endpoint(',
        'ORDER_PLACE: Final = _endpoint("order", "/fapi/v1/order", signed=True, weight=1,'
        ' source="x", evidence=EvidenceTag.VERIFIED)\n'
        'MULTI_ASSETS_MODE: Final = _endpoint(',
        ("tests/unit/binance_read/test_scope_law.py", "tests/unit/binance_read/test_adapter_behaviour.py"),
    ),
    Mutant(
        "M07-origin-allowlist",
        "the origin allow-list is not checked",
        "src/trader/adapters/base/transport/wire.py",
        "    if request.origin not in settings.allowed_origins:",
        "    if False:",
        ("tests/unit/transport", "tests/contract/transport"),
    ),
    Mutant(
        "M08-masker-identity",
        "the output masker lets everything through",
        "src/trader/admin/vault/scrub.py",
        '        """Return ``text`` with every registered rendering replaced by ``***``."""\n',
        '        """Return ``text`` with every registered rendering replaced by ``***``."""\n'
        "        return text\n",
        ("tests/unit/vault", "tests/unit/ctl"),
    ),
    Mutant(
        "M09-timestamp-not-lowered",
        "the signing timestamp is not lowered by the uncertainty",
        "src/trader_domain/clock.py",
        "moment_ns = self._clock.now_utc_ns() + estimate.offset_ns - estimate.uncertainty_ns",
        "moment_ns = self._clock.now_utc_ns() + estimate.offset_ns",
        ("tests/unit/clock", "tests/unit/binance_read", "tests/contract/transport"),
    ),
    Mutant(
        "M10-exit-code-ignores-fail",
        "a failed check exits 0",
        "src/trader/admin/ctl/exit_codes.py",
        "    if report.failed:\n        return EXIT_CHECK_FAILED",
        "    if False:\n        return EXIT_CHECK_FAILED",
        ("tests/unit/ctl",),
    ),
    Mutant(
        "M11-missing-flag-is-off",
        "a withdrawal flag the exchange did not report counts as off",
        "src/trader_domain/exchange_models.py",
        "        return all(\n            flag is False\n            for flag in (\n"
        "                self.enable_withdrawals,",
        "        return all(\n            not flag\n            for flag in (\n"
        "                self.enable_withdrawals,",
        ("tests/unit/exchange_core", "tests/unit/ctl", "tests/unit/binance_read"),
    ),
    Mutant(
        "M12-teapot-not-a-ban",
        "HTTP 418 is no longer 'stop everything'",
        "src/trader_domain/outcomes.py",
        "        return self.http_status == HTTP_TEAPOT_BAN\n",
        "        return False\n",
        ("tests/unit/exchange_core", "tests/unit/binance_read"),
    ),
    Mutant(
        "M13-ban-one-host-only",
        "a 418 on one host does not ban the other host",
        "src/trader/adapters/binance/client.py",
        "                        other.ban(retry_after)\n",
        "                        pass\n",
        ("tests/unit/binance_read",),
    ),
)


def prepare() -> None:
    if WORK.exists():
        shutil.rmtree(WORK)
    WORK.mkdir(parents=True)
    ignore = shutil.ignore_patterns("__pycache__", "*.pyc", ".cache")
    for name in DIRS:
        if (ROOT / name).is_dir():
            shutil.copytree(ROOT / name, WORK / name, ignore=ignore)
    for name in FILES:
        if (ROOT / name).is_file():
            shutil.copy2(ROOT / name, WORK / name)


def run(mutant: Mutant) -> str:
    target = WORK / mutant.path
    original = target.read_text(encoding="utf-8")
    if mutant.old not in original:
        return "NOT-APPLIED (text not found)"
    target.write_text(original.replace(mutant.old, mutant.new, 1), encoding="utf-8")
    env = {**os.environ, "PYTHONPATH": str(WORK / "src") + os.pathsep + str(WORK)}
    env.pop("PYTHONUTF8", None)
    try:
        done = subprocess.run(
            [str(PY), "-m", "pytest", *mutant.tests, "-p", "no:cacheprovider", "-q", "-x",
             "--no-header", "-o", "addopts=-ra --strict-markers --strict-config"
             " --import-mode=importlib -m 'not probes and not soak'"],
            cwd=WORK, env=env, capture_output=True, text=True, encoding="utf-8", timeout=900,
            check=False,
        )
    finally:
        target.write_text(original, encoding="utf-8")
    tail = done.stdout.strip().splitlines()[-1] if done.stdout.strip() else "(no output)"
    verdict = "KILLED" if done.returncode != 0 else "SURVIVED"
    failing = [ln for ln in done.stdout.splitlines() if ln.startswith("FAILED")][:1]
    return f"{verdict}  [{tail}] {failing[0][:110] if failing else ''}"


def main() -> None:
    wanted = set(sys.argv[1:])
    prepare()
    for mutant in MUTANTS:
        if wanted and mutant.ident not in wanted:
            continue
        print(f"{mutant.ident}: {mutant.why}\n    -> {run(mutant)}", flush=True)


if __name__ == "__main__":
    main()
