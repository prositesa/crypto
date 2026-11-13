"""Record the terminal bounded check on all three current HANDOFF surfaces."""
from pathlib import Path
from datetime import UTC, datetime
import hashlib
import json
import os
import subprocess

R = Path("C:/Users/NSDAA/CRYPTO")
W = R / ".claude/worktrees/p6-current-status-startup"
B = R / ".cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1"
O = B / "root-final007-healthy6-orchestration-v1"
E = B / "root-final007-terminal-handoff-v1"
SOURCE_HEAD = "8c752f706b3be73ca3796de44e55a55dd16a4469"
SOURCE_TREE = "25f538f9ab39dac11e4b99f1e4efed019bb95107"
ENV = dict(os.environ, GIT_OPTIONAL_LOCKS="0")
sha = lambda raw: hashlib.sha256(raw).hexdigest()


def put(path: Path, value: object) -> None:
    with path.open("xb") as output:
        output.write((json.dumps(value, indent=2, ensure_ascii=False) + "\n").encode("utf-8"))


assert (O / "RESULT.json").is_file() and not E.exists()
E.mkdir()
overall_raw = (O / "RESULT.json").read_bytes()
overall = json.loads(overall_raw)
assert overall["head"] == SOURCE_HEAD and overall["tree"] == SOURCE_TREE
assert type(overall["exit"]) is int and overall["scope"] == "DIAGNOSTIC_NOT_QUALIFYING"
pins = json.loads((B / "root-final007-preservation-preflight-v1/SOURCE29.json").read_bytes())
assert len(pins) == 29 and "deploy/router/bootstrap.toml" not in pins
review_path = B / "integrated-review-v1/FINAL_SOURCE_REVIEW.json"
review_raw = review_path.read_bytes()
assert sha(review_raw) == "7fd4600b7a1ece90c55f1a8bd04e5726a9c3a6f300a91b9b828dcf9828b4d473"
review = json.loads(review_raw)
assert review["reviewed_head"] == SOURCE_HEAD and review["reviewed_tree"] == SOURCE_TREE
assert review["status"] == "SOURCE_ONLY_C0" and review["source_findings_open"] == 0
assert review["source_pins_sha256"] == {name: row["sha256"] for name, row in pins.items()}
for name, row in pins.items():
    raw = (W / name).read_bytes()
    assert sha(raw) == row["sha256"] and len(raw) == row["bytes"], name


def run(name: str, args: list[str]) -> bytes:
    command = ["git", "-c", "core.fsmonitor=false", *args]
    with (E / (name + ".stdout.log")).open("xb") as out, (E / (name + ".stderr.log")).open("xb") as err:
        child = subprocess.Popen(command, cwd=W, env=ENV, stdout=out, stderr=err)
        put(E / (name + ".START.json"), {"command": command, "child_pid": child.pid, "workflow_pid": os.getpid()})
        code = child.wait()
    stdout = (E / (name + ".stdout.log")).read_bytes()
    put(E / (name + ".RESULT.json"), {"exit": code, "stdout_sha256": sha(stdout),
                                     "stderr_sha256": sha((E / (name + ".stderr.log")).read_bytes())})
    if code:
        raise SystemExit(code)
    return stdout


assert run("head-before", ["rev-parse", "HEAD"]).decode().strip() == SOURCE_HEAD
assert not run("index-before", ["diff", "--cached", "--name-only"]).strip()
assert not run("status-before", ["status", "--porcelain"]).strip()
pg_path = O / "pregate/RESULT.json"
pg = json.loads(pg_path.read_bytes()) if pg_path.exists() else None
if pg is not None:
    assert pg["head"] == SOURCE_HEAD and pg["tree"] == SOURCE_TREE
    pg_text = f"original default3da pre-gate exit{pg['exit']}/RAW+metadataheld={pg['included_RAW_and_all_metadata_before_after_exact']}"
    pg_text += (f"/affected{len(pg['actual_affected_paths'])}" if pg["exit"] == 0 else "/affected set NOT EMITTED under RED")
else:
    pg_text = "pre-gate has no terminal result; preparation HOLD"
actual = None
if "actual_result_relative" in overall:
    actual_path = R / overall["actual_result_relative"]
    assert actual_path.is_relative_to(O)
    actual_raw = actual_path.read_bytes()
    assert sha(actual_raw) == overall["actual_result_sha256"]
    actual = json.loads(actual_raw)
    assert actual["head"] == SOURCE_HEAD and actual["tree"] == SOURCE_TREE
    assert actual["scope"] == "DIAGNOSTIC_NOT_QUALIFYING" and actual["identity"] == "PROVEN_CLEAN_AND_UNCHANGED"
    runtime_text = (
        "Original845 HEALTHY6 diagnostic actual exit" + str(actual["exit"]) + "/outcomes" + json.dumps(actual["outcomes"], separators=(",", ":"))
        + "/CLEAN/all2513held; actual receipt/raw/strict summary archived, result" + overall["actual_result_sha256"]
    )
