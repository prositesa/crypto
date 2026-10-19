"""Adopt the reviewed bounded producer API and claim exact files in SAME HANDOFF."""
from datetime import UTC, datetime
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
HERE = Path(__file__).resolve().parent
sha = lambda raw: hashlib.sha256(raw).hexdigest()
proposal_path = HERE / "stage-a-originals-api.json"
proposal_bytes = proposal_path.read_bytes()
assert sha(proposal_bytes) == "95bbdd6624bde35163013f22c7f30c1de1d1fbca277753fa53a76c64970fa47e"
proposal = json.loads(proposal_bytes)
for name, expected in proposal["source_pins"].items():
    assert sha((ROOT / name).read_bytes()) == expected
peer_path = HERE / "stage-a-originals-independent-review.json"
assert sha(peer_path.read_bytes()) == "ccf7ca2378a35d9ff9555b511f9f1ada65ee296a312412c191e18f1c88058bd6"
for name in ("src/trader/risk/stage_a.py", "tests/unit/risk/test_stage_a.py"):
    assert not (ROOT / name).exists(), "new claimed file already exists; preserve before proceeding"
adoption = {
    "utc": datetime.now(UTC).isoformat(), "same_claim": "win-naji/main/Codex session01a15413",
    "proposal_sha256": sha(proposal_bytes), "independent_review_sha256": sha(peer_path.read_bytes()),
    "root_complete_original_and_revision_delta_read": True, "all10_source_pins_exact": True,
    "api": proposal["concrete_api_PROPOSED"],
    "decisions": [
        "Implement only actual originals-to-full-stored-derived arithmetic association in NEW app module; existing replay/stats/clock/economics/bytes unchanged.",
        "All required immutable DTO fields exactly as reviewed; public factory alone executes actual anchored replay/derive/fullcomparison. Direct DTO data is untrusted and cannot grant consumer/source/entry authority.",
        "Strict ORIGINAL complete declared fields/scalar types and native EWMA validated before any defaults/from_values reconstruction; deep detached Candle/completeness/key/method/clock/tuple graphs.",
        "Fresh same-evaluation path: actual timeframe==context intent timeframe, None unsupported, actual BarClock.exchange_now_ms==context input now//1000000. Every mapped Candle matches key.symbol and decision timeframe, including unused rows.",
        "Preserve complete mapping missing/empty/unused content and actual iteration order; preserve bar tuple order/negative-quality originals. Never sort/repair bars or fake completeness.",
        "Require actual method==stored policy method==stored full derived method; run real public derive_inputs ONCE and compare ALL typed fields/mappings with numeric Decimal equality, not hashes/representation-only equality/generic float serialization.",
        "Future actual owner uses conservative upper uncertainty ceiling FROM THE START. First API only retains supplied actual BarClock; no bracket argument, clock/source authentication or retroactive rewrite.",
        "Positive tests must derive genuine full statistics then honest evaluate/verify/V2 record with actual three external anchors; do not fabricate DerivedInputs or lower current method/economic limits to force approval.",
    ],
    "ownership_after_claim_commit_and_sync_only": {
        "router_tests": "NEW src/trader/risk/stage_a.py ONLY",
        "recorder_review": "NEW tests/unit/risk/test_stage_a.py ONLY",
        "venues_review": "Read/cache independent review only",
        "root": "Integration/readback/docs/SAME existing memory/Git/sync/check helpers",
    },
    "frozen": "All existing clock and9cash/memory source/test paths; no other tracked source/test change",
    "limits": "Preparatory arithmetic association only; actual consuming owner/hooks/StageA clock lineage/complete temporal clauses/18conditionalpreludes/engine/recheck/lifecycle/durability/fullR11 remain unfinished",
}
output = HERE / "stage-a-originals-root-adoption.json"
with output.open("x", encoding="utf-8", newline="\n") as stream:
    json.dump(adoption, stream, indent=2); stream.write("\n")
