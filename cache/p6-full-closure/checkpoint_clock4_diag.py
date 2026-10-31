from pathlib import Path
import hashlib
import json
import subprocess
import sys

sys.stdout.reconfigure(encoding="utf-8")
root = Path("C:/Users/NSDAA/CRYPTO")
repo = root / ".claude/worktrees/wf_9d669769-6a3-9"
p = root / ".cache/p6-clock4/P6-IR20-PENDING1-f1fd-result.json"
d = json.loads(p.read_text(encoding="utf-8"))
assert hashlib.sha256(p.read_bytes()).hexdigest() == "4c6b44f23bdadf76467d073e58de0a1680f46d4663a074a3fdbb1e0244c56282"
assert d["qualified"] and d["summary"]["steps"]["pytest-B"]["report"]["outcomes"] == {"passed": 1}
b = root / ".cache/p6-full-closure/account-custody-v1/clock-probe-root-first/ephemeral-observer-production-preflight-v1/source5"
p = b / "root-native-wrapper-v1/observer-diagnostic-v1/bound/P6-CLOCK-OBSERVER-DIAG-700533e4bd99/result.json"
assert hashlib.sha256(p.read_bytes()).hexdigest() == "7c842402198d5a2990fc869f5584eaae9f9961442c079befa30a33afa2004bbb"
diag = json.loads(p.read_text(encoding="utf-8"))
assert not diag["qualified"] and diag["diagnostic_capture_complete"] and diag["resources_held"] and diag["driver_cleanup_held"]
current = (
    "- **P6 integrated startup CURRENT CLAIM (ROOT01a187fc / win-naji; 2026-10-31):** Whole6 OPEN, then7 then8; PR48/PR70 DRAFT, no main acceptance/release/deploy. "
    "IR20 repair sourcef1fda1246/2024/ZIP0a1125b5 (Kernel ed092982, Image29dc5eb6 exact KERNEL_SHA companion) actual failedcausal1 now PASS4c6b44f2/log0cb8bc4e, source/ZIP/image identities held/0skip-deselect-error; source reviewe5f7aabf and ROOTf4302b52. Real helper pending keeps same barrier/live process and consumers held, then actual marker+EOF/native bind admits. Old907 causalRED2a50 and original69mixedREDf717 preserved. Bounded source+x86 witness complete; affected fixture qualification and target remain OPEN. "
    "Next fixture plan d9ec34cf is direct20 (barrier18+Home1+composition1), transitive cold23/image1/causal1; no write lease yet, no raw60 blanket semantic reuse. Must use genuine _start_helper and sole Supervisor reaper, no fake group/ready/PID/UID or deleted guards. "
    "Actual observer-only diagnostic7c842402/log614dc6d1 on original700533e4b/2024/ZIPe5b1 captured suppressed context at Probe._step764: observer identity/start-tick tuple differs from held parent base, AFTER authenticated receive/canonical decode, BEFORE domain comparison. Exact field, PRE/POST stage and cause remain UNKNOWN; no OSError/errno. Source/resources/FD/process/mount/stage cleanup held; independent actualreceiptc418488c; qualifiedfalse/no Rootproof/groupUNRUN. No capability/deadline/domain cause inferred. Own observer birth changing procroot metadata is only a hypothesis under read-only diagnosis; no production relaxation. Original7cb9 failure kept. Full actual daemon relay/central reaper/Root death/P0 still unqualified. "
    "R12 PR70 current6135a94d3/source2e29 Context362f/Runtime1e6/testfa026: protected native intent9/currentVERIFYING, actual repair3PASS081d30a9 + prior43 held by callpath/AST, not fresh46. No operational STATUS consumer/factory/DONE_OK/canary. Transport preflight remains cache-only; actual legacy _reports admission users and physicalwork/quiescence/RootEOF debt must be included explicitly. No cleanup receipt may revive locally cancelled/retired session, and CoreEOF alone proves no downstream cleanup. "
    "Whole6 remaining per inventory0c313c0d: STATUS/account.check/signout/canary, minimal authenticated portal+official account metadata, actual approved charter/Receiver/SI9 confirmed export+DB sequence, signed CLI/current wheels/offline image, actual Root/Core1001/1120/cross-container/P0, authoritative gates/mutations/batch review/verified merges/release/deploy/router acceptance. SIZE final split/disposition c2d91773/8b899760 and test-classification debt OPEN; no futureSI12 classifier PASS or flag waiver. Old Root12 hostPYC and Root2 metadata UNQUAL remain preserved, no routine replay. "
    "Fresh Phase5 proof99d820fd: PR66 OPEN/DRAFT0b78 expressly leaves charter.py and Claude handover says SI9 not built; completed ceilings/consent/permissions/key custody credited. Claude85437152 retains5/linux_gate.py. GitHub NOW verifies PR69 MERGED7e3a8ca7 (head7642c585e, merged02:14:31Z), correcting old pending-merge status. Canonical main contains official root-capable test runner and TESTimage0.1.3/root@.3/root2/layers2; never handRoot/RouterOS/product.2 tests. "
    "Canonical AGENTS/readme latest amendment80aa948e requires current-only HANDOFF, no historical/finished task entries; preserve all evidence in Git/cache. Brain854c/SIfef05/RULESebf512 unchanged; later p99 SafeBox5ms/p99.9 6ms does not change CLOCK scope. Import current main through ordinary dependency merge next, preserve source commits and resolve HANDOFF with latest canonical current entries plus ROOT current facts; no gates relabelled after runner dependency. Lean agent rule applies: no further mapping runs; existing author for substantial fixture code and one integrated reviewer only. "
    "Canonical cache/shared memory remain sole owners; ordinary Git pushed. Sync77704 exit1 LOCK_BUSY on live watcher85788; earlier success retained, no lockbreak/deletion override. Cache long-path inventory/mirror INCOMPLETE. No Kimi messages/schedules, paid calls, LIVE, quota or secrets. NEXT integrate verified current main docs/PR69 runner dependency; claim fixture3 repair then direct20+changed transitive scope; diagnose exact observer field and complete real R12 consumer."
)
path = repo / "docs/HANDOFF.md"
before = path.read_bytes()
lines = before.decode("utf-8").splitlines()
values = {
    "- **P6 integrated startup CURRENT CLAIM": current,
    "- 2026-10-30 (ROOT الحالي": "- 2026-10-30 (ROOT الحالي؛ تحديث2026-10-31): السادسة كاملة مفتوحة. نجح شاهد الخدمة الحقيقي بعد إصلاح انتظار الجاهزية؛ تأهيل اختبارات الربط المتأثرة والراوتر باقٍ. تشخيص شاهد الساعة حدد عدم تطابق هوية أو start ticks، والحقل والسبب مجهولان بعد؛ لا قبول Root. مخزن الميثاق وSI9 من الخامسة متبقيان، وأداة اختبار الراوتر Root في #69 اندمجت فعلًا. التالي دمج هذه التبعية ثم إصلاح مدخلات الاختبارات دون تغيير شروط القبول، وإكمال مستهلك STATUS والبوابات والنشر والقبول.",
    "| P6 CLOCK ephemeral observer lifetime |": "| P6 CLOCK ephemeral observer lifetime | ROOT01a187fc / Coreauthor / win-naji; PR48 DRAFT | Sourcef1fda1246 Kernel ed09/Image29dc exact pin; actual IR20 causal1 PASS4c6b44f2/log0cb8 on2024/ZIP0a1125, source/ZIP/imageheld; reviews e5f7+f430. Affected fixture direct20/transitive23+1+causal1 still OPEN, lease pending. Observer diagnostic7c842402/log614dc6d1 exactly identity/start-tick equality764; field/cause unknown, resources/cleanup held, qualifiedfalse/groupUNRUN, independentc418. Original REDs retained. NEXT current main/PR69 ordinary merge then fixture producer repair; fullRoot/target/P0/SIZE/gates/release/whole6 OPEN. |",
    "| P6 Phase5 authority producer dependencies |": "| P6 Phase5 authority producer dependencies | Claude85437152 sourceowner5 / ROOT01a187fc integration6; no takeover | Proof99d820fd and actualPR66 OPEN/DRAFT0b78 leave charter.py; actual approved charter/Receiver+confirmed SI9 export/DB sequence OPEN. Existing ceilings/consent/permissions/key custody credited. PR69 verified MERGED7e3a8ca7/head7642c585e at02:14:31Z; root-capable official test runner on main, TESTimage0.1.3/root@.3 only. ROOT imports dependency by ordinary merge, no Claude/LinuxGate source edits or handRoot/RouterOS/product.2 tests. |",
}
for prefix, value in values.items():
    indexes = [i for i, line in enumerate(lines) if line.startswith(prefix)]
    assert len(indexes) == 1, prefix
    lines[indexes[0]] = value
assert path.read_bytes() == before
path.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
for args in (
    ["git", "add", "docs/HANDOFF.md"],
    ["git", "commit", "-m", "docs(p6): record genuine pending pass and actual observer identity failure"],
    ["git", "push", "origin", "claude/p6-attestd-runkinds"],
):
    subprocess.run(args, cwd=repo, check=True)
print(subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=repo, text=True).strip())
