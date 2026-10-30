from pathlib import Path
import json
import subprocess

root = Path("C:/Users/NSDAA/CRYPTO")
repo = root / ".claude/worktrees/wf_9d669769-6a3-9"
base = root / ".cache/p6-full-closure/account-custody-v1"
target = base / "cleanup-test-first/native-repair-b9c"
result = json.loads((target / "P6-CLEANUP-REPAIR-b9c-result.json").read_text(encoding="utf-8"))
assert result["qualified"] and result["exit"] == 0 and not result["after"]
assert result["head"] == "b9c96a45c25a61d940e8d1343c9a26a42945ec08"
assert result["log_sha256"] == "1d747f28c57d56393ed170e27e6c911c9e172f3c4ccbf452477ea9e8aff862e3"
path = repo / "docs/HANDOFF.md"
original = path.read_bytes()
lines = original.decode("utf-8").splitlines()
i = next(i for i,line in enumerate(lines) if line.startswith("- **P6 integrated startup CURRENT CLAIM"))
lines[i] = lines[i].replace("Crossprovider runtime3b9c SOURCEstaticGREEN withtest898aheld, actualcausalbaseline1FAIL03346preserved/earlierBB6UNQUAL; failed+affectednative inprogress.", "Crossprovider runtime3b9c/1959/ZIPaa71496e ACTUALfailed1+affected5=B6PASS1d747f28/sourceZIPimageheld; test898aheld, actualcausalbaseline1FAIL03346preserved/earlierBB6UNQUAL.").replace("heade6f0ba85c", "head6f0ba85c").replace("canonicalordinarymergee609 pendingpointerpush", "canonicalordinarymergee609 publishedwithClaude5c1e5ab verifiedpointer")
i = next(i for i,line in enumerate(lines) if line.startswith("| P6 cross-provider context cleanup |"))
lines[i] = "| P6 cross-provider context cleanup | ROOT01a187fc / win-naji | ACTUALrepairb9c/1959/ZIPaa71496e failed1+affected5=B6PASS1d747f28/sourceZIPimageheld; test898abyteexact/allothermoduleASTheld. CancelBnowdelivered afterrealAretirementdebt; start/codeadmissionremainHELD, foreign/session/currentrunner/finalstate fences retained, debtnevercleared. OriginalvalidRED03346preserved; priorBB6fixtureUNQUALseparate. SAMEreviewernewbatchpending; whole6OPEN. |"
i = next(i for i,line in enumerate(lines) if line.startswith("- 2026-10-30 (ROOT الحالي):"))
lines[i] = "- 2026-10-30 (ROOT الحالي): نجح إصلاح الإلغاء في ٦ حالات أصلية محددة، مع بقاء بدء الجلسات والأوامر الجديدة موقوفًا عند فشل التنظيف. مصانع Core وRoot وattestd وسياق الصورة محفوظة في 9840b322؛ التالي تحققها الأول وربط تحديث الخامسة المنشور. السادسة كاملة مفتوحة."
assert path.read_bytes() == original
path.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
for command in (
    ["git", "add", "docs/HANDOFF.md"],
    ["git", "commit", "-m", "docs(p6): qualify cross-provider cleanup and production source checkpoint"],
    ["git", "push", "origin", "claude/p6-attestd-runkinds"],
):
    subprocess.run(command, cwd=repo, check=True)
# Coordination-only mirror, reread the shared canonical file and update only ROOT-owned rows.
path = root / "docs/HANDOFF.md"
original = path.read_bytes()
main = original.decode("utf-8").splitlines()
i = next(i for i,line in enumerate(main) if line.startswith("- **Phase 6 CURRENT FULL CLOSURE"))
main[i] = next(line for line in lines if line.startswith("- **P6 integrated startup CURRENT CLAIM")).replace("- **P6 integrated startup CURRENT CLAIM", "- **Phase 6 CURRENT FULL CLOSURE", 1) + " Canonical coordinationpointeronly; PR48sources notmainaccepted."
prefixes = ("| P6 cross-provider context cleanup |", "| P6 Core actual account production wiring |", "| P6 IMAGE actual account production wiring |", "| P6 native peer CLOCK and Frozen boundary |", "| P6 actual Root module image context |", "| P6 attestd actual default composition |")
for prefix in prefixes:
    value = next(line for line in lines if line.startswith(prefix))
    indexes = [i for i,line in enumerate(main) if line.startswith(prefix)]
    if indexes:
        assert len(indexes) == 1
        main[indexes[0]] = value
    else:
        i = next(i for i,line in enumerate(main) if line.startswith("| Phase 6 full closure ("))
        main.insert(i+1, value)
i = next(i for i,line in enumerate(main) if line.startswith("- 2026-10-30 (ROOT الحالي):"))
main[i] = next(line for line in lines if line.startswith("- 2026-10-30 (ROOT الحالي):"))
assert path.read_bytes() == original
path.write_text("\n".join(main) + "\n", encoding="utf-8", newline="\n")
for command in (
    ["git", "add", "docs/HANDOFF.md"],
    ["git", "commit", "-m", "docs(p6): coordinate verified cleanup and production factory delivery"],
    ["git", "push", "origin", "main"],
):
    subprocess.run(command, cwd=root, check=True)
memory = Path("C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory/project_pr-workflow.md")
original = memory.read_bytes()
mlines = original.decode("utf-8").splitlines()
i = next(i for i,line in enumerate(mlines) if line.startswith("CURRENT2026-10-30 user transfer:"))
mlines[i] = "CURRENT2026-10-30 user transfer: " + next(line for line in lines if line.startswith("- **P6 integrated startup CURRENT CLAIM")).split("):** ",1)[1]
assert memory.read_bytes() == original
memory.write_text("\n".join(mlines) + "\n", encoding="utf-8", newline="\n")
