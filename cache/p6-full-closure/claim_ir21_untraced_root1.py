from pathlib import Path
import hashlib
import json
import subprocess
import sys

sys.stdout.reconfigure(encoding="utf-8")
root = Path("C:/Users/NSDAA/CRYPTO")
repo = root / ".claude/worktrees/wf_9d669769-6a3-9"
base = root / ".cache/p6-full-closure/account-custody-v1/clock-probe-root-first/ephemeral-observer-production-preflight-v1/source5"
p = base / "root-native-wrapper-v1/observer-ir21-positive-v1/READY.json"
sha = lambda path: hashlib.sha256(path.read_bytes()).hexdigest()
assert sha(p) == "7d48be547369ee5d6411cf7f1d7ef15abe8a9d2adce5194a8dfa38b967aac452"
ready = json.loads(p.read_text(encoding="utf-8"))
assert all(sha(p.parent / name) == pin for name, pin in ready["artifact_pins"].items())
assert ready["source"]["head"] == "2e6fcc847452bef8415df886a39b2b3d00e82c96" and ready["control_count"] == 1
assert ready["untraced_positive_path"]["sys_trace_profile_or_production_function_replacement"] is False
assert not subprocess.check_output(["git", "diff", "--cached", "--name-only"], cwd=repo, text=True).strip()
claim = base / "CLAIM-IR21-untraced-positive-root-observer-one.json"
assert not claim.exists()
claim.write_text(json.dumps({
    "format": "p6.IR21-untraced-positive-root-observer-one-claim.v1",
    "owner": "ROOT01a187fc/win-naji",
    "READY_sha256": sha(p), "PREPARED_sha256": ready["prepared_sha256"],
    "source": ready["source"], "execute_argv": ready["execute_argv"],
    "native_function_AST": ready["native_function_AST"],
    "count": 1, "group_or_old_passes_replayed": False,
    "resources": ready["guarded_resources"],
    "source_static_review": "ROOT checked all READY artifacts, source/criticalpins and exact untraced one-control scope; existing source packet review2494ba68 is source-only CLOSED0. Same integrated peer reviewing wrapper; independent review remains required for final batch/merge.",
    "scope": ready["acceptance_limit"],
    "whole64": "31d456a5 is RED61PASS3FAIL, not upgraded by a separate Root primitive. Failed3 repairc43a active in3 named old tests only, all production remains frozen.",
    "next": "Execute exactly once; only positive if full source/ZIP/instrumentation/image/resources AND actual Root/native peer/raw0/EOF/reap/liveness/FD/process/mount/stage cleanup predicates hold. Preserve any failure without guessing cause.",
    "phase_or_merge_ready": False,
}, indent=2) + "\n", encoding="utf-8", newline="\n")
claim_sha = sha(claim)
path = repo / "docs/HANDOFF.md"
before = path.read_bytes()
lines = before.decode("utf-8").splitlines()
at = next(i for i, line in enumerate(lines) if line.startswith("- **P6 integrated startup CURRENT CLAIM"))
lines[at] += f" Untraced Rootobserver1 claim{claim_sha[:8]} published BEFORE exactonce native: READY7d48be54/PREPe41a34ea runner77304389/inner326f5019, originalpositive17inner/6outer helpers/V5/source/stage/caps/deadlines/FD/process/mount/cleanup predicates held; exactfrozen2e6/2028/ZIPcedb/Gateeba only. No diagnostic trace/function replacement/metadata hooks, groupUNRUN/oldRoot2/12 notrequested. Native64 remainsRED31d456a5 with failed3 fixunderclaimc43a, source/integratedreview scope remains bounded."
at = next(i for i, line in enumerate(lines) if line.startswith("| P6 CLOCK ephemeral observer lifetime |"))
lines[at] = lines[at].rstrip()[:-1] + f" Untraced exact2e6 Root1 claim{claim_sha[:8]} READY7d48/PREPe41a now ready once, sameV5 andallstrictguards; no group or oldpass replay. |"
at = next(i for i, line in enumerate(lines) if line.startswith("- 2026-10-30 (ROOT الحالي"))
lines[at] = "- 2026-10-30 (ROOT الحالي؛ تحديث2026-10-31): السادسة مفتوحة. نتيجة64 حالة محفوظة:61 نجاحًا و3 إخفاقات تُصلح محليًا مع حفظ التأكيدات وكود المنتج. حالات هوية /proc الجديدة اجتازت. شاهد Root الحقيقي للإصلاح جاهز للتنفيذ مرة واحدة، بشروط المصدر والعزل والتنظيف الأصلية ودون أدوات التشخيص؛ لا قبول أو نشر كامل بعد. اعتماد مخزن الميثاق وSI9 من الخامسة ما زال متبقيًا."
assert path.read_bytes() == before
path.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
for args in (
    ["git", "add", "docs/HANDOFF.md"],
    ["git", "commit", "-m", "docs(p6): claim exact-source untraced Root observer witness"],
    ["git", "push", "origin", "claude/p6-attestd-runkinds"],
):
    subprocess.run(args, cwd=repo, check=True)
print(json.dumps({"claim_sha256": claim_sha, "head": subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=repo, text=True).strip()}))