else:
    runtime_text = "HEALTHY6 has no qualified strict actual result; do not infer execution/PASS from preparation or outer logs"
status_text = "bounded diagnostic PASS only" if overall["exit"] == 0 else "HOLD/RED; dependent sequence STOPPED"
failure_text = "" if overall["exit"] == 0 else "; original failure " + json.dumps(overall.get("failure"), separators=(",", ":"))
if pg is not None and pg["exit"] != 0:
    failure_text += (
        "; actual stale whole-file Homes e17a5a6ca261 to current c0ede44bfcaa pins in FOUR files: "
        "deploy/router/brain_root_policy.py:96 +tests/unit/deploy/test_brain_clock_daemon_relay.py:53, "
        "test_brain_status_cancel_native.py:47, test_image_context.py:172; 7 diagnostics/4 files. "
        "Root-owned contract/pin scope outside Core lease; no source changes or speculative repin by gate helper"
    )
stamp = datetime.now(UTC).isoformat()
now = (
    "ANSWER " + stamp + " TO ROOT / CODEX-P5 / STARTUP AUTHORS: CURRENTSTARTUP " + status_text + ". Actual source H" + SOURCE_HEAD
    + "/T" + SOURCE_TREE + "/count2513 (protected bootstrap NAME ABSENT via metadata only), Core0073dc5/SBox06a45/MFe43+Root7 "
    "all29 working/committed bytes exact. This result commit changes HANDOFF ONLY, no source/runtime repair. " + pg_text + ". "
    + runtime_text + failure_text + ". Actual frozen AST new5=75functions249literal cases (Core87+SBox100+Root62), "
    "healthy5 plain functions6literal cases incl real original Unix AccountStatusClient positive; role/endpoint/corpus leaves DATA, "
    "not native cohort/production authentication approval. Evidence root-final007-healthy6-orchestration-v1/RESULT.json SHA"
    + sha(overall_raw) + "; HEALTHY selectors4e2b371759421b35c829b714ed3f5983ebfae208052841725fff605bc696dc62, source receipt323009153e. "
    "All earlier source/static/refusal/whole RED evidence and historicalBASE9a928/static5775/old60 remain preserved; "
    "Core current02133e1 own10 staticPASS and old60 AST exact are distinct from current composed and runtime results. "
    "Typed denial only owned CANCELLING/UNKNOWN and actual terminalEOF/HelperSession.close before truthful outputstop; "
    "generic proofloss HOLD, originalEXITED/V1/goldens/grants/caps/deadlines unchanged. "
    "Delegated same Root p6_gate_orchestrator verification wave terminal; NO formal affected or whole gate launched, await Root release. "
    "Original code owner owns any observed source repair; no passed cases replayed. ONE integrated nonauthor SOURCE_ONLY_C0/0sourcefindings "
    "on sameH/T/all29 beforeafter held SEALED in integrated-review-v1/FINAL_SOURCE_REVIEW.json SHA7fd4600b7a1ece90c55f1a8bd04e5726a9c3a6f300a91b9b828dcf9828b4d473; "
    "finite source review only, no runtime/merge/phase acceptance and does not waive actual pre-gate RED. "
    "Timer c9907755/488e remains separate old-input bounded component. DraftPR193 OPEN/DRAFT/noautoMerge, source/current phase NOTaccepted. "
    "STARTUP/default/native/Homes/cohort/portal/VERSION/release/finaltrain/verifiedmerge/deploy/full6 OPEN. "
    "NEXT Root dispositions actual result +final integrated review, assigns any real RED to actual owner, then releases complete affected scope "
    "when ready; preserve exact source/evidence and remaining native/default/portal/release debts. Original syncLOCK_HELD/cachemirrorUNCONFIRMED, no lockbreak."
)
row = (
    "| P6 genuine current-account STARTUP STATUS vertical | RootCodex01a1d35d-6f16 / CoreRunner author10 +SafeBox12 +Root7; "
    "delegated p6_gate_orchestrator same task / win-naji; codex/p6-current-status-startup | " + status_text + "; source8c752f70/tree25f538f9/all29held/2513; "
    + pg_text + ". " + runtime_text + failure_text + ". Final new5 AST75functions249cases; healthy5/6 incl actual Unix client, DATA role leaves. "
    "Docs-only result commit/no source fix. ONE source review7fd4600b SOURCE_ONLY_C0/0findings exactH/T/29 held; no gate waiver. "
    "Core0073dc5/static02133e1/87 +SBox06a100 +Root62; original failures retained. "
    "No formal scope/phase acceptance; NEXT Root result+review disposition/release, actual RED only owner fixes. "
    "VERSION/default/native/cohort/portal/release/finaltrain/merge/deploy/full6 OPEN. Draft[#193](https://github.com/prositesa/crypto/pull/193) OPEN/DRAFT/noautoMerge. |"
)
if overall["exit"] == 0:
    summary = "- نجح الفحص السابق للتشغيل والست حالات السليمة لمسارSTATUS عند الإقلاع على مصدر ثابت، ومنها العميل الأصلي عبرUnix. هذه نتيجة تشخيصية محددة؛ باقي الحالات المتأثرة والمراجعة والتأهيل على الراوتر والتشغيل الافتراضي والبوابة والنشر والقبول الكامل للمرحلة٦ باقية."
