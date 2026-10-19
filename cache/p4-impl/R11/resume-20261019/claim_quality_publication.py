"""Claim concrete legacy quality provenance in the SAME work board before source edits."""
from datetime import UTC, datetime
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
HERE = Path(__file__).resolve().parent
pub = json.loads((HERE / "clock-plan-eab63569-publication.json").read_bytes())
assert pub["allExact"] and len(pub["objects"]) == 64
assert pub["referenceHeads"]["main"] == "eab63569cb5d7b55b43220f0ac984fcac67e7c6c"
proposal = json.loads((HERE / "actual-source-owner-collector-api.json").read_bytes())
for name, pin in proposal["source_pins"].items():
    b = (ROOT / name).read_bytes()
    assert len(b) == pin["bytes"] and hashlib.sha256(b).hexdigest() == pin["sha256"], name
for name in ("src/trader_domain/quality_publication.py", "tests/unit/marketdata/test_quality_publication.py"):
    assert not (ROOT / name).exists(), name
path = ROOT / "docs/HANDOFF.md"
before = path.read_bytes()
text = before.decode("utf-8")
newline = "\r\n" if "\r\n" in text else "\n"
plain = text.replace("\r\n", "\n")
header = "## Now (2026-10-19; Codex laptop sequential continuation; earlier context preserved below)\n\n"
note = f"""- CLAIM {datetime.now(UTC).isoformat()}, SAME win-naji/main/Codex session01a15413.
  SAME R11 ACTIVE. Clockplan checkpoint eab63569 selective64/64 EXACT at main
  eab63569/sync-state ed2ac323 includes actual SAME2Claude notes, source/tests,
  genuine pre-fix drafts and raw FIRST94Windows/98Linux/rootb38/peer05dc+9e73.
  Latest normal eab sync router reachable again/5drift; prior5ac SSH timeout
  superseded by recovered connectivity ONLY. No new router health/deployment.
  Completed clock/StageA/cash checks are retained without routine repeats.

  EXACT NEXT SOURCE OWNERSHIP AFTER THIS CLAIM COMMIT+SYNC AND finite API
  root/independent adoption: router_tests ONLY NEW
  src/trader_domain/quality_publication.py, src/trader/marketdata/publisher.py,
  src/trader/marketdata/state.py. recorder_review ONLY NEW
  tests/unit/marketdata/test_quality_publication.py. venues_review independent
  read/cache review; root integration/HANDOFF/SAME memory/Git/sync/checks.
  No source/tests may change until claim sync and concrete API adoption.
  Clockplan/StageA/cash and all preexisting tests remain FROZEN.

  Scope: concrete existing Phase3 producer retains whole pass/global and
  producing contract records as one immutable publication; retain actual
  original monotonic evaluation and later host UTC/estimate observations
  without claiming they are simultaneous or reconstructing historical UTC.
  Legacy corrected judgment UTC stays UNAVAILABLE. Preserve existing clock
  call order, split-floor present_ms, model/hysteresis/gate semantics. Actual
  source clearing on disconnect/invalidation/listing changes must make the
  new complete publication unavailable before serving invalid provenance;
  direct legacy publish and synthetic fresh UNKNOWN never renew old evidence.
  No new prospective U/M1 quality evaluation convention is adopted: RiskInputs
  uses EXCHANGE-CORRECTED UTC (risk_inputs.py27), so raw host U is not its time.

  This slice improves actual producer provenance/whole-batch capture, not
  cross-thread source authority. SAME repository root/mutex governing hooks,
  actual owned clock install, common private virtual ledger/accounts, complete
  collector/69 actual temporal categories INCLUDING18preludes, initial upper
  BarClock+StageA join, engine/recheck/lifecycle/durability/fullR11gate+mutations
  remain incomplete. No ENTRY/wholeR11/project acceptance. Count metadata
  UNFIXED/versioned compatibility debt; router earlier RED/debts unchanged.
  User continuous-until-actual-cap remains ACTIVE; same checkout/claim/memory.

"""
assert plain.count(header) == 1
old = "Allsource/testFROZEN; NEXT actualjoinedowner/qualitytimeprovenance/complete69INCLUDING18P preparation; no ENTRYauthority."
new = "CLAIMnext actualqualitypublication: routerONLY NEWquality_publication.py+publisher.py+state.py; recorderONLY NEWtest_quality_publication.py AFTERclaimsync+finiteAPIadoption. Oldtests/clockplan/StageA/cash FROZEN. LegacycorrectedUTC UNAVAILABLE; no ENTRYauthority. Actualowner/complete69INCLUDING18P stillunfinished."
assert plain.count(old) == 1
plain = plain.replace(header, header + note, 1).replace(old, new, 1)
assert path.read_bytes() == before
path.write_bytes(plain.replace("\n", newline).encode("utf-8"))
updater = ROOT / ".cache/kr-design/harden-scripts/router-resume-20261019/update_memory.py"
old_memory = updater.read_bytes()
expected = json.loads((HERE / "shared-memory-inplace-clock-plan-result.json").read_bytes())["updater_sha256"]
assert hashlib.sha256(old_memory).hexdigest() == expected
history = HERE / "quality-publication-history"
history.mkdir(exist_ok=True)
with (history / "update-memory-before-quality-claim.py").open("xb") as stream:
    stream.write(old_memory)
uptext = old_memory.decode("utf-8")
needle = "CURRENT 2026-10-19T22:48:"
assert uptext.count(needle) == 1
at = uptext.index(needle)
memory_note = f"""CURRENT {datetime.now(UTC).isoformat()} supersedes olderstatus. SAME R11/claim/Claude memory.
Clockplan eab63569 publication64/64EXACT main eab/sync-stateed2ac323 incl SAME2notes,
source/tests/genuinefirstdrafts/rootb38 FIRST94Win/98Linux/finalpeer05dc+9e73.
Latestnormalsync routerREACHABLE5drift (prior5acSSHtimeoutresolved), nohealth/deploy.
NEWqualitypublication CLAIM in existingHF; sourceWAITclaimcommit+sync+finiteAPIadoption.
RouterONLY NEWquality_publication.py+publisher.py+state.py; recorderONLY
NEWtest_quality_publication.py; venuespeer; rootHF/SAME memory/Git/sync/checks.
Oldtests/clockplan/StageA/cashFROZEN; no repeated completedtests. Actuallegacy
wholepass+global+originalcontractrecords/timeobservations, immediate invalidation
of completecapture ondisconnect/invalidation/listingchanges. Preserve legacy
M0 andlaterU/estimate asdistinctobservations; correctedjudgmentUTCUNAVAILABLE.
No new U/M1 convention: RiskInputs requires EXCHANGE-CORRECTED UTC, rawUisnotit.
Preserve actualoldclockcallorder/splitfloor/model/hysteresis/gates; directlegacy
publish/syntheticfreshUNKNOWN cannotrenew actualproducer evidence. No ENTRY
authority/wholeR11acceptance. ActualSAMErootowner/hooks/ownedclockinstall/common
virtualledger/collector/69categoriesINCLUDING18P/initialUPPERBarClock+StageA/
engine/recheck/lifecycle/durability/fullgate unfinished; countversiondebtunchanged.
UseruntilactualcapACTIVE, samecheckout/claim/memory/no newlane.

"""
assert updater.read_bytes() == old_memory
updater.write_bytes((uptext[:at] + memory_note + uptext[at:]).encode("utf-8"))
print("Existing HANDOFF claim and SAME shared-memory updater changed; source still WAIT sync+API")
