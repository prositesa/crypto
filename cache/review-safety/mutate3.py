"""Reviewer scratch: leak-oriented mutants (repr, logs, prints) on a COPY of the tree. Sequential."""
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
VAULT = ["tests/unit/vault", "-m", "not windows_credman"]

M = [
    ("L1 httpx2 log filter not attached", f"{T}/httpx2_transport.py",
     "logging.getLogger(_HTTPX2_LOGGER).addFilter(self._log_filter)", "pass", TR + BR + CTL),
    ("L2 transport Secret repr leaks", f"{T}/secret.py",
     'return f"Secret({REDACTED})"', "return f\"Secret({self.reveal()})\"", TR + BR + CTL),
    ("L3 HttpRequest repr leaks query", f"{T}/model.py",
     "return f\"HttpRequest({self.describe()} headers=[{','.join(n for n, _ in self.headers)}])\"",
     "return f\"HttpRequest({self.target()} headers={self.headers})\"", TR + BR + CTL),
    ("L4 PreparedRequest repr leaks target", f"{T}/wire.py",
     'return f"PreparedRequest({self.description})"', 'return f"PreparedRequest({self.url} {self.headers})"', TR),
    ("L5 render key line shows api key id", "src/trader/admin/ctl/render.py",
     'f"read key \'{key.label}\' ({key.algorithm}), public-key fingerprint {key.short_fingerprint}"',
     'f"read key \'{key.label}\' ({key.algorithm}), id {key.api_key_id} fp {key.short_fingerprint}"', CTL),
    ("L6 ReadKeyInfo repr shows api key id", "src/trader/admin/ctl/wiring.py",
     "api_key_id: str = field(repr=False)", "api_key_id: str", CTL),
    ("L7 vault Secret repr leaks", "src/trader/admin/vault/secret.py",
     '"""Always ``***``."""\n        return REDACTED\n\n    def __str__', '"""Always ``***``."""\n        return self.reveal().decode("latin-1")\n\n    def __str__', VAULT),
    ("L8 key set-id prints the id", "src/trader/admin/vault/commands.py",
     'f"API key id stored with key pair {label} ({len(api_key_id)} characters). It is not shown."',
     'f"API key id stored with key pair {label}: {api_key_id}"', VAULT + CTL),
    ("L9 KeyRecord shows api_key_id in repr", "src/trader/admin/vault/keypairs.py",
     "api_key_id: str | None = Field(default=None, pattern=API_KEY_ID_PATTERN, repr=False)",
     "api_key_id: str | None = Field(default=None, pattern=API_KEY_ID_PATTERN)", VAULT + CTL),
    ("L10 ReadCredentials repr default", f"{B}/adapter.py",
     'return "ReadCredentials(***)"', 'return f"ReadCredentials({self.signing_key!r}, {self.api_key.reveal()})"', BR + CTL + TR),
    ("L11 HttpResponse repr shows body", f"{T}/model.py",
     'return f"HttpResponse(status={self.status}, body_bytes={len(self.body)})"',
     'return f"HttpResponse(status={self.status}, body={self.body!r})"', TR + BR),
    ("L12 fault text with raw cause message", f"{T}/common.py",
     "self._scrubber.scrub(describe_cause(cause)) if cause is not None else \"\"",
     "str(cause) if cause is not None else \"\"", TR),
    ("L13 masker mask() noop", "src/trader/admin/vault/scrub.py",
     "if needle in text:\n                text = text.replace(needle, REDACTED)", "pass", VAULT + CTL),
    ("L14 Ed25519SigningKey repr leaks", f"{T}/signing.py",
     'return "Ed25519SigningKey(***)"', 'return f"Ed25519SigningKey({self._key.private_bytes_raw().hex()})"', TR + BR + CTL),
]


def run(name, rel, old, new, tests):
    f = COPY / rel
    orig = f.read_text(encoding="utf-8")
    if old not in orig:
        return name, "PATTERN NOT FOUND", ""
    f.write_text(orig.replace(old, new, 1), encoding="utf-8")
    env = dict(os.environ, PYTHONPATH=str(COPY / "src"), PYTHONIOENCODING="utf-8")
    env.pop("PYTHONUTF8", None)
    t0 = time.time()
    try:
        p = subprocess.run(
            [PY, "-m", "pytest", *tests, "-p", "no:cacheprovider", "-q", "-x", "--no-header", "-W", "ignore"],
            cwd=str(COPY), env=env, capture_output=True, encoding="utf-8", errors="replace",
            timeout=900, check=False,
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
