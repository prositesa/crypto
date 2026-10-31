from pathlib import Path
import hashlib
import json
import subprocess
import sys

sys.stdout.reconfigure(encoding="utf-8")
root = Path("C:/Users/NSDAA/CRYPTO")
repo = root / ".claude/worktrees/wf_9d669769-6a3-9"
base = root / ".cache/p6-full-closure/account-custody-v1/clock-probe-root-first/ephemeral-observer-production-preflight-v1/source5"
p = base / "root-native-wrapper-v1/observer-ir21-positive-v1/bound/P6-CLOCK-ROOT-IR21-2e6fcc847452/result.json"
assert hashlib.sha256(p.read_bytes()).hexdigest() == "30f3961d361ca3a5a0c8c0536283fb4e02a7b2e930c215c8dc0326f4c8814bde"
d = json.loads(p.read_text(encoding="utf-8"))
assert d["qualified"] and d["exit"] == 0 and d["resources_held"] and d["driver_held"] and d["authored_proof_held"]
assert len(d["root_proofs"]) == 1 and d["root_proofs"][0]["observer_native_exit_status"] == 0 and d["root_proofs"][0]["original_peer_alive_after_observer_reap"]
path = repo / "docs/HANDOFF.md"
before = path.read_bytes()
lines = before.decode("utf-8").splitlines()
at = next(i for i, line in enumerate(lines) if line.startswith("- **P6 integrated startup CURRENT CLAIM"))
value = lines[at]
start = value.index(" Untraced Rootobserver1 claim")
value = value[:start]
value = value.replace("Untraced exact2e6 Rootobserver1 wrapper being prepared independently", "Untraced exact2e6 Rootobserver1 now PASS30f3961d independently")
value += " Actual untraced Rootobserver1 PASS30f3961d/log14e73eb9 on exact2e6/2028/ZIPcedb afterclaim7d48d308: genuine Root0/sessionleader/defaultcaps, native peer1120, observer raw0+reap beforestamp, original peer stillalive; allsource/ZIP/instrumentation/image/V5 resources/FD/process/mount/stage and fullown64hexID removal/absence held. No diagnostic trace/hooks/function replacements. Positive runtime extent is DirectProbe primitive only; synthetic exec peer DATA remains labelled. Source+new18DATA/context1 and thisRoot1 qualify IR21 bounded correction pending same-batch actualreceipt disposition; original7cb9/7c842/b89 and whole64RED31d456a5 retained, no target/daemon/centralreaper/P0/whole6 acceptance. Group primitive remains UNRUN, no oldRoot2/12 replay; prepare only its first actual check after source qualification, preserving original V5/Root guards. Failed3 test repairclaimc43a continues with allproduction frozen and prior61 requiring explicitinputbridge."
lines[at] = value
at = next(i for i, line in enumerate(lines) if line.startswith("| P6 CLOCK ephemeral observer lifetime |"))
lines[at] = "| P6 CLOCK ephemeral observer lifetime | ROOT01a187fc / Coreauthor / win-naji; PR48 DRAFT | Actual untracedRoot1 PASS30f3961d/log14e73eb9 on2e6/2028/ZIPcedb, fullsource/instrumentation/image/resources/FD/process/mount/stage/ownID cleanup held; native1120observer raw0/reap/peer alive, source-onlyreviews2494+wrapper4b90 retained/actualpeerreceiptpending. Whole64 remainsRED31d456a5=61P3F; failed3 localtestclaimc43a active/productionfrozen. GroupUNRUN; daemon/centralreaper/target/P0/SIZE/fullgates/release/whole6 OPEN. NEXT failed3/source-input proof and firstgroup primitive preparation, no passedRoot replay. |"
at = next(i for i, line in enumerate(lines) if line.startswith("- 2026-10-30 (ROOT الحالي"))
lines[at] = "- 2026-10-30 (ROOT الحالي؛ تحديث2026-10-31): السادسة مفتوحة. نجح شاهد Root الحقيقي بعد تصحيح هوية /proc، مع ملاحظة الطرف1120 وجني عملية المراقبة وسلامة العزل والتنظيف. هذا نجاح محدد لشاهد الساعة، وليس قبول الراوتر أو السادسة. نتيجة64 حالة تبقى61 ناجحة و3 إخفاقات محفوظة؛ إصلاح الحالات الثلاثة جارٍ دون تغيير الإنتاج. مخزن الميثاق وSI9 من الخامسة والربط التشغيلي والبوابات والإصدار والنشر والقبول الكامل متبقية."
assert path.read_bytes() == before
path.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
for args in (
    ["git", "add", "docs/HANDOFF.md"],
    ["git", "commit", "-m", "docs(p6): record exact-source untraced native Root observer pass"],
    ["git", "push", "origin", "claude/p6-attestd-runkinds"],
):
    subprocess.run(args, cwd=repo, check=True)
print(subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=repo, text=True).strip())
