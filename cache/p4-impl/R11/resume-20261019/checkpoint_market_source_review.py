"""Record active review progress in the same handoff and existing Claude memory."""
from datetime import UTC, datetime
import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
handoff = ROOT / "docs/HANDOFF.md"
updater = ROOT / ".cache/kr-design/harden-scripts/router-resume-20261019/update_memory.py"
prior = json.loads((HERE / "shared-memory-inplace-market-source-wip.json").read_bytes())
before_updater = updater.read_bytes()
assert hashlib.sha256(before_updater).hexdigest() == prior["updater_sha256"]
before_handoff = handoff.read_bytes()
text = before_handoff.decode("utf-8").replace("\r\n", "\n")
now = datetime.now(UTC).isoformat()
note = f"""- ACTIVE native-market review checkpoint {now}; SAME win-naji/main/Codex01a15413.
  No functional run yet for this component; no deploy, no ENTRY/fullR11 acceptance.
  Root3 strict original/fence code unchanged: 94e2b96e/ea7fe628/28d04be6,
  actual Ruff/format/mypy PASS6b037a2d; financial oldAST preservation remains exact.
  Independent prefix review21ecb00a closes actual generic prefix delta, retaining
  unresolved-scope/backlog limits. Producer12 first static REDs preserved; repaired
  statics PASS and root/peer source reads resolved exact collaborators/callsites,
  removed-listing rows, actual current BOOK/CONNECTION, PROOF standing/host scopes,
  original book timestamps and actual changed candle aggregates. Latest callback
  repair b49e7f90 begins CONNECTION before ingest and removes forgotten source points.
  One final source cutset is being repaired: actual handover CONNECTION close before
  synchronous generation commit, plus BOOK control-only close before active generation
  switches. Prior5cacd2ed review is pinned history; final finite delta review pending.
  Test16 first/a56b candidates and initial static REDs preserved. Added actual parsed
  PROOF and real current/standby CONNECTION/BOOK terminals plus real changed/unchanged
  schedule controls; final statics/freeze pending. Old12 test/support source read:
  447 definitions and1004 assertions AST-exact after only writer-constructor keywords.
  Public frame remains historical inspection: invalidation metadata/epoch can lag
  until actual quality terminal. Changed schedule SESSION child can stale the parent;
  only a later actual unchanged read with the native held-session fast path repairs.
  Real intervening family/financial changes remain STALE, with no recapture/retry.
  Prepared runner review8520891a: Linux4b55edde98selectors/95modules/124pins;
  Windows3945651c23modules/50pins with one explicit known Proactor deselection.
  Both require exact collected/JUnit case identities; Linux watches all933 inputs.
  Freezer helper reviewed c886a073, NOT executed. NEXT final15source/16test freeze,
  current933 guard, first meaningful Linux/Windows focused tests; preserve any RED,
  repair concrete failures, then accept only this component if evidence supports it.
  Prior clock-hook WindowsCA/entry/Vault debts remain unchanged. Common account,
  complete69/preludes/compiler/temporal/mandatory ENTRY/recheck/durability/mutations,
  count-compatibility and wholeR11 remain unfinished. User says continue to actual cap.

"""
header = "## Now (2026-10-19; Codex laptop sequential continuation; earlier context preserved below)\n\n"
assert text.count(header) == 1
text = text.replace(header, header + note, 1)
old = "ACTIVEnativeMarketSource15source/16test claimSYNC1b57636c+rootadoptDONE; root3statics3PASS, source12/test16firstREDrepairWIP, hierarchicalfences, nofunctionalrun/noENTRYauthority."
new = "ACTIVEnativeMarketSource15source/16test root3/producer12staticsPASS, prefix/producer/runnerreviews; finalhandovercutset+nativepositivecontroltestsfreezePENDING; nofunctionalrun/noENTRYauthority."
assert text.count(old) == 1
text = text.replace(old, new, 1)
updater_text = before_updater.decode("utf-8")
point = updater_text.index("CURRENT ")
memory_note = "CURRENT " + now + " ACTIVE native-market review; supersedes older status.\n" + note.split("\n", 1)[1] + "\n"
history = HERE / "market-source-native-history/update-memory-before-market-source-review.py"
assert not history.exists()
assert handoff.read_bytes() == before_handoff and updater.read_bytes() == before_updater
history.write_bytes(before_updater)
handoff.write_bytes(text.replace("\n", "\r\n" if b"\r\n" in before_handoff else "\n").encode("utf-8"))
updater.write_bytes((updater_text[:point] + memory_note + updater_text[point:]).encode("utf-8"))
print("Updated same HANDOFF/board and existing memory updater; ACTIVE, no runtime credit")
