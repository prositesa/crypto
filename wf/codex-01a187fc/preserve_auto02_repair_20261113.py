"""Review and preserve the exact measured queue-visibility repair."""
from pathlib import Path
import ast
import datetime
import hashlib
import json
import os
import subprocess

R = Path("C:/Users/NSDAA/CRYPTO")
W = R / ".claude/worktrees/p6-canary-schedule"
E = R / ".cache/p6-full-closure/canary-schedule-20261113"
sha = lambda raw: hashlib.sha256(raw).hexdigest()
checkpoint = E / "author-v1/CHECKPOINT_12_AUTO02_REPAIR_FROZEN.json"
assert sha(checkpoint.read_bytes()) == "ef6c889c58021c31b5ea26e7f7007598abd39ae3e551df808d32e607aef12587"
packet = json.loads(checkpoint.read_bytes())
name = packet["source"]["path"]
raw = (W / name).read_bytes()
assert sha(raw) == packet["source"]["sha256"]
for path, pin in packet["fixed_other_six_sources"].items():
    assert sha((W / path).read_bytes()) == pin
for relative, pin in [
    ("author-v1/AUTO02_REPAIR_SOURCE_PROOF.json", packet["source_proof_sha256"]),
    ("author-v1/AUTO02_REPAIR_STATIC01_PASS.json", packet["static_receipt_sha256"]),
]:
    assert sha((E / relative).read_bytes()) == pin
