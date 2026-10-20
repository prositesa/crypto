"""Record bounded actual hook evidence in existing HANDOFF and shared-memory updater."""
import argparse
from datetime import UTC, datetime
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
HERE = Path(__file__).resolve().parent
parser = argparse.ArgumentParser()
parser.add_argument("--evidence-hash", required=True)
parser.add_argument("--peer-hash", required=True)
parser.add_argument("--peer-current-utc", required=True)
args = parser.parse_args()


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


ep = HERE / "runtime-clock-hooks-root-evidence.json"
assert sha(ep.read_bytes()) == args.evidence_hash
e = json.loads(ep.read_bytes())
assert (e["windows"]["tests"], e["linux"]["tests"]) == (2862, 3460)
assert (e["windows"]["actual_passed"], e["windows"]["actual_failed"]) == (2779, 83)
assert (e["linux"]["actual_passed"], e["linux"]["actual_failed"]) == (3459, 1)
assert e["linux_recheck"]["tests"] == 1 and e["unique_linux_successful_nodes"] == 3460
assert e["phase_acceptance"] is False and e["original_collection_failed_attempts_pass_credit"] == 0
peer = HERE / "runtime-clock-hooks-independent-review.json"
assert sha(peer.read_bytes()) == args.peer_hash
canonical = json.loads((HERE / "runtime-clock-hooks-canonical-freeze.json").read_bytes())
assert len(canonical) == 926
assert all(sha((ROOT / name).read_bytes()) == value for name, value in canonical.items())
now = datetime.now(UTC).isoformat()
note = f"""- LATEST {now}, SAME win-naji/main/Codex session01a15413; R11 ACTIVE.
  Actual clock hooks implemented AFTER claim0529dcd3+normalSYNC/rootadoption95910354.
  Exact API127d1c7d/testpland86334c3; source11c1fec305/test16v2e45ddc34 frozen.
  Required one owned L0 clock service/read facade/native refusal handler across
  adapter/ClockSync/Hub/admin, explicit nullable credentials factory, exact native
  signer/time/settings/transport associations, one prebuilt meter/window. Public
  market runtime retains actual market facade; Hub borrows its exact meter.
  Both complete ORIGINAL settings/policies validated before overrides/resources;
  valid market configpolicy retains historical authority. Stable cached native
  invalidation cell is shared by signed/raw clients and service. No core reverse
  imports in L0/market/adapters, raw samples or caller flags minting authority.
  ClockSync reports actual installed/stale/failed/rejected partition. Genuine
  STALE schedules real probe/round at completion+5/10/20/40/60 even with usable
  retained clock/previous successful stamp; mixed stale round never records new
  successful-round timestamp. Existing physical-error anchors/math kept. Owner
  invalidation follows successful store control BEFORE epoch/restart/mono/mirrors;
  mirror exceptions cannot undo it; empty reason publishes neither control.

  Rootsource7af1c77f and protected functions proofs retained: original69 clock/
  entire memory_store/clock_source unchanged, old signing/client/meter bodies
  exact; market arithmetic only local reader rename. Actual initial source
  Ruff5/format1 RED15cf8c5f then final3PASSf1a7e0ad; ordinary strict mypy11.
  Testfirst Ruff53/format13/mypy2 own findings retained; final16 Ruff/format/
  strictmypy--noincremental PASS6eb83651. Root found virtual drive always advances
  full duration; only clocktest changed BEFORE runtime, original6fe files and
  first84ad receipt retained. Genuine ENTRY/CLOSE book CAS races, exact deadline
  minus1ns and deadline call times, 5..60 cap/recovery, actual facade/binding/
  original erasure/ownerfirst controls. Native min500000ns measured separately
  from explicitly untrusted readonly1ns arithmetic reader, never installed.

  FIRST attempts failed BEFORE testcase execution: Windowsf451 pre-pytest old
  writer_lock fcntl; Linux11710 collection old entry->windows.py pywintypes plus
  secondary proof-module assertion. Zero PASS credit, raw attempts unchanged.
  Cache-only finite OSscope repair fce64a14/peer05e5af4b; wrappers3b06/8824,
  decoded children unchanged; no product/test/platform stub or blanket skip.
  Supported Windows34ff originalRED:2862 actual cases2779PASS83FAIL,0error/skip;
  exact83 failures unchangedLinux-default TLS CA path cannotload onWindows,
  diagnosis4a5a906f, zeroWindowsPASScredit forfailedrows. No TLSweakening/etcfiles/
  Windowsrerun. OriginalLinuxb810 RED:3460cases3459PASS1FAIL,0error/skip; oneold
  no-ctl fresh -I subprocess lackedprojectinstallation, diagnosisd31e2e34.
  All83Windowsfailed IDs actuallyPASS in originalLinux. SAMEunchangedfailed
  Linuxnode actuallyPASS Windows, separately notLinuxcredit. ONE targetedLinux
  recheck passes originalno-ctl assertion afterliteral /repo/src newline readonly
  .pth mount in fixedvenvsite-packages; exact20pins/17prod+2aux+1test, no source/
  test/dependency/image changes. Original3459 notrerun. Linux unique3460 IDs
  haveactualsuccessfulrows across ORIGINAL3459PASS+TARGETED1PASS; originals
  remainRED, no fake fulllegGREEN. Full originalLinux67modules+5architecture/
  17prod+5aux/91pins; Windows48modules/15prod+5aux/68pins retained.
  Linux exact1 WindowsVault node DESELECTED. Whole test_market_entry module and
  that Vault node remain UNVERIFIED portability debt, not wholegate acceptance.
  Actual final Linux IDs equal original3460 collected set; Windows equals Linux
  restricted48modules; Linux19 extra modules+5architecture. Raw uniqueXML/origins,
  gate500/3.14.6+3.14.8/privatefreshcache, b04UID1000/networknone/ROrepo, exact
  owned originalexit1/targetedexit0/noOOM/rm0 checked. Root{args.evidence_hash[:16]} all926 freeze==
  before==after==CURRENT at {e['utc']}; peerCURRENT {args.peer_current_utc},
  BOTH BEFORE THIS HF edit. Peer{args.peer_hash[:16]} source/rawproof closed.

  All27 product/test paths FROZEN. SAME R11 remains ACTIVE; NEXT exact native
  MarketSourceFrame field/producer ownership cut (cacheproposal e951758b), with
  actual values and known controls in SAME financial root. Quality leaf alone
  insufficient; full listing/schedule/depth/link/proof/bar originals and true
  timestampbasis required. Legacy quality correctedUTC unavailable, not restamped.
  Full69including18P/account/commonvirtualledger/preludes/compiler/currentENTRY/
  recheck/durability/fullR11gate+mutations and countversioncompat debt remain.
  No router deploy/newhealth; prior reachability5drift. SAME checkout/main/shared
  Claude files; useruntilactualcap continuous, no pause/new branch/lane/memory.

"""
hf = ROOT / "docs/HANDOFF.md"
before = hf.read_bytes()
text = before.decode()
nl = "\r\n" if "\r\n" in text else "\n"
plain = text.replace("\r\n", "\n")
header = "## Now (2026-10-19; Codex laptop sequential continuation; earlier context preserved below)\n\n"
assert plain.count(header) == 1
plain = plain.replace(header, header + note, 1)
old = "CLAIMactualclockhooks router11sources/recorder16testpaths ONLY afterclaimSYNC+rootadoption; API127d1c7d; oldsemanticnegatives/realCAS/ownerfirst/configpolicy retained; fullENTRYauthoritystillmissing."
new = "Actualclockhooks source11c1fec/test16e45 implemented; Linuxoriginal3459PASS1packagingFAIL+targeted1PASS/unique3460covered; Windowsoriginal2779PASS83CAFAIL(all83LinuxPASS), originalsREDretained.926freeze/beforeafter/currentexact/root" + args.evidence_hash[:8] + "; first2OSimportfailures+entrymodule/VaultnodeUNVERIFIED, all27pathsFROZEN. NEXTcompleteMarketSourceFrame/nativeproducerownership; fullENTRYauthoritystillmissing."
assert plain.count(old) == 1
plain = plain.replace(old, new, 1)
summary = "  أُضيفت حزمة إنشاء مصدر الوقت الثابت وجلساته والتوقيع؛93 اختبارًا على Windows و98 على Linux نجحت. توصيل المسارات الحالية بها هو التالي.\n"
assert plain.count(summary) == 1
plain = plain.replace(summary, summary + "  وُصّلت المسارات الفعلية بمصدر الوقت:3459 نجاحًا على Linux ثم نجاح إعادة حالة واحدة بعد إصلاح بيئة الفحص؛على Windows2779 نجاحًا و83 فشلًا بسبب CA، وهي ناجحة على Linux. التقارير الأصلية الفاشلة محفوظة وR11 غير مكتملة.\n", 1)
up = ROOT / ".cache/kr-design/harden-scripts/router-resume-20261019/update_memory.py"
ub = up.read_bytes()
prior = json.loads((HERE / "shared-memory-inplace-runtime-clock-hooks-claim.json").read_bytes())
assert sha(ub) == prior["updater_sha256"]
with (HERE / "runtime-clock-hooks-history/update-memory-before-hooks-result.py").open("xb") as stream:
    stream.write(ub)
ut = ub.decode()
at = ut.index("CURRENT ")
memory = f"CURRENT {now} supersedes olderstatus. SAME R11/claim/Claude memory.\n" + note.split("\n", 1)[1] + "\n"
assert hf.read_bytes() == before and up.read_bytes() == ub
hf.write_bytes(plain.replace("\n", nl).encode())
up.write_bytes((ut[:at] + memory + ut[at:]).encode())
print("Existing HANDOFF/shared updater recorded actual bounded hook results after926 observations")
