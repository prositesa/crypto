"""Preserve the new causal control and release a disjoint required source lease."""
from pathlib import Path
import datetime
import hashlib
import json
import os
import subprocess

R = Path("C:/Users/NSDAA/CRYPTO")
E = R / ".cache/p6-full-closure/canary-schedule-20261113"
A = R / ".claude/worktrees/p6-canary-schedule"
sha = lambda raw: hashlib.sha256(raw).hexdigest()
checkpoint = E / "author-v1/CHECKPOINT_10_AUTO02_BASELINE_FROZEN.json"
assert sha(checkpoint.read_bytes()) == "7ba646e2c4d46084fc550720c1086e7b988c9a42bc95af57a9ae85c066fb2b52"
packet = json.loads(checkpoint.read_bytes())
source = packet["test_source"]
assert sha((A / source["path"]).read_bytes()) == source["sha256"]
for name, pin in packet["fixed_other_six_source_hashes"].items():
    assert sha((A / name).read_bytes()) == pin, name
review = R / ".cache/p6-full-closure/early-portal-20261113/core-private-projection-review-v1/INDEPENDENT_SOURCE_REVIEW.json"
assert sha(review.read_bytes()) == "675e10a2de075fa7f11b4f6ebf3602c5bad31a6c79691e144bda64a2ca406462"
for name, pin in [
    ("author-v1/AUTO02_BASELINE_SOURCE_PROOF.json", packet["source_proof_sha256"]),
    ("author-v1/AUTO02_BASELINE_STATIC01_PASS.json", packet["static_receipt_sha256"]),
]:
    assert sha((E / name).read_bytes()) == pin, name

utc = datetime.datetime.now(datetime.timezone.utc).isoformat()
now = (
    f"ANSWER {utc} TO ROOT / CODEX-P5 / P6 OWNERS: Root-P6 current closure work, SAME four required deliverables and no freeze. "
    "PR185 AUTO02 tests-only new1 checkpoint7ba646e2/test2bab4d51/statice3d2fa85/proof5d6afaed frozen; original24AST and productd477 held. "
    "Genuine two-provider retained-HUMAN/send-await/cancelled-original-Future control UNRUN; Root freezes/PG then NEW1 only, before any product repair. Prior repaired3PASS8de8 and21PASS3511 reused; original3Fad3 preserved. "
    "PR186 Core5903/PGGREEN5/2496/85UNRUN: full4 independent batch675e10a2 OPEN3 source-only. "
    "Sameauthor /root/p6_transport_continuation RUNNING same4 repair plus real controls for primary+postcheckOSError, constructor delegate lookup ordering and directAccountBook.__init__ pin. "
    "No executedRED/cure claimed. Root will freeze/reviewdelta/healthy2 then affected scope. "
    "Pairingcodex/p6-portal-pairing claimfb7/preflightce4 is now RELEASED to /root/p6_acceptance_audit as SOURCE AUTHOR, same4NEW wire/server/tests, existing explicit local1002server/actual1003onlypeer contract. "
    "No shared custody/Core/IMAGE/architecture edits; Root separately owns integration grants. Source/static/checkpoint only; actual native1002/1003/HTTPS/CSRF/SSE/default remainOPEN. "
    "Devicecc5 originalcanonical845 formalFULL6affected52260/PRE-P6-PORTAL-DEVICE-A stillRUNNING; focused22PASS/CLEANe66 and sourceIRa58 retained, original217c/a991failures preserved. "
    "Native R2 completed10checks0 actual628e/Joined7add/handover284e; P5 owns resolver/nativeHTTP and original .3 window/FULLlock. No ordinaryARM/role dispatch by P6. "
    "Finaltrain/fullgates/integratedreview/verifiedmerge/deploy/fullPhase6 remainOPEN. All work/results documented in the existing board; no unrelated feature expansion."
)
summary = (
    "- تستمر متطلبات٦ الأربعة بالتوازي: حُفظ ضابط الاستئناف الجديد قبل تشغيله، "
    "وتُعالج ملاحظات مراجعة القراءة الخاصة في ملفاتها نفسها. أُسند تنفيذ قناة اقتران الأجهزة إلى وكيل مستقل؛ "
    "فحص حفظ الأجهزة الكامل جارٍ، والقبول والدمج والنشر والإغلاق الكامل باقية."
)
rows = {
    "P6 automatic post-signin canary producer": (
        "Codex01a1d35d-6f16 / canary author / win-naji; DRAFT PR185",
        "AUTO02new1 frozen7ba6/test2bab/statice3d2/proof5d6a; old24AST/productd477held, UNRUN before repair. Root PG/new1NEXT. AUTO01repaired3PASS8de8/old21PASS3511/baselinead3 preserved. Fullaffected/backoff/startup/default/full6OPEN.",
    ),
    "P6 Core private account and sign-in projection": (
        "Codex01a1d35d-6f16 / root/p6_transport_continuation / win-naji; DRAFT PR186",
        "5903/PGGREEN5/2496/85UNRUN; integratedsource675eOPEN3. Same4authorACTIVE repair+realcontrols for primaryOSError/constructorlookup/AccountBookctorpin. Healthy2 afterfreeze/deltareview; UNHOOKEDwire/native/default/full6OPEN.",
    ),
    "P6 portal operator pairing Unix transport": (
        "Codex01a1d35d-6f16 / root/p6_acceptance_audit SOURCE AUTHOR / win-naji; codex/p6-portal-pairing",
        "RELEASED same4NEW source afterCorebatch disposition; basecc5/preflightce4/localactual1002server1003onlypeer/originalcustody. Source/static/checkpoint only, no sharedfile/IMAGE edit. Rootarchitecture/native/SSHclient/HTTPS/CSRF/SSE/default/full6OPEN.",
    ),
}
superseded_now = (
    "Current bounded results:",
    "Root-P6 CLAIMS requiredL12",
    "PR185 AUTO01 delta source review",
    "User P6-QUALITY-WITHOUT-FREEZE-20261113 recorded",
    "Root-P6 CLAIMS disjoint Core private",
)
superseded_summary = (
    "- نجحت٢٢ حالة محددة لحفظ الأجهزة",
    "- يستمر ربط الاقتران المطلوب",
    "- إصلاح الاستئناف قيد تشغيل",
    "- نجحت٢١ حالة للمنتج الآلي",
    "- بدأ متطلب قراءة حسابات",
    "- المرحلة٦ مفتوحة: فحص الاختبار اليدوي الكامل",
    "- المحاولة الجديدة استهلكت إذنها",
    "- حُفظت الضوابط السببية الخمسة",
    "- بدأ تنفيذ منتج اختبار آلي",
    "- أُجيزت محاولة النقل المحددة",
    "- حُفظ تسجيل حزمة البوابة",
    "- مراجعة حفظ أجهزة البوابة",
    "- نجحت حالات الاختبار اليدوي الـ١٨",
    "- الاختبار اليدوي اجتاز الفحص السابق",
)

