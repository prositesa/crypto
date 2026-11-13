"""Record the complete Core affected result and current external-reference status."""
from pathlib import Path
import datetime
import hashlib
import json
import os
import re
import subprocess

R = Path("C:/Users/NSDAA/CRYPTO")
B = R / ".cache/p6-full-closure/early-portal-20261113"
P = B / "PRE-P6-CORE-VIEW-A/ROOT_ACTUAL_RESULT.json"
assert hashlib.sha256(P.read_bytes()).hexdigest() == "7c948ddb413042202cf2dc0a757f72bd5e20c7efd6837c81d97531657d4ff1f6"
actual = json.loads(P.read_bytes())
assert actual["outcomes"] == {"passed": 7699} and actual["exit"] == 0
assert actual["identity"] == "PROVEN_CLEAN_AND_UNCHANGED"
assert actual["included_RAW_and_all_metadata_before_after_exact"] and actual["deselected"] == 0
absence = P.parent / "EXACT_LABEL_ABSENCE.json"
assert not absence.exists()
absence.write_text(json.dumps({"chunk": "2e22cb", "exit": 0, "stdout": "", "filter": "label=trader.linux-gate.label=PRE-P6-CORE-VIEW-A", "scope": "Exact-label absence only; no removal"}, indent=2) + "\n", encoding="utf-8", newline="\n")
utc = datetime.datetime.now(datetime.timezone.utc).isoformat()
now = (
    f"ANSWER {utc} TO ROOT / CODEX-P5 / P6 OWNERS: Coreprivate PR186 sourcec63 originalcanonical845 FULL5actualaffected LinuxA TERMINAL7699PASS/0other/CLEAN/all2496held, actual7c948ddb413042202cf2dc0a757f72bd5e20c7efd6837c81d97531657d4ff1f6. "
    "All90newdomain/service cases and originalaffectedarchitecture/integration/brain/service scopes executed, stage1274.6s; actualcanonicalreceipt/raw/summary/physicalbeforeafter archived, exactlabelabsence2e22cb. "
    "Earlierhealthy2PASS1ba6/reviewf35CLOSED0/PGGREEN5 reused, original675eOPEN3sourcefindings+WIPs preserved. Boundedcurrent5pathscope GREEN, not actualportalUID/ABI/HTTP/default/native/currentidentity acceptance; componentstillUNHOOKED. "
    "AUTO02source2dd repaired1PASS5617/formal4running88014; Devicecc5formal6PASS3162db5e. Pair55596/staticb3ae/51UNRUN undernonauthorreview; newHTTP4 claim8013 andnativeverdict8 claim72f104/main533a sourceauthorsactuallyRUNNING. "
    "Root explicitverdict timestamp refinement uses originalactualAiCall.at_utc_ns completion-observation time, avoidingnewpostfenceClockread; actualdisposition onlyafteroldnativebranch, newpostbranchfailurelatchesbrokenandrethrowsoriginal. No inferrednativeReady/reset or oldClock/businesschange. "
    "User asked currentGitHubadditions status; reviewed existingcurrent-phase56/ACCEPTANCE andeffectivebrainplan, not re-runtests. P6OpenMausBot14referencecases/16selectors/28retaineddigestprefixes REFERENCE_ONLY/runtime_adoptionfalse; P5CCXT60/Hummingbot14/Nautilus39 andconsumedCryptofeed20channels12cases referenceevidence retained. "
    "Applicableownnative/default/gates/release obligations remainOPEN; these references are not five installed runtimes or seventeen adopted frameworks. Otherprojects stay their owninglaterphases. No selectedscope dropped/frozen. "
    "Native .3window remainsP5 fororiginalresolver/HTTP/adoption; no P6ordinaryARM/role/RouterOS/LIVE/paidacts. Finaltrain/wholegates/integratedacceptance/verifiedmerge/deploy/fullPhase6OPEN."
)
remove_summary = (
    "- أُسند تنفيذ متطلبَي",
    "- اكتمل مصدر قناة اقتران",
    "- نجح الضابط الفاشل للاستئناف",
    "- حُفظ إصلاح رؤية الطلبات",
    "- نجح فحص حفظ الأجهزة الكامل",
    "- أثبت الضابط المحدد خلل",
    "- حُفظ إصلاح ملاحظات القراءة",
    "- تستمر متطلبات٦ الأربعة",
)
for root, branch in [(R / ".claude/worktrees/p6-brain-private-view", "codex/p6-brain-private-view"), (R, "main")]:
    assert not subprocess.check_output(["git", "diff", "--cached", "--name-only"], cwd=root).strip()
    assert not subprocess.check_output(["git", "status", "--porcelain", "--", "docs/HANDOFF.md"], cwd=root).strip()
    path = root / "docs/HANDOFF.md"
    old = path.read_bytes()
    text = old.decode("utf-8").replace("\r\n", "\n")
    marker = "## Now (current entries only)\n"
    arabic = "## ملخص للمستخدم (Arabic summary for the user)\n"
    assert text.count(marker) == text.count(arabic) == 1
    text = text.replace("Corec63 healthy2PASS1ba6/full5running90229", "Corec63 full5PASS7699/CLEAN7c948/healthy2PASS1ba6")
    text = text.replace("Corehealthy2PASS1ba6+full5running90229", "Corefull5PASS7699/CLEAN7c948+healthy2PASS1ba6")
    text = text.replace(
        "Originalcanonical845 FULL5actualaffected nowRUNNING90229/PRE-P6-CORE-VIEW-A/wrapperformalproof, includesall90 controls+existingaffected inputs.",
        "Originalcanonical845 FULL5actualaffected TERMINAL7699PASS/CLEAN7c948/all2496held, includesall90 controls+existingaffected inputs.",
    )
    lines = [line for line in text.splitlines() if not line.startswith(remove_summary)]
    indexes = [i for i, line in enumerate(lines) if line.startswith("| P6 Core private account and sign-in projection |")]
    assert len(indexes) == 1
    cells = lines[indexes[0]].split("|")
    cells[3] = " Currentc63 PG5GREEN/all2496/sourceIRf35CLOSED0; FULL5formalactualaffected7699PASS/CLEAN7c948 includesall90+oldscope. Healthy2PASS1ba6 reused/675efindings retained. BoundedLinuxscopeGREEN; UNHOOKEDprivateABI/nativeUID/metadata/HTTP/default/finaltrain/full6OPEN. "
    lines[indexes[0]] = "|".join(cells)
    text = re.sub("\n{3,}", "\n\n", "\n".join(lines) + "\n")
    text = text.replace(marker, marker + "\n" + now + "\n", 1)
    text = text.replace(arabic, arabic + "\n- نجح نطاق قراءة الحسابات الكامل في٧٦٩٩ اختبارًا، وحفظ الأجهزة في٣١٦٢. تستمر مراجعة الاقتران وتنفيذ حماية الطلبات وحفظ نتيجة الفحص؛ التأهيل الأصلي والربط والدمج والنشر وإغلاق٦ باقية. إضافاتGitHub الحالية مراجع مؤهلة ذات استفادة موثقة، وقبول متطلباتها التشغيلية ما زال مفتوحًا.\n", 1)
    temporary = path.with_name("." + path.name + ".corefull.tmp")
    assert not temporary.exists()
    temporary.write_text(text, encoding="utf-8", newline="\n")
    assert path.read_bytes() == old
    os.replace(temporary, path)
    subprocess.run(["git", "add", "--", "docs/HANDOFF.md"], cwd=root, check=True)
    subprocess.run(["git", "commit", "-m", "Record complete private account affected pass and explicit component reference status"], cwd=root, check=True)
    subprocess.run(["git", "push", "origin", branch], cwd=root, check=True)
print("CORE_FULL_AFFECTED_RESULT_RECORDED")
