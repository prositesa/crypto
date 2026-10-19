"""Record finite source-read compatibility refinements without replacing accepted API history."""
from datetime import UTC, datetime
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
HERE = Path(__file__).resolve().parent
adopt = json.loads((HERE / "quality-publication-root-adoption.json").read_bytes())
assert adopt["decision"] == "ADOPT_ACTUAL_LEGACY_STRUCTURAL_QUALITY_BATCH_ONLY"
for name, digest in adopt["old7_test_modules_frozen_before_code"].items():
    assert hashlib.sha256((ROOT / name).read_bytes()).hexdigest() == digest, name
for name, digest in (
    ("quality-publication-api.json", "21388cc3401e94d8fda029c4e30a2ee8e5971cec14567a49334a409d20a5e630"),
    ("quality-publication-api.md", "bd2b6d1ad0a8df2d5f0174d0647784bbfdc271f89a3a91126083835dd26276d5"),
):
    assert hashlib.sha256((HERE / name).read_bytes()).hexdigest() == digest, name
result = {
    "utc": datetime.now(UTC).isoformat(),
    "decision": "ADOPT_FINITE_PRERUNTIME_COMPATIBILITY_REFINEMENTS",
    "base_adoption_sha256": hashlib.sha256((HERE / "quality-publication-root-adoption.json").read_bytes()).hexdigest(),
    "base_api_unchanged": True,
    "cause": "Actual unchanged preexisting test/source reads before any runtime exposed two compatibility conflicts; preserve original old test contracts and private provenance separation.",
    "overrides_and_precisions": [
        {
            "id": "COMPAT-VIEW",
            "evidence": "tests/unit/marketdata/test_view.py:64-66 asserts MarketViewImpl public methods EXACTLY symbol/symbols/book/verdict/global_verdict",
            "change": "REMOVE proposed MarketViewImpl.capture_quality_pass facade. Keep only actual MarketStateStore.capture_quality_pass. Existing MarketViewImpl and MarketView Protocol public surface unchanged; no new facade is needed in this slice.",
            "new_test_adjustment": "Read actual store capture beside ordinary view.verdict/global_verdict fallback; no new view.capture call.",
        },
        {
            "id": "COMPAT-RESULT-IDENTITY",
            "evidence": "tests/unit/marketdata/test_publisher.py:436-442 requires stored symbol IS result.verdicts[BTC] and stored global IS result.global_verdict",
            "change": "Add PRIVATE MarketStateStore._published_quality_values()->tuple[Mapping[str,SymbolVerdict],GlobalVerdict]. Capture ONE _quality pointer and return its legacy graph references, requiring actual global present. Publisher uses those exact legacy values immediately after successful writer.publish for PassResult and unchanged-value change tracking. Never expose/alias private provenance graph.",
            "writer_status": "writer.publish retains existing QualityPublicationStatus return and one prebuilt-shell swap; no placeholder or later private provenance update.",
        },
        {
            "id": "STRICT-ORIGINAL-RECORD",
            "evidence": "Initial source4f1e92f7 checked scalar shapes only after JSON reconstruction; finiteAPI already requires original types before normalization",
            "change": "Explicit exact native checks on all declared ContractRecord fields precede ContractRecord.model_validate(dict(raw),strict=True). No JSON/serialization roundtrip. Preserve exact Decimal.as_tuple representation and reject erased defaults/extras/type coercion before public validation can repair them.",
            "new_test_adjustment": "Copy-time reentrancy injection delegates actual public model_validate, not unused model_dump/model_dump_json.",
        },
        {
            "id": "FAILURE-CONTROLS",
            "change": "A publication validation/copy exception installs no candidate and does not undo an actual reentrant control action. If copy reenters invalidation and then raises, the current invalidated state remains; do not restore older associated provenance.",
        },
    ],
    "source_read_fixture_corrections_only": [
        "Listing is a Pydantic ExchangeModel, not a dataclass; use actual valid Listing construction/model_copy for add/remove/ABA test setup, not dataclasses.replace.",
        "Actual stale admission makes even SETTLING rows LISTING_UNKNOWN, matching old test_publisher1085-1097; do not invent EXCLUDED precedence in that case.",
        "Initial Decimal representation expression must genuinely alter coefficient/exponent; use explicit valid exact-value Decimal and preserve tuple through copy.",
    ],
    "scope_unchanged": "Exact same3source+NEWtest claim4ac; old7tests/clockplan/StageA/cash/session/protocols untouched. Strict structural legacy batch only, original M0/laterU distinct, judgmentUTCNone, no new quality time convention/sourceowner/ENTRY.",
    "runtime_status": "NO quality-publication runtime has been run; all findings are source/test-read corrections, not executed REDs. Actual static findings are retained separately by authors.",
    "proof_scope": "Root direct actual-source and old test read. Independent source/test review and first actual runtime/frozen external pins still required.",
    "old7_test_pins_unchanged": adopt["old7_test_modules_frozen_before_code"],
    "source_owner_or_entry_authority": False,
    "phase_acceptance": False,
}
target = HERE / "quality-publication-compatibility-amendment.json"
with target.open("x", encoding="utf-8", newline="\n") as stream:
    json.dump(result, stream, indent=2)
    stream.write("\n")
print(json.dumps({"path": str(target), "sha256": hashlib.sha256(target.read_bytes()).hexdigest()}))
