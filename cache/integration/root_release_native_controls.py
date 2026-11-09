from pathlib import Path
import hashlib,json,subprocess
from datetime import UTC,datetime
R=Path("C:/Users/NSDAA/CRYPTO");Q=R/".cache/p6-full-closure/native-execution-prerequisites-20261107"
H=Q/"native-position-absence-preflight-v1/physical-pass-publisher-v1/system-v2-source-consumer-v1"
S=Q/"operating-consumer-v1/store-health-preflight-v1"
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
assert sha(H/"HISTORICAL_SYSTEMCLOCK_N1_HELPER_PROPOSAL.json")=="ec1df14a25d7b896fe678a0e95f4d199367fbd6941988073bf51e306b3dfc4f8"
real={
 "grade":"RELEASE_TEST_SOURCE_ONLY_GENUINE_SYSTEMCLOCK_N1",
 "author":"Recon same PR156/machine/session",
 "base":"ae5604af1ac1d96b09eface358858fe420e0b610",
 "proposal_sha256":"ec1df14a25d7b896fe678a0e95f4d199367fbd6941988073bf51e306b3dfc4f8",
 "effective_scope":"Same P5 mixed historical Source156 and original current plan/Clock/freshness/deadline rules, no new runtime capability or phase acceptance.",
 "before_code":"Finish exact typed census of every newly declared timestamped World/Time/Guard/market/account input and original helper caller; record construction time/unit/actual original owner. Source75ce identifies immutable FixtureTime as well as ManualClock/ScriptedTransport. No generic recursive restamper, callable ready source, clock swap on persisted history or omitted unknown input. Then claim+commit+normal sync in same156 before edits.",
 "nodes":{
  "tests/unit/store/test_order_machine.py":["native_machine_risk optional concrete SystemClock and declared World path, old None defaults/body inverse exact; same actual Clock from first Store write","only required concrete new SystemClock fixture-time branch, no arbitrary supplied time callback"],
  "tests/unit/service/test_binance_capabilities.py":["_native_parts concrete SystemClock DATA transport +original AsyncioWaiter path, old ManualClock behavior inverse exact"],
  "tests/unit/service/test_native_recon_absence_receiver.py":["_receiver original preopened SystemClock lifetime path, original Source/registry/parsing/Guard/FULL unchanged; old ManualClock path inverse exact"],
  "tests/support/recon_real_clock.py":["NEW whole concrete declared transport/time/typed fresh World helper"],
  "tests/unit/service/test_native_system_history_real_clock.py":["NEW whole actual physical Source N1 first; four intended single-field historical reference negatives may be authored but never accepted before N1"],
 },
 "guards":[
  "All product files byteexact4404 and original passed113-body/test assertions unchanged; never invoke/refactor the passed ONE or replace existing helper defaults.",
  "Original 1s seed duration derived from actual monotonic clock immediately before original submit, no enlarged window. Original Source30s, age3s/verdict5s/intent60s and unified functional write wait unchanged.",
  "Fresh declared inputs must exist before original risk/Engine admission, after slow setup when required; never renew/refresh already admitted context, persisted Root/history/fill time or physical receipt. If the fixture cannot reach admission, preserve that frontier and do not call it B3 timing.",
  "Same actual SystemClock/SQLite/kernelboot from first write through reopen and prior/current FULL; use original Context, Engine, journal, financial source, Guard and source receiver, no fake native handle/ready marker.",
  "Unprofiled N1 FIRST. Only small before/after perf_counter/SystemClock measurements, original source30s. No broad monitoring/frame/serialization redesign before a measured actual failure.",
  "Four hostile fields use actual Source-produced physical records and exact original intended guards with unchanged SQL/head/money/outbox/total_changes. No generic raises or mutable supplied Root positive.",
  "N16/N128 source/native NOT released now; choose scale only after actual N1/hostile result/cost. Historical-only/crossboot/otherrecord/default remain separate OPEN debts.",
  "Current Root TRAIN7F target run owns router; author no native/Docker. Current source statics/AST inverse/PG +one integrated source review before Root dispatch.",
 ],
}
rp=H/"ROOT_SYSTEMCLOCK_N1_TEST_SOURCE_LEASE.json";rp.write_text(json.dumps(real,indent=2)+"\n",encoding="utf-8",newline="\n")
baseline={
 "grade":"TEST_ONLY_ORIGINAL_S1_CAUSAL_CONTROL_RELEASE",
 "author":"E11 same Store health task",
 "base":"0d6b66a5c39aee231b3f3df851f42fee72a95a8c",
 "branch":"codex/p5-store-health-original-control",
 "worktree":"C:/Users/NSDAA/CRYPTO/.claude/worktrees/p5-store-health-original-control",
 "new_file":"tests/unit/store/test_original_store_s1_control.py",
 "allowed":"Only standalone new original-API control of the same genuine event_cursor last_seq=-1 CHECK-damaged image: preserve actual FK/schema/audit original acceptance, reopen ORIGINAL WriterThread/Runtime, witness actual PRAGMA quick_check CHECK failure and original missing-S1 admission, close/release. Claim/commit/sync before code; no new health API imports or source delta.",
 "grade_rule":"A passing baseline case proves the ORIGINAL defect witness only, never health or phase acceptance; do not fabricate a RED. Current amended source must separately refuse the same image through actual S1 and pass genuine controls.",
 "checks":"Real Linux/ARM through Root official queue only; AST/static/source identity, original product exact0d6, long unified functional DB wait, no author native.",
 "separation":"Current E11 health branch remains frozen for currentPG/narrow None-before-clock fix; source20plusaffectedold1 still unrun. No shared source edits or extra provider memory."
}
bp=S/"ROOT_ORIGINAL_S1_CONTROL_LEASE.json";bp.write_text(json.dumps(baseline,indent=2)+"\n",encoding="utf-8",newline="\n")
stamp=datetime.now(UTC).strftime("%Y-%m-%d %H:%M UTC");h=R/"docs/HANDOFF.md";old=h.read_text(encoding="utf-8")
line=f"ANSWER {stamp} TO RECON/E11/UID/CLAUDE/ROOT: Native7 terminal release is explicit; RELEASE Recon genuine SystemClock N1 TEST-SOURCE under ROOT_SYSTEMCLOCK_N1_TEST_SOURCE_LEASE SHA{sha(rp)}, same156 from HFae560. Complete exact fresh typed field/Time-source census BEFORE edits, then claim+sync. Only named3oldhelper seams+NEW2 files; old defaults/113/product4404 exact, same Clock fromfirstwrite, original1s seed/30s Source/age guards, no persisted restamp/permission/blanket clock swap. N1 native FIRST; scale16/128 not released before real evidence. RELEASE E11 ORIGINAL S1 standalone control under ROOT_ORIGINAL_S1_CONTROL_LEASE SHA{sha(bp)} from exact0d6 in separate claimed test-only W; real old event_cursor CHECK image/Schema/FK/audit and old reopening witness, no new health APIs or fake RED. Current health609 narrow None-before-clock fix after PG stays source-only. Root TRAIN7F ARM12-path delta RUNNING, Claude serial fullgate next; no authornative or 5/6 acceptance."
new=old.replace("## Now (current entries only)\n","## Now (current entries only)\n\n"+line+"\n",1)
assert h.read_text(encoding="utf-8")==old;h.write_text(new,encoding="utf-8",newline="\n")
subprocess.run(["git","add","docs/HANDOFF.md"],cwd=R,check=True);subprocess.run(["git","commit","-m","Release native clock fixture and original S1 causal controls"],cwd=R,check=True);subprocess.run(["git","push","origin","HEAD"],cwd=R,check=True)
print(json.dumps({"systemclock_lease_sha256":sha(rp),"original_s1_sha256":sha(bp)}))
