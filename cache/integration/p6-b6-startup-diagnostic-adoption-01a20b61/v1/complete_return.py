"""Archive the original bounded static run and return the exact carrier source3."""

import hashlib
import importlib.util
import json
from pathlib import Path, PurePosixPath
import re
import subprocess
import sys
import zipfile

C = Path("C:/Users/NSDAA/CRYPTO")
R = C / ".claude/worktrees/p6-phase-join-01a20b61"
A = Path(__file__).parent
P = C / ".cache/p7-claude-provider/continuation-20261124/p7-b6-startup-diagnostic-proposal-20261125"
CODE = "1c6ce335f957223713717f71166d114ab99835e5"
BASE = "73768959738008a3ae79e310128c6d67f3198fbf"
RETURN = "5db8185d1d8c6878578c60db7db053f3e17c8235"
PG = A / "original-bounded-pregate-1c6c"
sha = lambda raw: hashlib.sha256(raw).hexdigest()
git = lambda *args: subprocess.check_output(["git", "-C", str(R), *args])
process = json.loads((PG / "process.json").read_bytes())
assert process["terminal"] and process["exit"] == 0 and process["source_and_tool_held"] and process["head"] == CODE and process["base"] == BASE
assert git("rev-parse", "HEAD").decode().strip() == CODE and not git("status", "--porcelain")
output = (PG / "stdout.txt").read_text(encoding="utf-8")
old_pg = json.loads((P / "PREGATE_F61AEF_BASE_737/RESULT.json").read_bytes())
parse = lambda lines, prefix: json.loads(next(line[len(prefix):] for line in lines if line.startswith(prefix)))
scope_b = parse(output.splitlines(), "PREGATE-AFFECTED ")
scope_a = parse(output.splitlines(), "PREGATE-LEG-A ")
assert scope_b == parse(old_pg["literal_scope_and_markers"], "PREGATE-AFFECTED ")
assert scope_a == parse(old_pg["literal_scope_and_markers"], "PREGATE-LEG-A ")
assert len(scope_b) == 12 and len(scope_a) == 4
report = re.search(r"^MYPY-COMPLETE-REPORT (.+)$", output, re.MULTILINE)
assert report
origin = Path(report.group(1).strip())
assert origin.resolve().parent == (C / ".cache/integration/pregate-reports").resolve()
copy = PG / "complete-mypy-report"
copy.mkdir(exist_ok=False)
for name in ("source.json", "stdout.txt", "stderr.txt"):
    raw = (origin / name).read_bytes()
    (copy / name).write_bytes(raw)
    assert (copy / name).read_bytes() == raw
spec = importlib.util.spec_from_file_location("original_q_for_source3_static", C / "_wf/claude-85437152/qualify.py")
assert spec and spec.loader
q = importlib.util.module_from_spec(spec)
spec.loader.exec_module(q)
archive, digest = q.archive_logs(PG, R, "PG-P6-B6-WORKER-1C6C-20261125")
with zipfile.ZipFile(archive) as saved:
    assert saved.testzip() is None and len(saved.namelist()) == len(set(saved.namelist()))
    members = len(saved.namelist())
    for name in saved.namelist():
        saved.read(name)
pg_result = {"status": "ORIGINAL_FULL_BOUNDED_STATIC_GREEN", "code": CODE, "base": BASE, "Mypy": 3,
             "source_and_tool_held": True, "selected_B": scope_b, "required_A": scope_a, "scope_exact_P7": True,
             "archive": str(archive), "archive_sha256": digest, "unique_CRC_byte_members": members, "runtime_launched": False}
(A / "ORIGINAL-PG-ARCHIVE.json").write_text(json.dumps(pg_result, indent=2) + "\n", encoding="utf-8")
proof = json.loads((A / "ACTUAL-MERGE.json").read_bytes())
source3 = proof["source3"]
assert sha((P / "independent-source-review.json").read_bytes()) == "6485d4432b76645c1bfb3169bbbd5eeaec224a39a40334068eebf51d07fbcc84"
assert sha((P / "independent-return-association-5db8185d.json").read_bytes()) == "739f2720277137e3ec4088c9eee81329a232eb137bf513ef186b406ba1c6f83f"
runtime_raw = (P / "OFFICIAL_RUNTIME_RESULT.json").read_bytes()
assert sha(runtime_raw) == "7571af83cc1ec432c7a3814468b217caa267d34bbd760142b6a93edcc7d0d266"
runtime = json.loads(runtime_raw)
assert runtime["head"] == "f61aef160395fed4664d93942af875241104dca2" and runtime["base"] == BASE
assert runtime["scope"] == "DIAGNOSTIC_NOT_QUALIFYING" and runtime["status"] == "DIAG_GREEN"
assert runtime["summary_body"]["steps"]["pytest-B"]["report"]["outcomes"] == {"passed": 2}
prior_archive = P / "OFFICIAL_RUNTIME_ARCHIVE.zip"
assert sha(prior_archive.read_bytes()) == "ae4e3c90cc0bf4246693c2d264c15f1794a40d5243b4e28d969214bb2f6b4a06"
with zipfile.ZipFile(prior_archive) as saved:
    assert saved.testzip() is None and len(saved.namelist()) == len(set(saved.namelist())) == 8
    assert not any(PurePosixPath(name).name.startswith("bootstrap") and name.endswith(".toml") for name in saved.namelist())
    for name in saved.namelist():
        saved.read(name)
