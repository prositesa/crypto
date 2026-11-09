from pathlib import Path
import hashlib,json,subprocess
from datetime import UTC,datetime
R=Path("C:/Users/NSDAA/CRYPTO")
Q=R/".cache/p6-full-closure/native-execution-prerequisites-20261107/operating-consumer-v1/store-health-preflight-v1"
proposal=Q/"STORE_HEALTH_SOURCE_LEASE_PROPOSAL_E11.json"
assert hashlib.sha256(proposal.read_bytes()).hexdigest()=="63ca724e31936e44f1676f685a458a923ce15f8d360cb0fafe900e2cca780a67"
base=subprocess.check_output(["git","-C",str(R/".claude/worktrees/p5-operating-consumer"),"rev-parse","HEAD"]).decode().strip()
assert base.startswith("0d6b66a5c")
lease={
 "grade":"RELEASED_SOURCE_ONLY_P5_S1_AND_TRUTHFUL_STORE_FACTS",
 "author":"E11 same capacity, temporary disjoint claimed branch",
 "base":base,
 "worktree":"C:/Users/NSDAA/CRYPTO/.claude/worktrees/p5-store-health",
 "branch":"codex/p5-store-health",
 "proposal_sha256":"63ca724e31936e44f1676f685a458a923ce15f8d360cb0fafe900e2cca780a67",
 "effective_scope":"P5 plan d89bdc11 S1 line894 +7.8 lines941-943, GLOSSARY DB_CORRUPTION restored/verified and AUDIT_UNWRITABLE writable again. AI available remains HO9-05 Phase9, malformed cycle owner unknown; neither invented.",
 "source_nodes":{
  "src/trader/store/writer_thread.py":["_open actual query quick_check exact[(ok,)] immediately after original open, before migrate; original cleanup/refusal","narrow original health publication/lifetime metadata only if needed"],
  "src/trader/store/connection.py":["__init__ private tri-state/pending-audit metadata","query/execute/executemany original native-error-only observations","transaction original COMMIT/rollback outcome observation","new narrow original actual-audit operation helpers, no caller-positive flag"],
  "src/trader/store/audit_db.py":["append_pending actual fixed audit INSERT observation/staging only","verify original chain failure observation only if needed; canonical SQL/hash/schema/rows/bytes unchanged"],
  "src/trader/store/runtime.py":["NEW short _lifetime metadata snapshot of actual owned Core and any opened Paper writer, no waiting getter/SQL"],
  "src/trader/sys/service/operating_reader.py":["actual Store constructor binding and partial db/audit facts only; prior no-store behavior stays unknown"],
  "src/trader/sys/service/execution_bootstrap.py":["_restore_inputs actual same store= keyword only"],
  "src/trader/sys/service/runtime_inputs.py":["existing native operating guard retained Store/Clock/actual Core repository owner join only, preserve Root refusal-only per-use guard and unknown port"],
 },
 "new_whole_tests":["tests/unit/store/test_native_store_health.py","tests/unit/service/test_native_store_operating.py"],
 "precise_constraints":[
  "No blanket risk/inputs.py lease; current7bb optional guard/two per-use calls/RepositoryClock body and metadata remain exact.",
  "No in-process integrity recovery/probe/background loop in this slice. Actual close/reopen quick_check+original audit.verify+existing startup grade committed write is the integrity recovery path. Ordinary later append cannot clear known integrity/chain failure.",
  "Audit write unavailability may clear only after an actual same-owner fixed audit INSERT plus successful physical COMMIT (autocommit preserved). Pending insert, rollback, generic successful SELECT/transaction, prefix availability or a caller staging call is never positive.",
  "Observe native sqlite_errorcode before swallowed errors; integrity CORRUPT/NOTADB separated from audit write refusal. Auth/constraint/model/owner error never becomes physical db corruption. Unknown remains unknown.",
  "Do not accept public healthy booleans or a supplied health DTO. Original fixed INSERT and actual held connection/transaction supply outcomes; metadata getter confers no future-write guarantee or financial permission.",
  "Synchronous operating reader does no SQL/call/run/future wait; short lifetime snapshot retains original Store/Clock/current writer identities. Close/replacement/missing required owner returns unknown or false. Healthy Core alone is not full PAPER default acceptance.",
  "NativeOperatingReader optional Store owner is authenticated before lookup and again by existing per-use guard. Same real bootstrap Store/Clock/Core repository owner, no arbitrary repository-to-Store callback.",
  "No changes to Store schema/ledger/math/canonical audit bytes/waits/authorizer/Root holder algorithms/AI policy/default favorable facts.",
  "Actual control fixture must prove original Store reopening accepts its specific constraint-damaged image before claiming causal baseline; a new extra table could itself trigger original schema refusal. HOST memory SQLite feasibility is not native baseline.",
  "E11 READ dcd and Root Operating0d6 remain frozen; new claimed worktree only. UID five JOURNAL files and Claude SI9/frozen train untouched.",
 ],
 "execution":"E11 claim+commit+normal sync before source, preserve LOCK_HELD if reported, source inverses/statics/current PG and ONE independent integrated review; Root serial native only, no source acceptance from HOST/reference. Existing40/44/29 reused only if actual inputs held.",
 "remaining":"PAPER full composition, actual AAL/malformed producers, actual approved ENTRY/ACK/fill/TWAP/default, full current gates/verified merge/deploy/phase acceptance OPEN."
}
p=Q/"ROOT_STORE_HEALTH_SOURCE_LEASE.json";p.write_text(json.dumps(lease,indent=2)+"\n",encoding="utf-8",newline="\n")
sha=hashlib.sha256(p.read_bytes()).hexdigest();stamp=datetime.now(UTC).strftime("%Y-%m-%d %H:%M UTC")
h=R/"docs/HANDOFF.md";old=h.read_text(encoding="utf-8")
answer=f"ANSWER {stamp} TO E11/UID/RECON/CLAUDE/ROOT: RELEASE E11 actual P5 Store S1/integrity/audit facts SOURCE ONLY under ROOT_STORE_HEALTH_SOURCE_LEASE SHA{sha} at operating-consumer-v1/store-health-preflight-v1. Exact seven-file nodes plus NEW2 whole tests on temporary codex/p5-store-health from Root0d6; claim+sync before coding. Real S1 quick_check before migrate, actual fixed audit INSERT+physical COMMIT outcomes and metadata-only original Store/Clock/owner reader; no pending/rollback/prefix/caller flag as healthy. Integrity recovery only real close/reopen+check+verify+existing startup committed write; no new probe loop/in-process recovery. Core/PAPER distinction and AI HO9/malformed unknown explicit. Root current operating scope review and READ7 native continue; UID genuine JOURNAL/Recon corrected7/Claude SI9+7F disjoint."
new=old.replace("## Now (current entries only)\n","## Now (current entries only)\n\n"+answer+"\n",1)
row=f"| P5 native Store integrity and audit operating facts | E11 source / Root review+native / win-naji | SOURCE LEASE RELEASED {sha}; temporary codex/p5-store-health from0d6, exact seven-file nodes+NEW2controls. Actual S1 quick_check, native audit INSERT/COMMIT/failure/reopen recovery and metadata-only genuine Store consumer. No source yet, claim+sync first. No AAL/malformed invention; currentPAPER/default/fullgates/review/merge/deploy/phase OPEN. |"
anchor="|---|---|---|"
assert anchor in new
new=new.replace(anchor,anchor+"\n"+row,1)
assert h.read_text(encoding="utf-8")==old
h.write_text(new,encoding="utf-8",newline="\n")
subprocess.run(["git","add","docs/HANDOFF.md"],cwd=R,check=True)
subprocess.run(["git","commit","-m","Release actual Store integrity and committed audit fact implementation"],cwd=R,check=True)
subprocess.run(["git","push","origin","HEAD"],cwd=R,check=True)
print(json.dumps({"lease":str(p),"sha256":sha,"base":base}))
