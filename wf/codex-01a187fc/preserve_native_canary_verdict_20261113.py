"""Preserve the frozen native verdict producer without claiming compatibility."""
from pathlib import Path
import datetime
import hashlib
import json
import os
import subprocess

R = Path("C:/Users/NSDAA/CRYPTO")
W = R / ".claude/worktrees/p6-canary-verdict"
E = R / ".cache/p6-full-closure/canary-verdict-20261113"
sha = lambda raw: hashlib.sha256(raw).hexdigest()
checkpoint = E / "author-v1/CHECKPOINT_02_FINAL_FROZEN.json"
assert sha(checkpoint.read_bytes()) == "735e89982477b2f983d1e4b28ba0bdfeb94cfaa7dab6ff3d84d85759338c9b15"
packet = json.loads(checkpoint.read_bytes())
for name, pin in packet["sources"].items():
    assert sha((W / name).read_bytes()) == pin, name
for name, key in [
    ("FINAL_STATIC_RECEIPT.json", "static_receipt_sha256"),
    ("SOURCE_INVERSE01.json", "source_inverse_sha256"),
    ("FINAL_SOURCE_GUARD_PROOF.json", "guard_proof_sha256"),
    ("NEW_LITERAL_SELECTORS.json", "selectors_sha256"),
]:
    assert sha((E / "author-v1" / name).read_bytes()) == packet[key], name
