from pathlib import Path
import json
import subprocess

root = Path("C:/Users/NSDAA/CRYPTO")
repo = root / ".claude/worktrees/wf_9d669769-6a3-9"
evidence = root / ".cache/p6-full-closure/account-custody-v1/core-startup-recovery/source-repair/actual-fixture4-repair"
proof = json.loads((evidence / "applied-proof.json").read_text(encoding="utf-8"))
assert proof["static"] == {"ruff": {"exit": 1}}
assert "Found 14 errors." in (evidence / "ruff.log").read_text(encoding="utf-8")
(evidence / "applied-proof-first-statics-red.json").write_bytes((evidence / "applied-proof.json").read_bytes())
(evidence / "ruff-first-red.log").write_bytes((evidence / "ruff.log").read_bytes())
path = repo / "docs/HANDOFF.md"
original = path.read_bytes()
lines = original.decode("utf-8").splitlines()
for prefix in ("- **P6 integrated startup CURRENT CLAIM", "| P6 affected Core factory custody fixtures |"):
    at = next(i for i, line in enumerate(lines) if line.startswith(prefix))
    lines[at] += (
        " ActualproposalstaticRuffRED14(F811/ARG001 unusedfixtureparameters) preservedruff-first-red/"
        "applied-proof-first-statics-red; initialverifierlastargassumptionfailurealsopreserved thenfullASTproofPASS. "
        "RELEASEsame4testfiles fixturemechanismONLY: replace8newunusedformalargs with8declarative "
        "@pytest.mark.usefixtures(existingnamedfixture), keep3aliasimports/alloriginalsignatures/"
        "decorators/params/bodies/asserts held afterremovingONLYnewfixturemarks. No lintwaiver/no productionchange. "
        "Sameactualcausal17repair+3newfixturedependency controls; nativeUNRUNuntilcorrectedstaticGREEN."
    )
at = next(i for i, line in enumerate(lines) if line.startswith("- 2026-10-30 (ROOT الحالي):"))
lines[at] += " تهيئة الشواهد ستستدعي المجلد المحمي بإعلانfixture صريح، مع بقاء تواقيعها وتوكيداتها الأصلية؛ فحص المصدر المصحح يسبق التشغيل."
assert path.read_bytes() == original
path.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
for args in (
    ["git", "add", "docs/HANDOFF.md"],
    ["git", "commit", "-m", "docs(p6): preserve fixture static refusal and use explicit fixture marks"],
    ["git", "push", "origin", "claude/p6-attestd-runkinds"],
):
    subprocess.run(args, cwd=repo, check=True)
