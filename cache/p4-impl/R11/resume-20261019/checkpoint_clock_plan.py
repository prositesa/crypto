"""Record actual bounded clock plan evidence in the existing shared HANDOFF."""
from datetime import UTC, datetime
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
HERE = Path(__file__).resolve().parent
evidence = json.loads((HERE / "clock-plan-root-evidence.json").read_bytes())
assert evidence["linux"]["tests"] == 98 and evidence["windows"]["tests"] == 94
assert evidence["phase_acceptance"] is False
for path, digest in evidence["expected"].items():
    assert hashlib.sha256((ROOT / path).read_bytes()).hexdigest() == digest
path = ROOT / "docs/HANDOFF.md"
before = path.read_bytes()
text = before.decode("utf-8")
newline = "\r\n" if "\r\n" in text else "\n"
plain = text.replace("\r\n", "\n")
header = "## Now (2026-10-19; Codex laptop sequential continuation; earlier context preserved below)\n\n"
note = f"""- LATEST {datetime.now(UTC).isoformat()}, SAME win-naji/main/Codex session01a15413.
  SAME R11 ACTIVE. Claim5acaa30f committed+synced before source work; adopted
  finite clock API6579c393/762ada0f after root/peer full read and ALL24pins,
  rootadoption7453ed2c. Additive clock.py40f7e345 +NEWclock_plan.py684ceb15 and
  NEWtest_clock_plan.py6c929d03 implemented. ALL65 preexisting qualified clock
  functions byte-identical; full d08 module AST exact after removing ONLYnew
  ClockBracketRead/SystemClock.read_bracket. Root AST/callgraph proof0c5a5249.

  Concrete native mono/UTC/mono method refuses malformed/reversed native reads
  before result and propagates native exceptions. Pure compiler strictly owns
  complete actual snapshot/read/dependency before repair; full ordered selected
  health reason component, exact original ranks/interior competitors, p0/Q/>Q,
  SAME reference usable mask if consumed. Final check only separate flat native
  operands and three readings: no projector/model/codec/host/provider callback.
  ActualU+offset and upper-ceil uncertainty scalars; no chronology/new range or
  ENTRY authority. Lazy float branches preserve actual unconsumed huge-int
  success and actually consumed overflow. Public metadata mutation cannot
  alter flat checks; direct constructed plans remain untrusted to future owner.

  FIRST/ONLY Windows94PASS0.20s=85new+9old core time functions, command0;
  FIRST/ONLY Linux98PASS23.35s=same94+4exact architecture controls. All0fail/
  error/skip/deselection. Windows clock-plan-windows-b24c63a865cc429888718a25
  ea393417 receipt5673b7b1/XML05a11132; Linux clock-plan-linux-19f6a3de721940c2
  a62767fb9b928aeb receiptd4dca3ad/imports5ff25559/XML6ad6ab73. Actual3.14.6/
  3.14.8/gate500,5externalpins/4Win+5Linuxactualorigins. ALL915 canonical
  before/after/current EXACT at root22:46:42.321588UTC and independent
  22:47:34.924647UTC readbacks BEFORE this HANDOFF edit. b04/UID1000/networknone/
  ROrepo/privatefreshcache; actual owned15841a778f72 exited0/noOOM/rawinspect+
  exactIDcleanup0. Rootb38cd806 proves full XML/collection/source/container
  association. Completed319clock/60StageA/81cash checks were NOT repeated.
  Source/newtest Ruff/format/strictmypy pass. Initial5source Ruff findings and
  test16style findings/format evidence preserved, repaired BEFORE runtime;
  both initial mypy checks passed. No runtime RED/rerun/fullR11gate/deployment.

  Pre-run fixture corrections only: mutate actual view.policy after constructor
  (not repair it before compile); explicit test drift0 versus real default100;
  actual caller and two outward policy/sample alias controls; explicit maxAge
  equality/+1/negative-age cases. No production/default/money-limit change.

  StageAe2bde7df publication58/58EXACT at main e2bde7df/sync-stateb51e22a7
  includes actual SAME2Claude notes, finalpeer2c54/eb35 and rootde97 actual57/60.
  Full69-row prerequisites map6f27c974/d8d2997d root FULLREAD and independent
  read complete; 38T+4A+18P+9K=69 INCLUDING P01-P18, not69runtime clauses.
  Prior b03/7777 pair preserved; P03 uses actual DAY_NS, K06 lazy float clauses.
  T14 includes unconditional Binance cost-row last even MARK_PRICE protection;
  P13 actual updater kelly_cap. No complete temporal certificate implemented.

  NEXT SAME CLAIM read/cache proposal: actual joined source/repository owner
  and collector/producer hooks, original quality judgment UTC/mono provenance,
  actual initial upper-ceil BarClock before StageA derive, full69 expanded
  temporal/conditional-operation compiler. Actual publisher uses original M0
  then later rawhostU; cannot restamp old verdicts at collection or rename later
  U exactM0 UTC. Preserve original split-floor Phase3 present_ms. Actual owned
  per-venue clock_usable bridge remains unimplemented (signing/lag != ENTRY).
  All current source/tests FROZEN; no new source until finite nextclaim+sync.
  Actual engine/recheck/lifecycle/durability/fullR11gate+mutations unfinished.
  Countmetadata UNFIXED/versioned compatibility debt. Latest normal5acsync
  routerSSH172.31.0.2:22 TIMEDOUT after earlier known5drift; no fresh health or
  new deployment claim. Next normal sync will check link. User until actualcap
  instruction ACTIVE; checkpoint is not a pause/completed project/new lane.

"""
assert plain.count(header) == 1
plain = plain.replace(header, header + note, 1)
old = "أُضيف ربط المدخلات الأصلية بنتيجة التحليل؛57 اختبارًا على Windows و60 على Linux نجحت."
new = old + "\n  أُضيف فحص الساعة المجهّز مسبقًا والقراءة المباشرة؛94 اختبارًا على Windows و98 على Linux نجحت."
assert plain.count(old) == 1
plain = plain.replace(old, new, 1)
old = "CLAIMnext additiveclock.py readprimitive+NEWclock_plan.py (router) and NEWtest_clock_plan.py(recorder) AFTERclaimsync+APIreview; venuespeer; no ENTRYauthority. Actualowner/complete69temporal+18preludes preparation continues."
new = "Clockplan40f7/684c/newtest6c92 implemented FIRST94WindowsPASS0.20s/ONLY98LinuxPASS23.35s,915unchanged/5pins,65oldfunctionbytes+fullASTexact/rootb38actualproof. Allsource/testFROZEN; NEXT actualjoinedowner/qualitytimeprovenance/complete69INCLUDING18P preparation; no ENTRYauthority."
assert plain.count(old) == 1
plain = plain.replace(old, new, 1)
assert path.read_bytes() == before
path.write_bytes(plain.replace("\n", newline).encode("utf-8"))
print("Existing HANDOFF checkpoint updated after root/peer actual915 readback")