utc = datetime.datetime.now(datetime.timezone.utc).isoformat()
now = (
    f"ANSWER {utc} TO ROOT / CODEX-P5 / P6 OWNERS: NativeCANARY_VERDICT exact8 source frozen735e8998/static8PASS3840f6fe/inverse3d1e/guardd6f1/selectorsb405; actual39literalALLUNRUN. "
    "Recordsf51a/Runtimeb735/history9ed6; newCANARY_VERDICTv1/reader7/25pairs links actualoriginaldispatch+AiCall hashes andnativecompleted_probe verdict, never PROBE NOT_CHECKED/OK or ProviderState adjacency inference. "
    "OriginalAiCall completion-observation UTC reused, no newpostfenceClockread; allnewpostbranchresolution/model/append failures latch_broken andbare-raiseoriginal. "
    "Exactfiveoriginalwholefilebyte+ASTinverse/old17goldens/oldprobe_current/_one/_expire/cancel andoriginalbusiness/currentness/debt/receiptAiCallhash held. Newnativejournalhistory validatesordereduniquejoins andqualifyingnativeInvocation/HUMANscope; missingverdictUNKNOWN neverrestoredReady. "
    "Sourceonly: immutableoldreader6vocabularynegative isDATA, not deployedcompiledreader/rollbackacceptance. Actualrelease/cohortreaderbindingOPEN beforewriterdeployment; capabilitydigestalonegrantsnothing. "
    "Rootpreserves8+rule/ledger SAMEcommit; /root/p6_transport_continuation NONAUTHOR integrated8review NEXT thencurrentPG/healthyfirst2/39/affectedconsumers, no knownCODEC/nativeresult yet. "
    "Auto2ddoriginalformal4PASS7634/46ec; Corec63formal5PASS7699/7c948; Devicecc5formal6PASS3162/db5e allboundedscopes, notPhase6closure. "
    "Pair187sourceIRv2dde7OPEN2+Root2permissionclosedsourceonly; samePairauthor tests-only2controlsactive/allold51+productfixed; HTTP4 coherentc205 savedpendingimmediatePairownerrepair. "
    "Samecanaryauthor nowREADONLY genuinecurrentstartup/versionSTATUS/nativecounterpart preflight; no implementation/replayedoldloginpermission. P5original .3window andIMAGE/app ownershipheld. "
    "AllfullPhase6/default/gates/finaltrain/verifiedmerge/deployremainOPEN."
)
for root, branch in [(W, "codex/p6-canary-verdict"), (R, "main")]:
    assert not subprocess.check_output(["git", "diff", "--cached", "--name-only"], cwd=root).strip()
    assert not subprocess.check_output(["git", "status", "--porcelain", "--", "docs/HANDOFF.md"], cwd=root).strip()
    docs = ["docs/HANDOFF.md"]
    old = {name: (root / name).read_bytes() for name in docs}
    texts = {name: raw.decode("utf-8").replace("\r\n", "\n") for name, raw in old.items()}
    marker = "## Now (current entries only)\n"
    arabic = "## ملخص للمستخدم (Arabic summary for the user)\n"
    assert texts[docs[0]].count(marker) == texts[docs[0]].count(arabic) == 1
    lines = texts[docs[0]].replace(marker, marker + "\n" + now + "\n", 1).splitlines()
    indexes = [i for i, line in enumerate(lines) if line.startswith("| P6 native durable canary verdict |")]
    assert len(indexes) == 1
    cells = lines[indexes[0]].split("|")
    cells[3] = " Exact8frozen735e/static8PASS3840/inverse3d1e/guardd6f1; nativeV1/reader7+orderedoriginalhashjoin,39ALLUNRUN. NonauthorCoreagent integrated8review/currentPG/healthy2/39/affectedNEXT. Actualreader-release/rollbackbinding/backoff/startup/native/default/full6OPEN. "
    lines[indexes[0]] = "|".join(cells)
    texts[docs[0]] = ("\n".join(lines) + "\n").replace(arabic, arabic + "\n- حُفظ مصدر سجل نتيجة الفحص الأصلية وفحوصه الثابتة ناجحة؛٣٩ حالة تشغيل تنتظر المراجعة والتحقق. السجل لا يعيد الجاهزية بعد التعطل، وتوافق الإصدار والنشر وبقية متطلبات٦ باقية.\n", 1)
    if root == W:
        for name in ["AGENTS.md", "docs/spec/mistakes-ledger.md"]:
            docs.append(name)
            old[name] = (root / name).read_bytes()
            texts[name] = old[name].decode("utf-8").replace("\r\n", "\n")
        stop = "## 5. Before you stop (or when a usage limit is near)"
        rule = "- " + packet["rule_text_for_root"] + "\n\n"
        assert texts["AGENTS.md"].count(stop) == 1 and rule not in texts["AGENTS.md"]
        texts["AGENTS.md"] = texts["AGENTS.md"].replace(stop, rule + stop, 1)
        texts["docs/spec/mistakes-ledger.md"] += (
            "\n\n### 2026-11-13 Root / Phase6: durable native canary disposition and post-acceptance failure\n\n"
            "Native PROBE AiCall remains NOT_CHECKED, so echoed historical output or ProviderState.OK cannot reset an actual acceptance chain. Frozen735e adds correlated CANARY_VERDICT/v1 and reader7 while old pair order/goldens/record bodies remain exact. It records the completed original native branch, reuses the actual AiCall completion observation and latches availability/bare-rethrows any new post-branch reference/model/append error. Five-original-file whole byte/AST inverse3d1e and guardproofd6f1 hold; all8 statics3840 pass. Historical accepted rows never restore live canaries/current STATUS or physical debt retirement; missing verdict UNKNOWN. All39 runtime UNRUN here. The old reader6 vocabulary test is DATA, not installed-reader qualification; actual reader cohort/release/rollback binding stays OPEN before deployment. No backoff/startup producer/phase acceptance is implied; original firstWIPe2b4/static refusals retained.\n"
        )
    for name in docs:
        path = root / name
        temporary = path.with_name("." + path.name + ".canary-verdict.tmp")
        assert not temporary.exists()
        temporary.write_text(texts[name], encoding="utf-8", newline="\n")
        assert path.read_bytes() == old[name]
        os.replace(temporary, path)
    staged = [*packet["sources"], *docs] if root == W else docs
    subprocess.run(["git", "add", "--", *staged], cwd=root, check=True)
    subprocess.run(["git", "commit", "-m", "Persist original native canary disposition with exact journal correlations"], cwd=root, check=True)
    subprocess.run(["git", "push", "origin", branch], cwd=root, check=True)
    if root == W:
        head = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=root, text=True).strip()
        tree = subprocess.check_output(["git", "rev-parse", "HEAD^{tree}"], cwd=root, text=True).strip()
        count = len(subprocess.check_output(["git", "ls-files", "-z"], cwd=root).split(b"\0")) - 1
        assert count == 2498
        (E / "ROOT_SOURCE_FREEZE.json").write_text(json.dumps({"head": head, "tree": tree, "count": count, "sources": packet["sources"], "runtime": "ALL39_UNRUN", "integrated_review": "OPEN", "actual_reader_release": "OPEN"}, indent=2) + "\n", encoding="utf-8", newline="\n")
        print("CANARY_VERDICT_SOURCE_FREEZE", head, tree, count, flush=True)
print("NATIVE_CANARY_VERDICT_SOURCE_PRESERVED")