def tree(rev):
    rows = {}
    for line in git("ls-tree", "-r", "-z", rev).split(b"\0"):
        if line:
            obj, name = line.split(b"\t", 1)
            rows[name.decode()] = obj.decode()
    return rows
actual, incoming = tree(CODE), tree(RETURN)
non_doc = {name for name in set(actual) | set(incoming) if not name.startswith("docs/")}
assert all(actual.get(name) == incoming.get(name) for name in non_doc)
assert all(sha(git("show", "HEAD:" + name)) == pin for name, pin in source3.items())
reuse = {"status": "SOURCE_CONTEXT_IDENTICAL_REUSE_NO_RUNTIME_REPLAY", "code": CODE, "incoming": RETURN,
         "original_P7_tested_code": runtime["head"], "all_non_doc_objects_modes_exact_P7_return": len(non_doc),
         "original_DIAG_passed": 2, "original_DIAG_scope": "DIAGNOSTIC_NOT_QUALIFYING", "original_archive_sha256": sha(prior_archive.read_bytes()),
         "original_PG_literal_scope_equal_current": True, "broad_B12_A4_runtime_not_run": True, "source3": source3}
(A / "REUSE-PROOF.json").write_text(json.dumps(reuse, indent=2) + "\n", encoding="utf-8")
note = f"- **P6 B6 WORKER DIAGNOSTIC SOURCE3 FINAL RETURN, 2026-11-25 / p6_default_ca_failure_repair:** RETURN EXCLUSIVELY all3 paths and this carrier to RootP6; no child source/runtime writer remains. Clean CODE{CODE} ordinarily merges returned5db/sourcef61 after pushedclaim050f and terminal normal sync465524 exit1LOCK_HELD; same source3 pins3c29d843/0c831813/ecaa678e and all2884 outside3/docs3 Git objects/modes held, sourceguard45127cdc. All{len(non_doc)} non-doc Git objects/modes exactly match the reviewed/tested P7 return; no code/context delta or reread/replay of unchanged bodies. SAME actual source review6485d443 + return association739f2720 bind actual3; RootP7 explicitly released NEW ecaa to P6. Original FULL bounded preGate vs737 on clean1c6 passed0/Mypy3/fence0 with literal B12/A4 exactly equal P7; archive{digest}/{members}uniqueCRC includes complete3fileMypyreport. Tool scope is NOT runtime credit: known HYG broadB/native not rerun. Original P7 frozen Linux DIAG2PASS/ae4e3c90 remains source-bound ordinary causal evidence only, bytes/CRC8 inspected and reused, not rerun or promoted. Raw HF conflict stages/working and both histories preserved; no other source/Kernel/Source17/Journal/financial/tool/cacheV7prepared body changed. No native/SSH/census/cleanup/TTL or phase/release/deploy acceptance; actual held incidents/cause remain unchanged. Root owns normalfinishsync41049 natural publication; no duplicate sync launched here. Canonical .cache/integration/p6-b6-startup-diagnostic-adoption-01a20b61/v1/SOURCE_DELIVERY.json carries exact head/tree/guards/archive/review/reuse facts.\n\n"
hf = R / "docs/HANDOFF.md"
hf.write_bytes(note.encode() + hf.read_bytes())
subprocess.run([sys.executable, "-I", str(C / "_wf/codex-01a20b61/checked_commit.py"), "--repo", str(R), "--expected-head", CODE,
                "--message", "docs: return integrated reviewed worker diagnostic source3", "--push", "HEAD:codex/p6-phase-join-01a20b61", "docs/HANDOFF.md"], check=True, capture_output=True)
head = git("rev-parse", "HEAD").decode().strip()
assert not git("status", "--porcelain") and git("diff", "--name-only", CODE, head).decode().splitlines() == ["docs/HANDOFF.md"]
assert git("ls-remote", "origin", "refs/heads/codex/p6-phase-join-01a20b61").decode().split()[0] == head
delivery = {"status": "EXPLICIT_SOURCE3_AND_CARRIER_RETURN_TO_ROOT_P6", "head": head, "tree": git("rev-parse", "HEAD^{tree}").decode().strip(),
            "code": CODE, "base": BASE, "incoming": RETURN, "source3": source3, "source_guard_sha256": "45127cdcba1eac75c157170893657cf6ae46c92c8a36e5b0214db8fb13a8d2f0",
            "same_review_sha256": proof["same_review_sha256"], "return_association_sha256": proof["return_association_sha256"],
            "raw_document_stages_archive_sha256": proof["raw_doc_stages_archive_sha256"], "PG": pg_result, "reuse": reuse,
            "source3_all_outside_objects_modes_held": True, "return_docs_only": ["docs/HANDOFF.md"], "active_source_or_runtime_writer": False,
            "new_runtime_native_or_phase_acceptance": False, "finish_sync": "OWNED_BY_ROOT_41049_NO_DUPLICATE"}
raw = (json.dumps(delivery, indent=2) + "\n").encode()
(A / "SOURCE_DELIVERY.json").write_bytes(raw)
print(json.dumps({"head": head, "tree": delivery["tree"], "code": CODE, "delivery_sha256": sha(raw), "PG_archive_sha256": digest, "source_returned": 3, "runtime_replayed": False}))