targets = [
    (A, "codex/p6-canary-schedule", True),
    (R / ".claude/worktrees/p6-brain-private-view", "codex/p6-brain-private-view", False),
    (R / ".claude/worktrees/p6-portal-pairing", "codex/p6-portal-pairing", False),
    (R, "main", False),
]
heads = {}
for root, branch, include_control in targets:
    assert not subprocess.check_output(["git", "diff", "--cached", "--name-only"], cwd=root).strip()
    assert not subprocess.check_output(["git", "status", "--porcelain", "--", "docs/HANDOFF.md"], cwd=root).strip()
    assert subprocess.check_output(["git", "branch", "--show-current"], cwd=root, text=True).strip() == branch
    path = root / "docs/HANDOFF.md"
    original = path.read_bytes()
    text = original.decode("utf-8").replace("\r\n", "\n")
    now_marker = "## Now (current entries only)\n"
    summary_marker = "## ملخص للمستخدم (Arabic summary for the user)\n"
    assert text.count(now_marker) == text.count(summary_marker) == 1
    parts = text.split("\n\n")
    parts = [
        part for part in parts
        if not (part.startswith("ANSWER 2026-11-13") and any(token in part for token in superseded_now))
    ]
    text = "\n\n".join(parts)
    lines = [line for line in text.splitlines() if not line.startswith(superseded_summary)]
    for label, (owner, status) in rows.items():
        indexes = [i for i, line in enumerate(lines) if line.startswith("| " + label + " |")]
        if indexes:
            assert len(indexes) == 1
            lines[indexes[0]] = f"| {label} | {owner} | {status} |"
    text = "\n".join(lines) + "\n"
    text = text.replace(now_marker, now_marker + "\n" + now + "\n", 1)
    text = text.replace(summary_marker, summary_marker + "\n" + summary + "\n", 1)
    temporary = path.with_name("." + path.name + ".review-release.tmp")
    assert not temporary.exists()
    temporary.write_text(text, encoding="utf-8", newline="\n")
    assert path.read_bytes() == original
    os.replace(temporary, path)
    names = ["docs/HANDOFF.md"]
    if include_control:
        names.insert(0, source["path"])
    subprocess.run(["git", "add", "--", *names], cwd=root, check=True)
    subprocess.run(["git", "commit", "-m", "Preserve original queue visibility control and release required pairing source"], cwd=root, check=True)
    subprocess.run(["git", "push", "origin", branch], cwd=root, check=True)
    heads[branch] = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=root, text=True).strip()
    if include_control:
        tree = subprocess.check_output(["git", "rev-parse", "HEAD^{tree}"], cwd=root, text=True).strip()
        count = len(subprocess.check_output(["git", "ls-files", "-z"], cwd=root).split(b"\0")) - 1
        assert count == 2495
        freeze = {
            "head": heads[branch], "tree": tree, "count": count,
            "test_source": source, "product_unchanged_d477": True,
            "selector": packet["new_selector"], "new1_runtime": "UNRUN",
        }
        (E / "AUTO02_BASELINE_FREEZE.json").write_text(json.dumps(freeze, indent=2) + "\n", encoding="utf-8", newline="\n")
        (E / "AUTO02_BASELINE1_SELECTORS.json").write_text(json.dumps([packet["new_selector"]], indent=2) + "\n", encoding="utf-8", newline="\n")
print(json.dumps({"state": "RECORDED_AND_PAIR_SOURCE_RELEASED", "heads": heads}, indent=2))
