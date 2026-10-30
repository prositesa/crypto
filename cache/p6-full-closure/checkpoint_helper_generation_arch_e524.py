from pathlib import Path
import json
import subprocess

root = Path("C:/Users/NSDAA/CRYPTO")
repo = root / ".claude/worktrees/wf_9d669769-6a3-9"
base = root / ".cache/p6-full-closure/installed-projection-v1/helper-generation-source-v1"
result = json.loads((base / "native-source4-e524/P6-HELPER-GENERATION-ARCH-E524-result.json").read_text(encoding="utf-8"))
assert result["qualified"] and result["exit"] == 0 and result["after"] == []
assert result["log_sha256"] == "856c6bfff4904dd475e8d134202893bcd24699b8393138ba087b4044f659d0dc"
assert result["summary"]["steps"]["pytest-B"]["report"]["outcomes"] == {"passed": 3}
path = repo / "docs/HANDOFF.md"
original = path.read_bytes()
lines = original.decode("utf-8").splitlines()
for prefix in ("- **P6 integrated startup CURRENT CLAIM", "| P6 IMAGE helper generation readiness barrier |"):
    at = next(i for i, line in enumerate(lines) if line.startswith(prefix))
    lines[at] += (
        " ActualSOURCE4e524/2018/ZIPb5ea02f8 architecture/imageidentity3PASS856c6bff/"
        "sourceZIPimageb04held/nativePy3.14.8/0other. Same reviewerpreliminarySOURCE4 noMAJORconfirmed/"
        "all133oldhelperfunctionsheldexceptlifecycle3, Root4sixAST3386held; IR16awaitsactualRoot4. "
        "NEXT new52ordinaryfirst (RootRequired4 notnativeRootproof), Root6 andaffectedold43+conditionalmap "
        "afterexcludealreadyqualifiedkernelpin1; no replayofthatpin. Root6usesfreshpureZIPexport2018/"
        "sameb5eamanifest sinceRootarchlogs arepreservedignoredextras."
    )
at = next(i for i, line in enumerate(lines) if line.startswith("- 2026-10-30 (ROOT الحالي):"))
lines[at] += " نجحت فحوص المعمارية وهوية ملفاتIMAGEالثلاثة؛ تبدأ الآن الحالات الجديدة وضوابطRoot."
assert path.read_bytes() == original
path.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
for args in (
    ["git", "add", "docs/HANDOFF.md"],
    ["git", "commit", "-m", "docs(p6): preserve helper-generation image architecture qualification"],
    ["git", "push", "origin", "claude/p6-attestd-runkinds"],
):
    subprocess.run(args, cwd=repo, check=True)
