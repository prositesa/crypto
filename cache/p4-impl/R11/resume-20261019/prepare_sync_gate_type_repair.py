"""Prepare cache-only typing candidates; never alter or import product/test files."""

from datetime import datetime, timezone
import difflib
import hashlib
import json
from pathlib import Path


ROOT = Path(r"C:\Users\NSDAA\CRYPTO")
OUT = ROOT / ".cache/p4-impl/R11/resume-20261019"
STAMP = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
EVIDENCE = OUT / f"sync-gate-type-repair-preparation-{STAMP}"
EVIDENCE.mkdir()


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def replace_one(text, before, after):
    count = text.count(before)
    if count != 1:
        raise RuntimeError(f"expected one exact replacement, found {count}: {before!r}")
    return text.replace(before, after)


SPECS = (
    (
        "tests/unit/risk/test_r11_context_v2.py",
        "b18d94cbe658b1de30ade6d626100b4b61f4f59ff9fb79d2c51bf8437e8e4ebf",
        (
            (
                "from trader_domain.guard_wire import encode\n",
                "from trader_domain.guard_wire import CeilingView, GuardFacts, encode\n",
            ),
            (
                "    original_ceiling, original_guard = ceiling, guard\n",
                "    original_ceiling: CeilingView | None = ceiling\n"
                "    original_guard: GuardFacts | None = guard\n",
            ),
        ),
        "Annotate deliberately nullable supplier originals; keep every None/malformed/negative-sequence branch and citation assertion unchanged.",
    ),
    (
        "tests/unit/risk/test_reservation_factory.py",
        "d08e97f6687ab219eeacdba8d738fcbb1f2f240933959301a864741929a7fe30",
        (
            (
                "from typing import Any, Final\n",
                "from typing import Any, Final, cast\n",
            ),
            (
                "    assert approval is not None, answer.verdict.reason_codes\n"
                "    source = case[1].instrument(approval.key)\n",
                "    assert approval is not None, answer.verdict.reason_codes\n"
                "    assert approval.entry_price is not None\n"
                "    source = case[1].instrument(approval.key)\n",
            ),
            (
                "        assert source.quantity_unit is QuantityUnit.CONTRACT_INVERSE\n"
                "        numerator = q * Fraction(source.contract_size) / price\n",
                "        assert source.quantity_unit is QuantityUnit.CONTRACT_INVERSE\n"
                "        assert source.contract_size is not None\n"
                "        numerator = q * Fraction(source.contract_size) / price\n",
            ),
            (
                "    original = _produce(context).original\n"
                "    assert original.direction is PositionDirection.SHORT\n"
                "    expected = _ceil_money(\n",
                "    original = _produce(context).original\n"
                "    assert original.direction is PositionDirection.SHORT\n"
                "    assert approval.entry_price is not None\n"
                "    expected = _ceil_money(\n",
            ),
            (
                "    # ISOLATED stress is min(N*move,N/L), with this genuine fixture's zero closing fee.\n"
                "    price = Fraction(case[0].entry_price)\n",
                "    # ISOLATED stress is min(N*move,N/L), with this genuine fixture's zero closing fee.\n"
                "    assert case[0].entry_price is not None\n"
                "    price = Fraction(case[0].entry_price)\n",
            ),
            (
                '    context, answer = _bundle(_case(unit="linear-contract"))\n'
                "    assert answer.approval is not None\n"
                "    independent_margin = _ceil_money(\n",
                '    context, answer = _bundle(_case(unit="linear-contract"))\n'
                "    assert answer.approval is not None\n"
                "    assert answer.approval.entry_price is not None\n"
                "    independent_margin = _ceil_money(\n",
            ),
            (
                "        reservation_spec_from_context(\n"
                "            bytearray(data),\n",
                "        reservation_spec_from_context(\n"
                "            # Intentional invalid input: cast preserves the runtime bytearray.\n"
                "            cast(bytes, bytearray(data)),\n",
            ),
        ),
        "Assert real positive fixture prerequisites before Fraction; retain the negative bytearray test via static-only cast with runtime value unchanged.",
    ),
)

changes = []
patch_parts = []
for rel, expected, replacements, rationale in SPECS:
    path = ROOT / rel
    before = path.read_bytes()
    if digest(before) != expected:
        raise RuntimeError(f"source pin changed before cache-only preparation: {rel}")
    if b"\r" in before:
        raise RuntimeError(f"unexpected newline form: {rel}")
    text = before.decode("utf-8")
    for old, new in replacements:
        text = replace_one(text, old, new)
    after = text.encode("utf-8")
    leaf = Path(rel).name
    original = EVIDENCE / f"original-{leaf}"
    candidate = EVIDENCE / f"candidate-{leaf}"
    original.write_bytes(before)
    candidate.write_bytes(after)
    patch_parts.extend(difflib.unified_diff(
        before.decode("utf-8").splitlines(keepends=True),
        text.splitlines(keepends=True),
        fromfile=f"a/{rel}", tofile=f"b/{rel}",
    ))
    changes.append({
        "path": rel,
        "beforeSha256": digest(before), "afterSha256": digest(after),
        "beforeBytes": len(before), "afterBytes": len(after),
        "original": original.relative_to(ROOT).as_posix(),
        "candidate": candidate.relative_to(ROOT).as_posix(),
        "replacementCount": len(replacements), "rationale": rationale,
    })

patch = "".join(patch_parts).encode("utf-8")
patch_path = OUT / "sync-gate-type-repair.patch"
json_path = OUT / "sync-gate-type-repair.json"
preserved = []
for prior in (patch_path, json_path):
    if prior.exists():
        raw = prior.read_bytes()
        saved = EVIDENCE / f"previous-{prior.name}"
        saved.write_bytes(raw)
        preserved.append({"path": saved.relative_to(ROOT).as_posix(), "sha256": digest(raw)})

report = {
    "status": "CACHE_ONLY_NOT_APPLIED_NO_CHECKS_RUN",
    "utc": STAMP,
    "claim": "c6e2b6d7",
    "sourceEdits": 0, "productImports": 0, "checksRun": 0,
    "requiresBeforeApply": "Normal SYNC exit0 and root source adoption; reread both originals and compare beforeSha256.",
    "patch": {"path": patch_path.relative_to(ROOT).as_posix(), "sha256": digest(patch), "bytes": len(patch)},
    "changes": changes,
    "preservedEarlierCandidates": preserved,
    "logic": "Original test conditions and assertions remain. New assertions explicitly narrow existing successful fixture prerequisites; cast does no conversion and leaves the intended invalid runtime bytearray intact.",
}

# Re-read source pins before publishing the proposal, without importing or executing them.
for change in changes:
    if digest((ROOT / change["path"]).read_bytes()) != change["beforeSha256"]:
        raise RuntimeError(f"source changed during cache-only preparation: {change['path']}")
patch_path.write_bytes(patch)
json_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8", newline="\n")
print(json.dumps({"patch": report["patch"], "report": json_path.relative_to(ROOT).as_posix(), "changes": changes, "sourceEdits": 0, "checksRun": 0}))
