"""Record the actual first additive clock-bundle results, on existing shared paths."""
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
def sha(raw):
    return hashlib.sha256(raw).hexdigest()
ep = HERE / "runtime-clock-root-evidence.json"
assert sha(ep.read_bytes()) == "8f727efb8a3f11ef8098d74615693215d718a9f6ce3598dd69ed402e51897e6a"
e = json.loads(ep.read_bytes())
assert e["linux"]["tests"] == 98 and e["windows"]["tests"] == 93
peer = HERE / "runtime-clock-bootstrap-independent-review.json"
assert sha(peer.read_bytes()) == args.peer_hash
linux = json.loads((HERE / e["linux"]["folder"] / "receipt.json").read_bytes())
assert len(linux["hashes_after"]) == 924
assert all(sha((ROOT / name).read_bytes()) == value for name, value in linux["hashes_after"].items())
now = datetime.now(UTC).isoformat()
note = f"""- LATEST {now}, SAME win-naji/main/Codex session01a15413; R11 ACTIVE.
  Native additive Binance clock bundle implemented AFTER claim2b2d69ce+normalSYNC,
  finitev2b3ffb7a1/aa6cae26 FULLroot+peer5ce6 read/all21pins and rootadoptione520a67b.
  NEW domainclockservice437eb69f/adminclockservicee5edeaee/testaf664b5b only.
  Native required factory owns literal-BINANCE repository/fixed provider/controller,
  strict ORIGINAL full settings+7policyfields before repair, exact shared budgets,
  unsigned raw client, ONE actual MeteredRest/window, private once-ready barrier.
  Borrowed transport/Clock/budgets never opened/closed/read by constructor. Explicit
  opaque credentials create DISTINCT signed ReadClient with SAME resources/owner;
  no raw signer mutation or hidden lookup. L0 has pure enums/report/read/service
  ports; no core import/token/sample donation. Admin reuses old actual helpers.

  Actual service refresh/round/calibration use same configured provider. Immediate
  operation marker after lease before setup/warmup; inherited child/same-task reentry
  refuses before own-lease wait/network. Read/invalidate bypass measurement lease.
  Optional kept-session warmup excluded from measured candidates and quality RTT;
  sync parsed time notes exactly once even if later rejected/stale, raw failure none.
  Finally unwinds context/lease and closes actual owned session, including source/
  warmup cancellation, setup/close errors; no rollback of actual installs/controls.
  Counts partition installed/stale/failed/rejected; root precedence stale=>OWNER_CHANGED,
  abort=>SOURCE_ABORT before coincidentMAX/count, then FAILURE_LIMIT/normalCOMPLETE.
  Rejection retains failure streak, actual install resets. Per-probe CAS only/no
  round-wide lineage or new scheduler. Actual native signing/corrected/market math
  preserved, including extraUTC and combined market versus old split Hub floor.

  Rootsource2fa8e7d5: ALL921 predecessor canonical files unchanged, all21old pins,
  all69domainclock funcs/wholeoldfile exact; complete executable AST of corrected/
  signing/session-open bodies exact, market only local estimator->reader renamed.
  Sourcefirst3019/domain437e preserved BEFOREstatics. Actual initial sourceRuff6/
  format1/mypy5RED cc033, narrow imports/type/format/equivalent branch fixes only;
  final3PASS66f366b5 strictmypy--noincremental. Newtest firstac3 preserved; actual
  Ruff34/format1/mypy5 ownRED and intermediate findings retained. Final3PASSfcb83500
  normal strictmypy--noincremental new-module scope. Root caught first cancellation
  only warmup: BEFORE FIRST run added actual measured-phase cancellation, actual
  first/second session->transport send gating, no old case falsely credited.

  FIRSTONLY Windows93PASS1.56s, FIRSTONLY Linux98PASS27.09s (=same93+5architecture,
  includes shared actual real-tree import-linter subprocess); zero fail/error/skip/
  deselection on BOTH legs, wrapper0. Windowsbcfcb467/Linuxb61d4e8b raw receipts,
  unique XML/actual selected IDs, actual15 production origins +1Win/3Linux test
  modules, external18pins. Root8f727efb checks all924 preWindowsfreeze==Linuxbefore
  ==after==CURRENT at {e['utc']}; peerCURRENT {args.peer_current_utc}, BOTH BEFORE
  THIS HF edit. Actual gate500/3.14.6/3.14.8/-I-B/privatefreshcache, b04UID1000/
  networknone/ROrepo and exact owned-ID exit0/noOOM/rm0. Nested import-linter has
  its actual no-bytecode env; no inherited outer-X-prefix claim. Peer
  {args.peer_hash[:16]} raw/source/test/helper read closed. No product runtimeRED/
  rerun; old171/175 and earlier component checks NOT repeated. Runner generator
  first origin-count assertion BEFORE any write preserved; unused old admin imports
  removed then15origins generated, AST-only metadata correction/no runtime retry.

  ALL3new code/test paths FROZEN. ADDITIVE producer prerequisite ONLY; existing
  ClockSync/Hub/adapter/admin runtime hooks STILL unchanged. NEXT FULLREAD/adopt
  coherent actual-hook migration API (required L0 service, prebuilt shared meter/
  window, stable actual refusal handler/client/signer association, explicit native
  adapter factory, preserve sole-owner shutdown). Future STALE separate counter/
  completion-mono existing5..60s backoff/no install-credit/no successful-roundstamp
  is root direction, NOT current implemented scheduling. No further prerequisite
  expansion without need. Same R11 full69INCLUDING18P/source authentication/
  correctedqualityUTC/StageA association/commonvirtualledger/preludes/collector/
  compiler/engine/recheck/durability/fullgate+mutations and countversion debt remain.
  Router no newhealth/deployment, latest normal2b sync reachable5drift. Same task/
  checkout/main/Claude memory, useruntilactualcap ACTIVE/no pause/new lane.

"""
hf = ROOT / "docs/HANDOFF.md"
before = hf.read_bytes()
txt = before.decode()
nl = "\r\n" if "\r\n" in txt else "\n"
plain = txt.replace("\r\n", "\n")
header = "## Now (2026-10-19; Codex laptop sequential continuation; earlier context preserved below)\n\n"
assert plain.count(header) == 1
plain = plain.replace(header, header + note, 1)
old = "CLAIMnextbootstrap routerONLYNEWdomain/clock_service.py+admin/ctl/clock_service.py; recorderONLYNEWctl/test_clock_service.py AFTERclaimcommitSYNC+finitev2adopt; alloldpathsunchanged/noactualruntimehookclosure/ENTRYauthority."
new = "Nativebootstrapdomain437e/admine5ede/newtestaf664 implemented FIRST93WindowsPASS1.56s/ONLY98LinuxPASS27.09s(no deselect/fail/skip; +5architecture),924freeze/beforeafter/currentexact18pins/root8f727,ALL921oldinputsunchanged/nativeformulasASTexact/root2fa8. ALL3newpathsFROZEN; NEXT actualfullhook finiteAPI/migration, currentoldwriterhookclosure/ENTRYauthoritystillmissing."
assert plain.count(old) == 1
plain = plain.replace(old, new, 1)
summary = "  أُضيف مصدر ساعة داخلي مرتبط بنفس حفظ المخاطر؛171 اختبارًا على Windows و175 على Linux نجحت. ربطه بواجهات التشغيل الفعلية ما زال جاريًا.\n"
assert plain.count(summary) == 1
plain = plain.replace(summary, summary + "  أُضيفت حزمة إنشاء مصدر الوقت الثابت وجلساته والتوقيع؛93 اختبارًا على Windows و98 على Linux نجحت. توصيل المسارات الحالية بها هو التالي.\n", 1)
up = ROOT / ".cache/kr-design/harden-scripts/router-resume-20261019/update_memory.py"
ub = up.read_bytes()
prior = json.loads((HERE / "shared-memory-inplace-runtime-clock-bootstrap-claim.json").read_bytes())
assert sha(ub) == prior["updater_sha256"]
with (HERE / "runtime-clock-bootstrap-history/update-memory-before-bootstrap-result.py").open("xb") as stream:
    stream.write(ub)
ut = ub.decode()
at = ut.index("CURRENT ")
memory = f"CURRENT {now} supersedes olderstatus. SAME R11/claim/Claude memory.\n" + note.split("\n", 1)[1] + "\n"
assert hf.read_bytes() == before and up.read_bytes() == ub
hf.write_bytes(plain.replace("\n", nl).encode())
up.write_bytes((ut[:at] + memory + ut[at:]).encode())
print("Existing HANDOFF/SAME memory updater recorded actual93/98 after bounded924 observations")
