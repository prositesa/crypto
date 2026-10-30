from pathlib import Path
import ast
import hashlib
import json
import subprocess

root = Path("C:/Users/NSDAA/CRYPTO")
repo = root / ".claude/worktrees/wf_9d669769-6a3-9"
base = root / ".cache/p6-full-closure/installed-projection-v1/router-clock-domain"
ready_path = base / "READY.json"
assert hashlib.sha256(ready_path.read_bytes()).hexdigest() == "9276e91a41a44abd4762c8a13a6c71fc521ed964422de9129e32b3123750e2bc"
ready = json.loads(ready_path.read_text(encoding="utf-8"))
for name, pin in ready["evidence_sha256"].items():
    assert hashlib.sha256((base / name).read_bytes()).hexdigest() == pin, name
for name, pin in ready["source"].items():
    assert hashlib.sha256((repo / name).read_bytes()).hexdigest() == pin["sha256"], name
    assert b"\r" not in (repo / name).read_bytes()
for name, pin in ready["old_tests_byteexact"].items():
    assert hashlib.sha256((repo / name).read_bytes()).hexdigest() == pin, name
source_proof = {}
for name in ("deploy/router/brain_startup_coordinator.py", "src/trader/sys/service/brain_installation.py"):
    before = subprocess.check_output(["git", "show", "HEAD:" + name], cwd=repo).decode("utf-8")
    after = (repo / name).read_text(encoding="utf-8")
    old = ast.parse(before)
    new = ast.parse(after)
    nodes = {node.name: node for node in new.body if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))}
    held = []
    for node in old.body:
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) or node.name == "_time_namespace":
            continue
        assert ast.dump(node, include_attributes=False) == ast.dump(nodes[node.name], include_attributes=False), (name, node.name)
        held.append(node.name)
    source_proof[name] = {"old_function_class_AST_held": held, "changed_old_function_only": "_time_namespace"}
review = root / ".cache/p6-full-closure/integrated-review-20261030.json"
assert hashlib.sha256(review.read_bytes()).hexdigest() == "c9020a2fa323735f211bb0354cf99a58835e827dfe3658705ffa9fd013541c3a"
path = repo / "docs/HANDOFF.md"
original = path.read_bytes()
lines = original.decode("utf-8").splitlines()
i = next(i for i, line in enumerate(lines) if line.startswith("- **P6 integrated startup CURRENT CLAIM"))
lines[i] = lines[i].replace("SAMEbatchreviewer sees no newfindings on5source and confirmsIR12causalrepair; finalreportpending", "SAMEbatchreview c9020a2f closesIR01-12 in source4df/1947/ZIPe5cb includingactualB4/B50, noopenfindingat4df")
lines[i] += " CLOCK4 nowadopted caa55229/571251ee/e7cef471/7360dc18, staticREADY9276e91a; alloldfunctions/classes except_time_namespace held andoldtests byteexact. NativeLP64procfs/openat2 guard +allthreefeatures twice permits only measuredmatching kernel-global; unknown/denied/partial/mutatingviewsHELD. No budget/wire/MATRIX/grant/capchange. Firstnative newclock+affectedcodecs andofficialrouterARM pending, no fallback/acceptance inferred."
i = next(i for i, line in enumerate(lines) if line.startswith("| P6 parallel IMAGE installed-provider projection |"))
lines[i] = "| P6 parallel IMAGE installed-provider projection | ROOT01a187fc / signedworker / win-naji; PR48 | ClockSOURCE4 adopted caa55229/571251ee/tests e7cef471/7360dc18; staticREADY9276e91a, oldatomic/rename/reader/boot/freshnessAST held except_time_namespace andexactglobalconstant, oldtests byteexact. Strictnativeproc/openat2/featureview permits only verifiedsame-domain kernel-global; actualrouter nativeopenat2 stillUNRUN. Priorprojection112/slot18/atomic6+13 proofs retained; SAMEreviewc902 IR01-12closedat4df, newclocknotpreaccepted. NEXT newclock/affectedcodec firstnative, thenofficialrouterclean snapshot; IMAGEcaller/HUMANselections/current23artifact andfulltarget remainOPEN. |"
i = next(i for i, line in enumerate(lines) if line.startswith("- 2026-10-30 (ROOT الحالي):"))
lines[i] = "- 2026-10-30 (ROOT الحالي): نجح ربط التشغيل وCore في50حالة، ومعه أربعة فحوص معمارية. المراجعة المتكاملة أغلقت12ملاحظة في المصدر المؤهّل. إصلاح توافق الساعة محفوظ وفحوص مصدره ناجحة؛ التالي فحصه فعليًا ثم على حاوية اختبار الراوتر. السادسة كاملة مازالت مفتوحة."
assert path.read_bytes() == original
path.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
(base / "root-adoption.json").write_text(json.dumps({"source": ready["source"], "ready_sha256": hashlib.sha256(ready_path.read_bytes()).hexdigest(), "source_proof": source_proof, "prior_review_c902_at_4df_only": True, "clock_native_status": "UNRUN", "phase_ready": False}, indent=2) + "\n", encoding="utf-8", newline="\n")
for command in (["git", "add", *ready["source"], "docs/HANDOFF.md"], ["git", "commit", "-m", "fix(p6): measure native clock domain on routers without time namespaces"], ["git", "push", "origin", "claude/p6-attestd-runkinds"]):
    subprocess.run(command, cwd=repo, check=True)
assert subprocess.check_output(["git", "status", "--porcelain"], cwd=repo, encoding="utf-8").strip() == "", "official router snapshot must exclude WIP"
print(subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=repo, encoding="utf-8").strip(), flush=True)