original = subprocess.check_output(["git", "show", "d4774afabc5fdbe31c218eafe412ed632a641e12:" + name], cwd=W)
addition = """        visible = {
            row[3].job.request.request_id
            for row in runtime._queue  # noqa: SLF001 -- Observe the actual published native heap, never a second ownership index.
        }
        visible.update(runtime._pending)  # noqa: SLF001 -- A send-in-progress row remains visible through its actual pending owner.
        if not runtime._queued <= visible:  # noqa: SLF001 -- The original sweep may temporarily retain deferred rows outside the heap.
            # Unknown hidden ownership is busy until the native owner publishes
            # its final queue and emits the existing notification.
            return True
"""
text = raw.decode("utf-8")
assert text.count(addition) == 1
assert text.replace(addition, "", 1).encode("utf-8") == original
before_ast = ast.parse(original.decode("utf-8"))
after_ast = ast.parse(text)
owner = next(node for node in after_ast.body if isinstance(node, ast.ClassDef) and node.name == "AutomaticCanaryOwner")
busy = next(node for node in owner.body if isinstance(node, ast.FunctionDef) and node.name == "_busy")
assert [type(node).__name__ for node in busy.body[1:4]] == ["Assign", "Expr", "If"]
del busy.body[1:4]
assert ast.dump(after_ast, include_attributes=False) == ast.dump(before_ast, include_attributes=False)
runtime = (W / "src/trader/agent/brain/runtime.py").read_text(encoding="utf-8")
assert "if queue_retired and self._canary_event is not None:\n                    self._canary_event.set()" in runtime
utc = datetime.datetime.now(datetime.timezone.utc).isoformat()
review = {
    "status": "CLOSED0_SOURCE_DELTA_REVIEW_ONLY",
    "reviewer": "Root01a1d35d-6f16; separate source author /root/canary_context_author",
    "checkpoint_sha256": sha(checkpoint.read_bytes()),
    "source_sha256": sha(raw),
    "exact_whole_original_byte_and_AST_inverse": True,
    "analysis": [
        "Only three ephemeral statements observe real published heap request IDs and original pending dictionary keys. Original _queued containment gap conservatively holds all unattempted consideration during ambiguous native ownership; no provider is guessed.",
        "No await, mutation of runtime ownership, queue reorder, Future completion or new persistent index is introduced. Original watchers and per-provider debt/heap predicate are exact on complete visibility.",
        "Interleaving requires native _one send await while target is local retained. Existing native sweep then retires dispatched row, republishes final heap and emits original event; current guard resumes through the original wake without polling/retry.",
        "Actual original baseline9b73 measured first final admitted=True only after original four-call bookkeeping and real cancelled-row retirement. Seen final oracle was not reached; repair runtime is UNRUN.",
    ],
    "preserved": packet["fixed_other_six_sources"],
    "not_accepted": "Runtime repaired1, full affected/current final train, backoff/echo/startup STATUS, native/default/phase",
}
review_path = E / "AUTO02_ROOT_INDEPENDENT_DELTA_REVIEW.json"
assert not review_path.exists()
review_path.write_text(json.dumps(review, indent=2) + "\n", encoding="utf-8", newline="\n")
review_sha = sha(review_path.read_bytes())
now = (
    f"ANSWER {utc} TO ROOT / CODEX-P5: AUTO02 sameowner sourceonlyrepair frozenef6c889c/schedulea922/statice9c8/inverse9517; "
    f"Rootnonauthor deltaIR{review_sha} CLOSED0_SOURCE_ONLY. Only3 new_busy statements compare originalqueued IDs vs actualheap+pending; hiddenownership holds until existing originalfinalqueue event. "
    "Wholeolddd98 byte+AST inverse/rootverified; Runtime7279/all25tests2bab/other5filesBYTEFIXED. No persistentindex/provider guess/queueorder/poll/retry/seen/debit/refund/default/currentness change. "
    "Originalnew1baseline9b73 1F0P/CLEAN/all2495 afterall4accounting preserved, onlyadmittedTrue finalmeasured/seenfinalUNREACHED. Repaired1UNRUN. "
    "Root currentPG then originalfailed1, formalactualaffected4 later/finaltrain; no old21+3replay absent affectedfullqualification. "
    "Echo/backoff/startup/versionSTATUS7d516sourceproposal remainsUNIMPLEMENTED. Deviceformal6PASS3162db5e; Corehealthy2PASS1ba6/full5running90229; Pair4sourcecontinues. Full6OPEN."
)
for root, branch in [(W, "codex/p6-canary-schedule"), (R, "main")]:
    assert not subprocess.check_output(["git", "diff", "--cached", "--name-only"], cwd=root).strip()
    assert not subprocess.check_output(["git", "status", "--porcelain", "--", "docs/HANDOFF.md"], cwd=root).strip()
    names = ["docs/HANDOFF.md"]
    originals = {path: (root / path).read_bytes() for path in names}
    texts = {path: value.decode("utf-8").replace("\r\n", "\n") for path, value in originals.items()}
    marker = "## Now (current entries only)\n"
    arabic = "## ملخص للمستخدم (Arabic summary for the user)\n"
    assert texts[names[0]].count(marker) == texts[names[0]].count(arabic) == 1
    lines = texts[names[0]].replace(marker, marker + "\n" + now + "\n", 1).splitlines()
    indexes = [i for i, line in enumerate(lines) if line.startswith("| P6 automatic post-signin canary producer |")]
    assert len(indexes) == 1
    cells = lines[indexes[0]].split("|")
    cells[3] = f" AUTO02sourceef6c/a922/staticPASS e9c8/RootdeltaIR{review_sha[:8]}CLOSED0 sourceonly; Runtime7279/tests2babfixed. Actual9b73baseline1F preserved, currentPG/repaired1NEXT. Old21+3PASS retained. Echo/backoff/startup/native/default/finaltrain/full6OPEN. "
    lines[indexes[0]] = "|".join(cells)
    texts[names[0]] = ("\n".join(lines) + "\n").replace(arabic, arabic + "\n- حُفظ إصلاح رؤية الطلبات المؤجلة بعد نجاح الفحوص الثابتة والمراجعة المصدرية؛ التالي تشغيل الضابط الفاشل نفسه. ميزانية المكالمات وترتيبها والاختبارات الأصلية محفوظة، والقبول الكامل باقٍ.\n", 1)
    if root == W:
        for path in ["AGENTS.md", "docs/spec/mistakes-ledger.md"]:
            names.append(path)
            originals[path] = (root / path).read_bytes()
            texts[path] = originals[path].decode("utf-8").replace("\r\n", "\n")
        stop = "## 5. Before you stop (or when a usage limit is near)"
        rule = "- " + packet["rule_text"] + "\n\n"
        assert texts["AGENTS.md"].count(stop) == 1 and rule not in texts["AGENTS.md"]
        texts["AGENTS.md"] = texts["AGENTS.md"].replace(stop, rule + stop, 1)
        texts["docs/spec/mistakes-ledger.md"] += (
            "\n\n### 2026-11-13 Root / Phase6: native local-retained queue visibility during send await\n\n"
            "AUTO02 baseline ed005/new1 fails only final captured admitted_while_hidden after genuine two-provider protected publication, actual original Future cancellation callback, four complete accounted calls and real cancelled-row retirement. Actual9b73 is 1FAIL0PASS/CLEAN/all2495; strict zero-pass finding remains. The separate final seen assertion was UNREACHED. Repair a922 adds only three ephemeral _busy statements comparing original queued IDs with actual published heap+pending. Unknown native ownership holds until existing finalqueue notification, without duplicate ownership/provider guesses/poll/retry/queue changes/debit/refund. Whole olddd98 byte+AST inverse holds; Runtime7279/all25test2bab unchanged. Source/static review closes exact condition only; repaired1/affected/native/finaltrain/phase are UNRUN/OPEN here. Broader echo/backoff/startupSTATUS proposal7d516 remains unimplemented.\n"
        )
    for path in names:
        target = root / path
        temporary = target.with_name("." + target.name + ".auto02-repair.tmp")
        assert not temporary.exists()
        temporary.write_text(texts[path], encoding="utf-8", newline="\n")
        assert target.read_bytes() == originals[path]
        os.replace(temporary, target)
    staged = [name, *names] if root == W else names
    subprocess.run(["git", "add", "--", *staged], cwd=root, check=True)
    subprocess.run(["git", "commit", "-m", "Hold automatic canary while native queued ownership is unpublished"], cwd=root, check=True)
    subprocess.run(["git", "push", "origin", branch], cwd=root, check=True)
    if root == W:
        head = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=root, text=True).strip()
        tree = subprocess.check_output(["git", "rev-parse", "HEAD^{tree}"], cwd=root, text=True).strip()
        freeze = {"head": head, "tree": tree, "count": 2495, "source": packet["source"], "independent_delta_review_sha256": review_sha, "repaired1": "UNRUN"}
        (E / "AUTO02_REPAIR_FREEZE.json").write_text(json.dumps(freeze, indent=2) + "\n", encoding="utf-8", newline="\n")
        print("AUTO02_REPAIR_SOURCE_FREEZE", head, tree, review_sha, flush=True)
print("AUTO02_REPAIR_PRESERVED")