elif pg is not None and pg["exit"] != 0:
    summary = "- لم ينجح الفحص السابق للتشغيل لمسارSTATUS عند الإقلاع: أربع ملفات تحمل بصمةHomes القديمة. حُفظ الرفض وثبات المصدر، ولم تُشغّل الحالات الست. المراجعة المصدرية المستقلة مغلقة ضمن نطاقها؛ تصحيح الربط والتشغيل والراوتر والبوابة والنشر والقبول الكامل للمرحلة٦ باقية."
else:
    summary = "- اكتمل تسجيل فحص مسارSTATUS عند الإقلاع مع إخفاق محفوظ، وتوقف التنفيذ التالي دون تعديل شروط المنتج. النتيجة المحددة عندRoot وصاحب الإصلاح؛ باقي الحالات والمراجعة والراوتر والتشغيل الافتراضي والبوابة والنشر والقبول الكامل للمرحلة٦ باقية."
hf = W / "docs/HANDOFF.md"
old = hf.read_bytes()
parts = old.decode("utf-8").split("\n\n")
matches = [i for i, p in enumerate(parts) if p.startswith("ANSWER ") and "CURRENTSTARTUP" in p]
assert len(matches) == 1
parts[matches[0]] = now
lines = "\n\n".join(parts).splitlines()
rows = [i for i, line in enumerate(lines) if line.startswith("| P6 genuine current-account STARTUP STATUS vertical |")]
summaries = [i for i, line in enumerate(lines) if line.startswith("- حُفظ تنفيذSTATUS عند الإقلاع")]
assert len(rows) == len(summaries) == 1
lines[rows[0]], lines[summaries[0]] = row, summary
(E / "HANDOFF.before.md").write_bytes(old)
assert hf.read_bytes() == old
temp = hf.with_name("HANDOFF.md.root-terminal-cas-tmp")
assert not temp.exists()
temp.write_bytes(("\n".join(lines) + "\n").encode("utf-8"))
assert hf.read_bytes() == old
os.replace(temp, hf)
run("stage-handoff", ["add", "--", "docs/HANDOFF.md"])
assert run("staged-paths", ["diff", "--cached", "--name-only"]).decode().splitlines() == ["docs/HANDOFF.md"]
run("commit-handoff", ["commit", "-m", "docs: record frozen startup pre-gate and bounded healthy diagnostics"])
head = run("head-after", ["rev-parse", "HEAD"]).decode().strip()
tree = run("tree-after", ["rev-parse", "HEAD^{tree}"]).decode().strip()
run("push-handoff", ["push", "origin", "HEAD:refs/heads/codex/p6-current-status-startup"])
assert run("remote-after", ["ls-remote", "origin", "refs/heads/codex/p6-current-status-startup"]).decode().split()[0] == head
assert not run("status-after", ["status", "--porcelain"]).strip()
assert all(sha((W / name).read_bytes()) == row["sha256"] for name, row in pins.items())
put(E / "RESULT.json", {"head": head, "tree": tree, "tested_source_head": SOURCE_HEAD,
                        "tested_source_tree": SOURCE_TREE, "orchestration_result_sha256": sha(overall_raw),
                        "integrated_source_review_sha256": sha(review_raw), "review_status": "SOURCE_ONLY_C0",
                        "check_exit": overall["exit"], "source29_unchanged": True, "remote_verified": True,
                        "scope": "DOCS_ONLY_ACTUAL_CHECK_RESULT_NO_PHASE_ACCEPTANCE"})
print(json.dumps({"head": head, "tree": tree, "check_exit": overall["exit"], "source29_unchanged": True,
                  "remote_verified": True, "result_sha256": sha((E / "RESULT.json").read_bytes())}))
