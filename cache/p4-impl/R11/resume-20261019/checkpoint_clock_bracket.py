"""Record this bounded result in the existing HANDOFF; preserve all other text."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
target = ROOT / "docs/HANDOFF.md"
before = target.read_bytes()
text = before.decode("utf-8")
newline = "\r\n" if "\r\n" in text else "\n"
plain = text.replace("\r\n", "\n")
header = "## Now (2026-10-19; Codex laptop sequential continuation; earlier context preserved below)\n\n"
note = """- LATEST ~21:58UTC, SAME win-naji/main/Codex session01a15413. R11 IN PROGRESS.
  Pure clock-bracket prerequisite implemented: source d08f4f54/new test4f3ce968.
  ALL57 qualified old functions/methods byte-identical and entire old module AST
  unchanged after removing exactly8 added definitions and the one new method;
  root source review24cc2c45 and independent source/test review no blocker.
  Required supplied U/M0/M1, exact signed p0/<Q/=Q/>Q sample intervals and
  original-slot ranks prove selection over the FULL closed bracket, including
  better-ranked samples appearing only inside. Membership/state+ordered reasons
  and inclusive uncertainty bounds remain separate. Complete original policy
  shape/types checked before defaults; output graphs detached; no hidden reads.
  Existing U+offset, point health/signing, thresholds and read order unchanged.

  FIRST Windows run183PASS0.70s=164new+19old snapshot, command0/no deselection,
  failures/errors/skips0; actual3.14.6/gate500/-B/UUIDfreshpaths/3actualorigins
  and before/after/current pins EXACT. Folder clock-bracket-windows-071a6d252bd
  24ee48b63d7d89da990d3, receiptcb63b1f2/XMLa9cb8ebc. ONLY Linux run319PASS33.48s
  =164new+19snapshot+100estimator+32alarm+4architecture, including both actual old
  async cases. Folder clock-bracket-linux-c207b8726fbf47f6a30fbac4a19baadd,
  receiptf52131f4/imports66d7b604/XMLb57daa6c. All911 canonical before/after/current
  exact,6externalpins/actualorigins, pinnedb04/3.14.8/UID1000/networknone/ROrepo/
  privatecache/gate500. Actual owned1795d78a inspect exited0/noOOM/cleanup0.
  Root evidence6070dc6a verifies exact XML/collection sets, Windows subset and
  both async controls; independent actual raw read CLOSED. Later root-only
  HANDOFF changes occur AFTER both complete before/after/current readbacks.
  Source and new test Ruff/format/strictmypy pass. Initial source line-length/
  formatting and test annotation/complexity static findings retained, repaired
  before any runtime. No runtime RED, rerun, fullR11gate/mutation or deployment.

  Completed cash checkpointf7f03ab4 selective publication proof57/57 EXACT
  (cash-memory-f7f03ab4-publication.json), mainf7f03ab4/sync-state95659baf,
  including actual SAME2Claude memory and final bounded cash reviews/evidence.
  No whole-cache mirror assertion; existing secret/exclusion skips remain.

  NEXT SAME CLAIM: clock source/test and all9cash paths FROZEN. Cache-only
  source-owner-clock-amendment393af978 fully root-read, independent review
  pending: preserve current U+offset and trusted final mono/UTC/mono; no public
  projector/estimator/codec/callback under one source/repository lock. Actual
  observation association must be bound before the one swap. Original v3 bytes
  preserved; no adopted partial StageB compiler or implemented owner claimed.
  Finite StageA-originals/actual derive-to-FULLstoredDerived association proposal
  is next design review before a separately committed/synced exact source claim.
  All real governing producer hooks/complete temporal certificate/actual entry
  clock rule/18conditional state operations/engine/recheck/lifecycle/durability/
  fullR11gate remain unfinished. Count metadata defect UNFIXED with versioned
  replay/golden/prior compatibility debt; do not alter historical sealed bytes.
  SAME memory/checkout/task; user continuous-until-cap instruction remains active.

"""
assert plain.count(header) == 1
plain = plain.replace(header, header + note, 1)
old = "81 اختبارًا على Linux نجحت. ربط صحة المصادر والساعة عند النشر ما زال غير مكتمل."
new = "81 اختبارًا على Linux نجحت. أُضيف فحص ثبات الساعة داخل نافذة القراءة؛183 اختبارًا\n  على Windows و319 على Linux نجحت. ربط صحة المصادر والساعة عند النشر ما زال غير مكتمل."
assert plain.count(old) == 1
plain = plain.replace(old, new, 1)
old = "NEXT pureclockbracket router ONLYclock.py/recorder ONLYNEWtest_offset_bracket.py after claimsync; API88e3/rootadoption2aac."
new = "Clockbracketd08f/newtest4f3c implemented, FIRST183WindowsPASS0.70s/ONLY319LinuxPASS33.48s,911unchanged/6pins,57oldfunctionbytes+fullASTunchanged, root6070/peerrawreadCLOSED. NEXT finiteStageA-originals/full-derived binding+sourceclockamendment393 review before newexactclaim; clockfilesfrozen."
assert plain.count(old) == 1
plain = plain.replace(old, new, 1)
assert target.read_bytes() == before, "shared HANDOFF changed before write"
target.write_bytes(plain.replace("\n", newline).encode("utf-8"))
print("Updated existing HANDOFF only; prior text preserved except explicit summary/board replacements")
