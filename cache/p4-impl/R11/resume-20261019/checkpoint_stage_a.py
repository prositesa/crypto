"""Record actual bounded Stage A result in existing HANDOFF, preserving prior text."""
from pathlib import Path
import hashlib
import json

ROOT = Path(__file__).resolve().parents[4]
HERE = Path(__file__).resolve().parent
proof = json.loads((HERE / "stage-a-root-evidence.json").read_bytes())
assert proof["linux"]["tests"] == 60 and proof["windows"]["tests"] == 57
assert proof["phase_acceptance"] is False and proof["source_owner_or_entry_authority"] is False
for path, want in proof["expected"].items():
    assert hashlib.sha256((ROOT / path).read_bytes()).hexdigest() == want
target = ROOT / "docs/HANDOFF.md"
before = target.read_bytes()
text = before.decode("utf-8")
newline = "\r\n" if "\r\n" in text else "\n"
plain = text.replace("\r\n", "\n")
header = "## Now (2026-10-19; Codex laptop sequential continuation; earlier context preserved below)\n\n"
note = """- LATEST ~22:23UTC, SAME win-naji/main/Codex session01a15413, SAME R11 ACTIVE.
  Claim9223d1ac committed+synced before coding. StageA original-input association
  implemented in NEW src/trader/risk/stage_a.py74292709 and NEW test_stage_a.pyfc75d2c9.
  Actual three external V2/context/release/record anchors, complete original
  scalar/container/model fields checked BEFORE default repair, native EWMA
  validated unchanged; all Candle/series/completeness/key/clock/method/mapping
  graphs detached. Missing/empty/unused rows, original order, None completeness
  and negative quality preserved. Every mapped symbol/decisionTF checked;
  actual TF/context now bound. Actual public derive_inputs ONCE, complete typed
  stored Derived equality incl hash-omitted metadata and full policy method.
  Numeric Decimal equality allowed; direct DTO remains untrusted arithmetic.

  FIRST actual Windows57PASS12.91s, command0, no failure/error/skip/deselection;
  FIRST/ONLY actual Linux60PASS32.99s=same57+3exact architecture controls.
  Windows stage-a-windows-328ab43d91954b04a949f9ebb301144b/receiptf72f6066,
  XML10fafd89; Linux stage-a-linux-886d521a8e8246138db7dd17445bd4ba/
  receipt2ab4cff2/importsa4431957/XML65f16dc4. Actual Win3.14.6/Linux3.14.8,
  gate500, exact origins10/12, externally pinned sources/tests before+after,
  all913 canonical inputs before/after/current EXACT at root readback BEFORE
  this HANDOFF edit; b04 image/UID1000/networknone/ROrepo/privatefreshcache.
  Actual owned a75d9db5 exited0/noOOM/raw inspect+exactID cleanup0. Rootproof
  de97b404 verifies exact XML/collection sets and all identities/current pins.
  Source/test Ruff/checkformat/strictmypy all pass. Initial static findings and
  exact intermediate candidates retained. Three fixture assumptions corrected
  BEFORE runtime: real public stress/clusters paired into BookTerms, legal
  CLOSE(NoneTF), honest rejected method mismatch. No runtime RED or reruns.
  No fabricated statistics, lowered method/economic limits, or old source edit.

  StageA source/test now FROZEN with old clock+9cash paths; completed183/319
  clock and77/81cash checks retained without reruns. Source-owner v4 design
  7c00b436/df0bd9f0 remains design ONLY. NEXT same claim: concrete governing
  producer/root owner + actual complete69-row temporal/P01-P18 association,
  trusted final M0/U/M1 currentU+offset and conservative upper-ceil BarClock
  from start. Read/cache-only owner preparation continues while result syncs.
  No partial compiler/profile ENTRY permission, actual entry clock rule/source
  hooks/engine/recheck/lifecycle/durability/fullR11gate+mutations unfinished.
  Count metadata UNFIXED/versioned compatibility debt and router debt unchanged.
  User continuous-until-actual-cap instruction ACTIVE; this is a checkpoint,
  not a pause or completed project. SAME checkout/Claude memory/GitHub.

"""
assert plain.count(header) == 1
plain = plain.replace(header, header + note, 1)
old = "ربط التنفيذ والتخزين الدائم وبقية R11 والمشروع ما زال غير مكتمل."
new = "أُضيف ربط المدخلات الأصلية بنتيجة التحليل؛57 اختبارًا على Windows و60 على Linux نجحت.\n  ربط التنفيذ والتخزين الدائم وبقية R11 والمشروع ما زال غير مكتمل."
assert plain.count(old) == 1
plain = plain.replace(old, new, 1)
old = "CLAIM nextStageA API95bbdd66/rootadopt48b17e1f449c: router ONLYNEWstage_a.py, recorder ONLYNEWtest_stage_a.py AFTERclaimsync; venuesread/cache; oldclock+9cashfilesFROZEN."
new = "StageA74292709/testfc75d2c9 implemented, FIRST57WindowsPASS12.91s/ONLY60LinuxPASS32.99s,913unchanged/12pins, rootde97b404 exactrawproof. StageA/oldclock+9cashfilesFROZEN; NEXT sameclaim actualgoverningowner/complete69temporal+18preludes read/cache preparation; no ENTRYauthority."
assert plain.count(old) == 1
plain = plain.replace(old, new, 1)
assert target.read_bytes() == before
target.write_bytes(plain.replace("\n", newline).encode("utf-8"))
print("Existing HANDOFF updated after actual focused proof read; prior text preserved")