hf = ROOT / "docs/HANDOFF.md"
before = hf.read_bytes()
newline = "\r\n" if b"\r\n" in before else "\n"
text = before.decode("utf-8").replace("\r\n", "\n")
header = "## Now (2026-10-19; Codex laptop sequential continuation; earlier context preserved below)\n\n"
note = f"""- CLAIM ~22:09UTC, SAME win-naji/main/Codex session01a15413, SAME R11 task.
  Clock checkpoint036dffac selective publication54/54 EXACT, main036dffac/
  sync-state75fe3e53, actual SAME2Claude notes included; no wholecache assertion.
  Final clock peer1643151d/09eff602 also reads current source-freezeb4f64 (all57
  qualified old functions); previous234128/71c92 pair preserved byte-exact.

  Source-owner design updated IN PLACE to revision4, JSON7c00b436/MDdf0bd9f0,
  rootadoption source-owner-clock-root-adoption.json. Full amendment393af978 and
  independent431200c4 design review read; ALL12pins exact before update. Exact
  v3 original JSON9625d48d/MDb3786af4 preserved and54file publication-proved.
  Adopted current U+offset/trusted final mono-UTC-mono, full joint temporal/
  StageA/18conditional operations, actual small immutable post-read evidence
  BEFORE one swap under SAME source/repository lock. No source-owner/compiler/
  clockusable implementation or partial-profile ENTRY permission follows.

  Root ADOPTS StageA API95bbdd66 after full6ce+delta read, all10sourcepins exact,
  independentccf7ca23/8a0eba21 closed. Rootadoption{sha(output.read_bytes())[:12]}.
  Exact next source claim AFTER THIS COMMIT+SYNC: router_tests owns ONLY NEW
  src/trader/risk/stage_a.py; recorder_review ONLY NEW tests/unit/risk/test_stage_a.py.
  venues_review read/cache independent; root integration/docs/SAME memory/Git/sync.
  All existing clock and9cash source/test paths FROZEN. No replay/stats/clock/
  method/economic-limit/old-wire/test edits. Public factory strictly owns actual
  series/Candles/completeness/full decision mapping/timeframe/BarClock/method,
  validates actual3anchors, rederives once and compares COMPLETE typed stored
  derived+policy method (numeric Decimal equality, no hash-only proof).
  Same-evaluation TF/context-now and every mapped symbol/decisionTF binding are
  explicit. Preserve missing/empty/unused rows, supplied bar order and actual
  negative-quality flags. Direct DTO is untrusted. No supplied Derived bypass.
  Genuine positive uses real derive/evaluate/verify/V2; no lower method/limits.
  First association retains actual BarClock only; trusted future owner must
  consume ceil(upper bracket uncertainty) FROM START, not retrofit old outputs.
  This standalone module will be preparatory math, NOT actual owner provenance
  or R11 completion. Actual source hooks/complete compiler/engine/recheck/
  lifecycle/durability/fullgate+mutations remain unfinished; count-version debt
  unchanged. User continuousuntilcap instruction active; no routine permission.

"""
assert text.count(header) == 1
text = text.replace(header, header + note, 1)
old = "NEXT finiteStageA-originals/full-derived binding+sourceclockamendment393 review before newexactclaim; clockfilesfrozen."
new = "CLAIM nextStageA API95bbdd66/rootadopt" + sha(output.read_bytes())[:12] + ": router ONLYNEWstage_a.py, recorder ONLYNEWtest_stage_a.py AFTERclaimsync; venuesread/cache; oldclock+9cashfilesFROZEN. Sourceownerdesignv4 adoptedonly/notimplemented."
assert text.count(old) == 1
text = text.replace(old, new, 1)
assert hf.read_bytes() == before
hf.write_bytes(text.replace("\n", newline).encode("utf-8"))
print(json.dumps({"adoption": str(output), "sha256": sha(output.read_bytes()),
                  "handoff_updated": True, "source_test_files_created": 0}))
