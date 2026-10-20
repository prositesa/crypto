"""Pin cache-only domain/storage proposal and read-only source dependencies."""

from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path

root = Path(r"C:\Users\NSDAA\CRYPTO")
out = root / ".cache/p4-impl/R11/resume-20261019"
name = "paper-config-memory-domain-api-v1"
proposal = out / f"{name}.md"
prior_pins = json.loads((out / "paper-config-fee-ownership-proposal-v2-pins.json").read_text(encoding="utf-8"))
paths = list(prior_pins["sourcePins"])
paths.extend((
    "src/trader/config/registry.py",
    "src/trader/config/vocab.py",
    "src/trader/risk/market_source.py",
    "src/trader_domain/risk_intent.py",
))


def pin(path):
    raw = path.read_bytes()
    return {"path": path.relative_to(root).as_posix(), "bytes": len(raw), "sha256": hashlib.sha256(raw).hexdigest()}


pins = {path: pin(root / path) for path in paths}
for path, expected in prior_pins["sourcePins"].items():
    if pins[path]["sha256"] != expected["sha256"]:
        raise RuntimeError(f"read-only dependency differs from proposal v2: {path}")

report = {
    "status": "CACHE_ONLY_UNADOPTED_DOMAIN_MEMORY_API_NOT_IMPLEMENTED",
    "utc": datetime.now(timezone.utc).isoformat(),
    "proposal": pin(proposal),
    "refines": pin(out / "paper-config-fee-ownership-proposal-v2.md"),
    "adoptedDesignOnly": pin(out / "source-read-contract.md"),
    "sourcePins": pins,
    "sourceReviewScope": "Actual DTO/registry/clock/signing definitions and every extant memory/virtual/clock/market root/book construction site; not complete product acceptance or a functional verification run.",
    "rootFields": ["head", "books", "receipts", "contexts", "records", "clock", "market"],
    "bookFields": ["revision", "states", "ledger", "cash_holds", "virtual"],
    "publicLookup": "Owned genesis plus actual native loader registration carried in the same root child; pending/generic genesis alone returns None.",
    "finalConstruction": "Predetached private/public heavy payloads off-lock; pinned no-post-init tiny final scalar/activation/config/book/root shells and native book map bounded by four actual RiskBook members.",
    "registration": "Companion native proposal must retain actual completed loader identity and original input/result association; no boolean or donated public DTO authority.",
    "feeBridge": "UNAVAILABLE",
    "reload": "UNSUPPORTED_NO_REOPEN",
    "productImports": 0,
    "sourceEdits": 0,
    "testEdits": 0,
    "functionalTests": 0,
    "adopted": False,
}
target = out / f"{name}-pins.json"
if target.exists():
    raw = target.read_bytes()
    saved = target.with_name(target.stem + "-previous-" + hashlib.sha256(raw).hexdigest()[:12] + target.suffix)
    if saved.exists() and saved.read_bytes() != raw:
        raise RuntimeError("earlier pins recovery path has different bytes")
    saved.write_bytes(raw)
target.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8", newline="\n")
print(json.dumps({"proposal": report["proposal"], "pins": pin(target), "sourcePins": len(pins), "sourceEdits": 0, "functionalTests": 0}))
