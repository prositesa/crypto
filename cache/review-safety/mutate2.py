"""Reviewer scratch: second batch of safety-relevant mutants on a COPY of the tree."""
import os
import subprocess
import sys
import time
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
    (
        "M21 public adapter keeps spot origin",
        "src/trader/admin/ctl/real_wiring.py",
        'settings = self._settings.model_copy(update={"spot_origin": None, "clock_policy": policy})',
        'settings = self._settings.model_copy(update={"clock_policy": policy})',
        CTL,
    ),
    (
        "M22 scrubber without masker",
        "src/trader/admin/ctl/real_wiring.py",
        "return PatternScrubber(secrets=registered, extra=(self._masker.mask,))",
        "return PatternScrubber(secrets=registered)",
        CTL,
    ),
    (
        "M23 status: api key id not masked",
        "src/trader/admin/ctl/exchange.py",
        "ctx.masker.add(key.api_key_id)",
        "pass",
        CTL,
    ),
    (
        "M24 status: raw adapter, no read-only view",
        "src/trader/admin/ctl/exchange.py",
        "adapter = ReadOnlyAdapterView(wiring.read_adapter(arguments.label))",
        "adapter = wiring.read_adapter(arguments.label)",
        CTL,
    ),
    (
        "M25 header value regex allows CR/LF",
        f"{T}/model.py",
        '_HEADER_VALUE: Final = re.compile(r"^[\\x20-\\x7e\\t]*$")',
        '_HEADER_VALUE: Final = re.compile(r"^[\\x00-\\x7e]*$")',
        TR,
    ),
    (
        "M26 origin: allow @",
        f"{T}/encoding.py",
        'r"[\\s\\\\@?#\\x00-\\x1f\\x7f]"',
        'r"[\\s\\\\?#\\x00-\\x1f\\x7f]"',
        TR,
    ),
    (
        "M27 wire: content-encoding allowed",
        f"{T}/wire.py",
        'if any(item not in ("", _IDENTITY) for item in encodings):',
        "if False:",
        TR,
    ),
    (
        "M28 cause text leaks message",
        f"{T}/common.py",
        'return f"{name}[{number}]" if isinstance(number, int) else name',
        'return f"{name}: {cause}"',
        TR,
    ),
    (
        "M29 vault console: no tty check",
        "src/trader/admin/vault/console.py",
        "if stdin is None or not stdin.isatty():",
        "if stdin is None:",
        VAULT,
    ),
    (
        "M31 tls: min version any",
        f"{T}/tls.py",
        "context.minimum_version = ssl.TLSVersion.TLSv1_2",
        "context.minimum_version = ssl.TLSVersion.MINIMUM_SUPPORTED",
        TR,
    ),
    (
        "M32 tls: keylog not disabled",
        f"{T}/tls.py",
        "context.keylog_filename = None  # type: ignore[assignment]",
        "pass",
        TR,
    ),
    (
        "M34 ratelimit: malformed header ignored silently",
        f"{T}/ratelimit.py",
        "malformed.append(name)\n            continue",
        "continue",
        TR + BR,
    ),
    (
        "M35 budget: 418 does not ban",
        f"{B}/budget.py",
        "self._banned_until = max(self._banned_until or 0, now + seconds * NS_PER_S)",
        "pass",
        BR,
    ),
    (
        "M36 signing: timestamp from local clock fallback",
        f"{T}/signing.py",
        'raise SigningRefusedError(\n                f"exchange clock unavailable ({type(exc).__name__})"\n            ) from None',
        "return int(time.time() * 1000)",
        TR + BR,
    ),
    (
        "M37 secret set: weak value allowed (no min length)",
        "src/trader/admin/vault/commands.py",
        "if len(entered.encode(\"utf-8\")) < MIN_SECRET_BYTES:",
        "if False:",
        VAULT,
    ),
    (
        "M38 stdlib transport: verify off via CERT_NONE",
        f"{T}/tls.py",
        "context.verify_mode = ssl.CERT_REQUIRED",
        "pass",
        TR,
    ),
]


def run(name, rel, old, new, tests):
    f = COPY / rel
    orig = f.read_text(encoding="utf-8")
    if old not in orig:
        return name, "PATTERN NOT FOUND", ""
    mutated = orig.replace(old, new, 1)
    if "time.time()" in mutated and "import time" not in mutated:
        mutated = "import time\n" + mutated
    f.write_text(mutated, encoding="utf-8")
    env = dict(os.environ, PYTHONPATH=str(COPY / "src"))
    env.pop("PYTHONUTF8", None)
    t0 = time.time()
    try:
        p = subprocess.run(
            [PY, "-m", "pytest", *tests, "-p", "no:cacheprovider", "-q", "-x", "--no-header", "-W", "ignore"],
            cwd=str(COPY),
            env=env,
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=900,
            check=False,
        )
        lines = (p.stdout or "").strip().splitlines()
        verdict = "KILLED" if p.returncode != 0 else "SURVIVED"
    finally:
        f.write_text(orig, encoding="utf-8")
    return name, verdict, f"{time.time() - t0:.0f}s " + (lines[-1] if lines else "")


only = set(sys.argv[1:])
for m in M:
    if only and m[0].split()[0] not in only:
        continue
    print(*run(*m), flush=True)
