"""Preserve the leased four-file operator transport, explicitly not accepted."""
from pathlib import Path
import datetime
import hashlib
import json
import os
import re
import subprocess

R = Path("C:/Users/NSDAA/CRYPTO")
W = R / ".claude/worktrees/p6-portal-pairing"
E = R / ".cache/p6-full-closure/early-portal-20261113/pairing-author-v1/checkpoint-002"
sha = lambda raw: hashlib.sha256(raw).hexdigest()
checkpoint = E / "CHECKPOINT.json"
assert sha(checkpoint.read_bytes()) == "58767932e9551c82e260d7faa0ca29ad338a9881046a7ed9a8a2f728c3093a6c"
packet = json.loads(checkpoint.read_bytes())
for name, row in packet["files"].items():
    assert sha((W / name).read_bytes()) == row["sha256"], name
for name, pin in packet["base_original_device5_byte_exact"].items():
    assert sha((W / name).read_bytes()) == pin, name
static = R / packet["static"]["path"]
assert sha(static.read_bytes()) == packet["static"]["sha256"]
utc = datetime.datetime.now(datetime.timezone.utc).isoformat()
now = (
    f"ANSWER {utc} TO ROOT / CODEX-P5: RequiredL12 paired-device operator transport FOURsource frozen58767932/sourceproof4b0ff4c3/static4PASSb3aebd7f, "
    "wire290f/server5df/domainTest304d/dashTest5f42. OriginalDevice5cc5 bytes held; 35domain+16dash=51 literalALLUNRUN. Firstcoherentc1bb/allstaticrefusals preserved, no measuredruntimeRED/cure. "
    "Production gateactualLinuxresUID/GID1002/currentoriginalnativecustody/fixeddataPortal; actualSO_PEERCRED1003 beforedecode andagainbeforeoriginalissue/revoke/private reply, strictlocalv1oneframeEOF/cap1024/1s/4clients+serialmutation. "
    "DistinctsocketFD/pathinodes/acceptedFD-beforeawait/retainedcloseTask/originalprimary/conditionalexact-ownedunlink andlostcommittedreply nointernalreplay. "
    "ComponentUNHOOKED: Rootindependentintegratedsource review/preciseSCOPE-NETimport+calls registrations/currentPG/healthycodec+actualwrongpeer controlsNEXT; no existingpositive1002/1003fixture/native/SSHclient/IMAGE/HTTP/default qualification. "
    "Root lease for architecture integration ONLY tests/architecture/rules/scope_portal.py +test_tripwires.py onthisbranch afteractualfrozenASTfindings; no scanner change/broadexemption/restrictedgrant. Existinggrants/originaltests preserved. "
    "AUTO02repaired1PASS5617/full4running88014; Corehealthy2PASS1ba6/full5running90229; Devicefull6PASS3162db5e. AllPhase6 acceptance/finaltrain/merge/deploy remainsOPEN. "
    "Root HTTPnext and durableverdictpreflights are read-only/currentrequiredscope, notsourceimplementations. Host guessedscannerfilenames/wildcard lookup failedd388 withnosourcemutation, correctedbyrealrgfiles2d4641/actualscannered1b33."
)
summary = "- اكتمل مصدر قناة اقتران الأجهزة بأربعة ملفات ونجحت فحوصه الثابتة؛٥١ حالة تشغيل لم تُنفّذ بعد. المراجعة وربط الصلاحيات المحددة ثم التحقق الفعلي باقية. فحصا الحسابات والاستئناف الكاملان مستمران، والمرحلة٦ مفتوحة."
old_summaries = (
    "- نجح الضابط الفاشل للاستئناف",
    "- حُفظ إصلاح رؤية الطلبات",
    "- نجح فحص حفظ الأجهزة الكامل",
    "- أثبت الضابط المحدد خلل",
    "- حُفظ إصلاح ملاحظات القراءة",
    "- تستمر متطلبات٦ الأربعة",
    "- يستمر ربط الاقتران المطلوب",
    "- نجحت٢٢ حالة محددة",
    "- إصلاح الاستئناف قيد",
)
for root, branch in [(W, "codex/p6-portal-pairing"), (R, "main")]:
    assert not subprocess.check_output(["git", "diff", "--cached", "--name-only"], cwd=root).strip()
    assert not subprocess.check_output(["git", "status", "--porcelain", "--", "docs/HANDOFF.md"], cwd=root).strip()
    names = ["docs/HANDOFF.md"]
    originals = {name: (root / name).read_bytes() for name in names}
    texts = {name: raw.decode("utf-8").replace("\r\n", "\n") for name, raw in originals.items()}
    marker = "## Now (current entries only)\n"
    arabic = "## ملخص للمستخدم (Arabic summary for the user)\n"
    text = texts[names[0]]
    assert text.count(marker) == text.count(arabic) == 1
    lines = [line for line in text.splitlines() if not line.startswith(old_summaries)]
    indexes = [i for i, line in enumerate(lines) if line.startswith("| P6 portal operator pairing Unix transport |")]
    assert len(indexes) == 1
    cells = lines[indexes[0]].split("|")
    cells[3] = " Source4frozen5876/staticsPASSb3ae/51ALLUNRUN/baseDevice5held. RootintegratedIR/exactnetworkregistration/currentPG/firsthealthy+wrongpeerNEXT. ComponentUNHOOKED native1002/1003/SSHclient/IMAGE/HTTPS/CSRF/SSE/default/full6OPEN. "
    lines[indexes[0]] = "|".join(cells)
    text = "\n".join(lines) + "\n"
    text = re.sub("\n{3,}", "\n\n", text)
    texts[names[0]] = text.replace(marker, marker + "\n" + now + "\n", 1).replace(arabic, arabic + "\n" + summary + "\n", 1)
    if root == W:
        for name in ["AGENTS.md", "docs/spec/mistakes-ledger.md"]:
            names.append(name)
            originals[name] = (root / name).read_bytes()
            texts[name] = originals[name].decode("utf-8").replace("\r\n", "\n")
        stop = "## 5. Before you stop (or when a usage limit is near)"
        rule = "- A native Unix listener owns separate socket-FD and pathname identities. Own every accepted descriptor before awaiting, check the actual kernel peer before decoding, mutation and private replies, and retire only exact owned endpoints/descriptors. Cleanup preserves the original primary; a committed lost reply never authorizes internal replay.\n\n"
        assert texts["AGENTS.md"].count(stop) == 1 and rule not in texts["AGENTS.md"]
        texts["AGENTS.md"] = texts["AGENTS.md"].replace(stop, rule + stop, 1)
        texts["docs/spec/mistakes-ledger.md"] += (
            "\n\n### 2026-11-13 Root / Phase6: operator Unix transport ownership before await\n\n"
            "Required L12 four-file source frozen58767932 retains explicit local proposed wire and actual1002server/1003peer-only policy, exact current native custody/clock/entropy, separate listenerFD/path identities, retained acceptedFD/tasks, bounded EOF/deadline/serial mutation, original primary error and conditional owned cleanup. Initial WIPc1bb and source/static refusals001/002/003/005/006 remain preserved; final four-file Ruff/format/strictMypy b3ae pass. All51 runtime cases UNRUN; ordinary-owned FD/path/Task controls supply mechanics DATA only, never actual1002/1003positive or default admission. No SSH/IMAGE/HTTP/architecture grant/source acceptance is implied. Root owns integrated review/exactnetwork registration/gates and final phase qualification.\n"
        )
    for name in names:
        path = root / name
        temporary = path.with_name("." + path.name + ".pairing-source.tmp")
        assert not temporary.exists()
        temporary.write_text(texts[name], encoding="utf-8", newline="\n")
        assert path.read_bytes() == originals[name]
        os.replace(temporary, path)
    staged = [*packet["files"], *names] if root == W else names
    subprocess.run(["git", "add", "--", *staged], cwd=root, check=True)
    subprocess.run(["git", "commit", "-m", "Implement bounded portal operator pairing over a native Unix peer"], cwd=root, check=True)
    subprocess.run(["git", "push", "origin", branch], cwd=root, check=True)
    if root == W:
        head = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=root, text=True).strip()
        tree = subprocess.check_output(["git", "rev-parse", "HEAD^{tree}"], cwd=root, text=True).strip()
        count = len(subprocess.check_output(["git", "ls-files", "-z"], cwd=root).split(b"\0")) - 1
        assert count == 2503
        (E / "ROOT_SOURCE_FREEZE.json").write_text(json.dumps({"head": head, "tree": tree, "count": count, "files": packet["files"], "runtime": "ALL51_UNRUN", "integrated_review": "OPEN", "network_grants": "OPEN"}, indent=2) + "\n", encoding="utf-8", newline="\n")
        print("PAIRING_SOURCE_FREEZE", head, tree, count, flush=True)
print("PAIRING_FROZEN_SOURCE_PRESERVED")
