"""Pin text-only cache app candidates; never import or change product modules."""

from pathlib import Path
import ast
import difflib
import hashlib
import json


ROOT = Path(__file__).resolve().parents[5]
CACHE = Path(__file__).resolve().parent
CANDIDATES = CACHE / "app-candidates-v7"
PINS = {
    "src/trader/risk/paper_config.py": "861667cff9bb44c36bdfec56f1039972f95d7879520dc84589634c066636d911",
    "src/trader/risk/memory_store.py": "b001d96ca300ddda7427346b4326857bbc137c165a45bcc0f4e9d3ada357e34a",
    "src/trader/admin/ctl/virtual_account.py": "62508d11af72d04ef171a96eb9702122a0a6bb49b01b719d670bdcf0191ca84a",
}
receipt = {
    "status": "CACHE_ONLY_UNADOPTED_NOT_RUNTIME_TESTED",
    "owner": "/root/r11_next_review",
    "originals": PINS,
    "candidates": {},
    "checks": {"ast_parse": "PASS3", "ruff": "PASS3; only INP001 ignored for nonpackage cache path", "ruff_format": "applied to cache only; final check belongs to root", "mypy": "NOT_RUN: composed future domain interface required", "runtime_imports": "NOT_RUN", "tests": "NOT_RUN"},
    "source_contract": [
        "Current synchronous existing-owner fee_rates returns detached historical FeeRates or None; original activation time retained, no clock/loader/validator refresh.",
        "Only actual ConfigActive/fixed repository owner can bind declared model math; context.evaluation_policy restores V2 outer metadata.",
        "Every novel executable PAPER/SIM increase with actual base virtual IS NOT None requires explicit pair and same-book current owner; model on generic virtualNone fails. Pending/closed/unavailable never fall back to legacy.",
        "Duplicate-first, reductions/rejections and cash rejection do not demand positive model custody. Lost actual base before/during source association skips only this now-unpublishable source candidate, preserving existing final CAS Stale/duplicate outcome and winner. Same-root source validation failure remains InvalidCommit.",
        "Commit wrapper retains ORIGINAL owner check/current operations and ORIGINAL off-lock association operation before callbacks; no injectable hook or public token.",
        "Source matching/copy/codec comparison stays off-lock; final held check uses native field identities and existing core/binding/slot guards only.",
        "Original load fee guard adds fixed 26 selection/origin slots; activation guard adds fixed 37 source/activation/selection/origin slots including original history tuple identities. No history row iteration under final publication lock."
    ],
    "extra_native_path": {
        "path": "src/trader/admin/ctl/virtual_account.py",
        "scope": "Only existing literal guard inventories: neutral fee records, owner fee/currentness method names, app slot/codec imports, domain finite writer/copier dependencies and existing canonical plain_object entry. No loader/finalizer/clock behavior or operation ABI changes."
    },
    "limits": [
        "Final slot loop deliberately does not traverse arbitrary history length. Full history is validated/copied off-lock; private row mutation without history tuple replacement during the final window is outside this fee-only source proof. No public read exposes the original private graph.",
        "No native collector, final temporal/69/18P admission, source-tier accuracy, persistence, dispatch/recheck or full R11 completion claimed.",
        "Earlier cache v1-v6 and failing static outputs remain historical drafts; v6 closes peer's foreign association type/attribute lock concern, v7 preserves original concurrent-root Stale semantics and documents public preflight unavailability."
    ]
}
patch = []
for name, digest in PINS.items():
    before = (ROOT / name).read_bytes()
    if hashlib.sha256(before).hexdigest() != digest:
        raise ValueError(f"held original source changed: {name}")
    relative = Path(name).relative_to("src")
    after_path = CANDIDATES / relative
    after = after_path.read_bytes()
    ast.parse(after.decode("utf-8"))
    receipt["candidates"][str(relative).replace("\\", "/")] = hashlib.sha256(after).hexdigest()
    original_path = CACHE / "app-originals" / name
    original_path.parent.mkdir(parents=True, exist_ok=True)
    if original_path.exists() and original_path.read_bytes() != before:
        raise ValueError("an original recovery preimage already differs")
    if not original_path.exists():
        original_path.write_bytes(before)
    patch.extend(difflib.unified_diff(before.decode("utf-8").splitlines(), after.decode("utf-8").splitlines(), fromfile=name, tofile=name, lineterm=""))
(CACHE / "app-candidates-v7.patch").write_text("\n".join(patch) + "\n", encoding="utf-8")
(CACHE / "app-candidates-freeze-v7.json").write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
print(json.dumps(receipt, indent=2))
