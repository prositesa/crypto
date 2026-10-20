"""Checkpoint actual owned-clock evidence in existing HANDOFF and SAME notes."""
import argparse
import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
HERE = Path(__file__).resolve().parent
parser = argparse.ArgumentParser()
parser.add_argument("--peer-hash", required=True)
parser.add_argument("--peer-current-utc", required=True)
args = parser.parse_args()
sha = lambda raw: hashlib.sha256(raw).hexdigest()
ep = HERE / "owned-clock-root-evidence.json"
assert sha(ep.read_bytes()) == "7883ba425da81fb6ab7c34665424ff2716d44079df20c8301879ed720198d235"
e = json.loads(ep.read_bytes())
peer = HERE / "owned-clock-controller-independent-review.json"
assert sha(peer.read_bytes()) == args.peer_hash
assert e["linux"]["tests"] == 175 and e["windows"]["tests"] == 171
linux = json.loads((HERE / e["linux"]["folder"] / "receipt.json").read_bytes())
assert len(linux["hashes_after"]) == 921
assert all(sha((ROOT / name).read_bytes()) == value for name, value in linux["hashes_after"].items())
now = datetime.now(UTC).isoformat()
note = f"""- LATEST {now}, SAME win-naji/main/Codex session01a15413; R11 ACTIVE.
  Internal owned-clock component implemented AFTER claim0b601993+normalSYNC,
  finiteAPIdaacf6c6/0ed320d5 and rootadoption02be1d17/all23pins. Required explicit
  OwnedClockConfig and fixed private prober/source; constructor does no clock/I/O.
  Original complete native7fieldpolicy checked BEFORE any repair/default filling.
  Private clock child on SAME financial/audit root and publication lock. Historical
  capture/estimate offlock; actual probe captures WHOLE predecessor, awaits fixed
  source, builds strict graphs and BOTH results offlock; any root change => typed
  Stale/no install/rebase/retry. Invalidate never stale-drops: one fixed6field native
  shell from LATEST financial refs under lock; all other work offlock. Repeated
  equal invalidation changes identity; failure surfaces without rollback. Financial
  prepare carries clock; original final financialCAS byteexact. No raw snapshot/
  sample import, external estimator alias, source rebind or second controller.

  memory7638f0ef/newclock6227d5f6, sourcefreezef694c0f0/root9b227c34 prove all old
  memory funcs except constructor/prepare and ENTIREfinancialcommit BYTE/AST exact;
  oldclock4991e63c/all69 funcs unchanged. Newtestd79a829a76cases plus EXACT8explicit
  constructor/config-helper migrations only in old memory/cash/capture tests.
  Rootfixture21c7656e proves all preexisting economic fixtures/expectations AST
  unchanged after removing only new config keyword. Genuine complete decisions,
  V2/cash/H1 financial races, stale/duplicate/minimalCLOSE, invalidation ABA/latest
  book, both-return preparation failure and native-root allocation failure covered.

  FIRSTONLY Windows171PASS86.03s=76new+54memory+23cash+18capture; wrapper0,
  zero fail/error/skip, EXACT known Proactor node actually DESELECTED/notPASS.
  FIRSTONLY Linux175PASS124.60s adds that exact debt case+3architecture, all55old
  memory cases. Windows13562b74 receipt9dc64f7f/XML5aecb987/identity737d19a7;
  Linuxe3a55f1d receiptc32ed6f5/imports75dcc00d/XMLc69ed6bc. Root7883ba42:
  all921 preWindowsfreeze==Linuxbefore==after==CURRENT at {e['utc']}; independent
  CURRENT {args.peer_current_utc}, BOTH BEFORE THIS HF edit. Actual6Win/7Linux
  import origins,3.14.6/3.14.8,gate500/-I-B/freshprivatecache; owned80463423f43b
  b04UID1000networknoneROrepo exit0/noOOM/exactIDrm0/rawinspect. Peer
  {args.peer_hash[:16]} raw/source/test/helper review, earlier design/preruntime
  bytes preserved. No product runtimeRED/rerun; priorfocusedchecks not repeated.

  Statics debt honest: initial sourceRuff9/format1RED, strictsrcmypy FIRSTPASS;
  final3PASS after local same-owner SLF001 annotations/format. Initial testRuff22/
  format2/ownmypy5RED preserved; six TRANSITIVE unchanged factory typing errors
  remain debt. Final changed-test-only strict --follow-imports=silent/noincremental
  PASS with Ruff/format; not whole test graph clean. All real drafts/rawRED retained.
  Direct success-probe provider.guard assertion is deferred redundant test hardening:
  current tests prove actual suspended-source vs SAMElock real book publication,
  AST proves no callback under final lock; no credit for an unexecuted guard.

  ALL6source/test paths FROZEN. This adds an INTERNAL owner; actual ClockSync/Hub/
  adapter/admin writer aliases remain unchanged. NEXT read/adopt finite fixed
  Binance provider/service bootstrap API, closed factory and actual warmup/session/
  MeteredRest RTT/error ownership before later all-hook migration. Draft380d0199/
  649d4ad9 and peer07b4dde9 are UNADOPTED. Per-probe CAS is not round-wide lineage.
  No source authentication/current ENTRY/finalnativeclock/full69(INCLUDES18P)/
  corrected qualityUTC/commonvirtualledger/preludes/collector/compiler/engine/
  recheck/lifecycle/durability/fullR11gate+mutations; countversion debt unchanged.
  Router last0bnormalSYNC reachable5drift/no new health/deploy. Same task/main/
  original checkout/Claude memory; useruntilactualcap ACTIVE, no pause/new lane.

"""
hf = ROOT / "docs/HANDOFF.md"
before = hf.read_bytes()
text = before.decode()
nl = "\r\n" if "\r\n" in text else "\n"
plain = text.replace("\r\n", "\n")
header = "## Now (2026-10-19; Codex laptop sequential continuation; earlier context preserved below)\n\n"
assert plain.count(header) == 1
plain = plain.replace(header, header + note, 1)
old = "CLAIMnextinternalownedclock: routerONLYmemory_store.py+NEWclock_source.py; recorderONLYNEWtest_owned_clock_source.py+exact8configconstructormigrations inoldmemory/cashmemory/capturetests AFTERclaimcommitSYNC+finiteAPIadopt. ALLotherpathsFROZEN; noactualruntimehook/ENTRYauthority."
new = "Internalownedclockmemory7638/newsource6227+newtestd79a/8explicitfixtures implemented FIRST171WindowsPASS86.03s(exact1knownProactorDESELECTED)/ONLY175LinuxPASS124.60s(incldebt+3arch),921preWindowsfreeze/beforeafter/currentexact7pins/root7883; originalfinancialcommitBYTEexact/69oldclockunchanged. ALL6pathsFROZEN; NEXT fixedprovider/bootstrap finiteAPI before actualHub/adapter/adminhookclosure; noENTRYauthority."
assert plain.count(old) == 1
plain = plain.replace(old, new, 1)
summary = "  حُسّنت سلامة قياس الساعة وقراءة المخاطر؛98 اختبارًا على Windows و102 على Linux نجحت، مع توثيق استبعاد ويندوز المعروف وتغطيته على Linux.\n"
assert plain.count(summary) == 1
plain = plain.replace(summary, summary + "  أُضيف مصدر ساعة داخلي مرتبط بنفس حفظ المخاطر؛171 اختبارًا على Windows و175 على Linux نجحت. ربطه بواجهات التشغيل الفعلية ما زال جاريًا.\n", 1)
up = ROOT / ".cache/kr-design/harden-scripts/router-resume-20261019/update_memory.py"
ub = up.read_bytes()
prior = json.loads((HERE / "shared-memory-inplace-owned-clock-claim.json").read_bytes())
assert sha(ub) == prior["updater_sha256"]
with (HERE / "owned-clock-controller-history/update-memory-before-owned-clock-result.py").open("xb") as stream:
    stream.write(ub)
ut = ub.decode()
at = ut.index("CURRENT ")
memory_note = f"CURRENT {now} supersedes olderstatus. SAME R11/claim/Claude memory.\n" + note.split("\n", 1)[1] + "\n"
assert hf.read_bytes() == before and up.read_bytes() == ub
hf.write_bytes(plain.replace("\n", nl).encode())
up.write_bytes((ut[:at] + memory_note + ut[at:]).encode())
print("Existing HANDOFF and SAME existing memory updater checkpointed after actual921 observations")
