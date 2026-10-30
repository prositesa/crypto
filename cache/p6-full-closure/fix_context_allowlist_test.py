from pathlib import Path
import ast
import hashlib
import json
import subprocess

root = Path("C:/Users/NSDAA/CRYPTO")
repo = root / ".claude/worktrees/wf_9d669769-6a3-9"
evidence = root / ".cache/p6-full-closure/image-context-v1/allowlist-repair"
evidence.mkdir()
path = repo / "tests/unit/deploy/test_entrypoint_static.py"
before = path.read_bytes()
(evidence / "test_entrypoint_static.before.py").write_bytes(before)
text = before.decode("utf-8")
marker = '        "brain_release.py",\n    }\n'
replacement = '        "brain_release.py",\n        "brain_startup.py",\n        "safe-box-wheels/",\n        "safe-box-wheels/*.whl",\n        "safe-box-wheels/safebox.lock",\n    }\n    wheel_copies = [\n        shlex.split(line)\n        for line in docker.splitlines()\n        if line.startswith("COPY ") and "safe-box-wheels/" in line\n    ]\n    assert wheel_copies == [\n        ["COPY", "--chmod=0444", "safe-box-wheels/*.whl", "/opt/wheels/safebox/"]\n    ]\n'
assert text.count(marker) == 1
after = text.replace(marker, replacement, 1)
old_tree, new_tree = ast.parse(text), ast.parse(after)
changed = "test_image_identities_groups_directory_modes_and_closed_build_context"
old_functions = {n.name: n for n in old_tree.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))}
new_functions = {n.name: n for n in new_tree.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))}
assert old_functions.keys() == new_functions.keys()
for name, old in old_functions.items():
    if name != changed:
        assert ast.dump(old, include_attributes=False) == ast.dump(new_functions[name], include_attributes=False), name
old_assertions = [ast.dump(n, include_attributes=False) for n in ast.walk(old_functions[changed]) if isinstance(n, ast.Assert)]
new_assertions = [ast.dump(n, include_attributes=False) for n in ast.walk(new_functions[changed]) if isinstance(n, ast.Assert)]
assert all(n in new_assertions for n in old_assertions if "allowed" not in n)
path.write_text(after, encoding="utf-8", newline="\n")
checks = []
for args in (("check","--no-cache"),("format","--check")):
    done = subprocess.run([str(root/".venv/Scripts/python.exe"),"-m","ruff",*args,str(path)], cwd=repo,text=True,encoding="utf-8",capture_output=True,check=False)
    checks.append({"argv":args,"exit":done.returncode,"stdout":done.stdout,"stderr":done.stderr})
    if done.returncode:
        print(done.stdout,done.stderr)
        raise SystemExit(done.returncode)
(evidence/"receipt.json").write_text(json.dumps({"before_sha256":hashlib.sha256(before).hexdigest(),"after_sha256":hashlib.sha256(path.read_bytes()).hexdigest(),"changed_function":changed,"other_function_ASTs_exact":True,"old_assertions_held_except_exact_expected_allowlist":True,"added_exact_allowentries":["brain_startup.py","safe-box-wheels/","safe-box-wheels/*.whl","safe-box-wheels/safebox.lock"],"new_COPY_guard":"exact one wheel-only root0444 destination; no lock in runtime directory","checks":checks,"native":"UNRUN","original_RED":"native-first/P6-IMAGE-CONTEXT-GLUE-e001-result.json"},indent=2)+"\n",encoding="utf-8",newline="\n")
handoff = repo/"docs/HANDOFF.md"
lines = handoff.read_text(encoding="utf-8").splitlines()
ix = next(i for i,line in enumerate(lines) if line.startswith("- **P6 integrated startup CURRENT CLAIM"))
lines[ix] += " ROOTclosedsettestrepair: exactfourreviewedentriesadded, oneexactwheel-only0444COPYguard, allotherfunctions+oldsecurityassertionsASTheld, strictRuffGREEN; originale0011FAIL1PASSpreserved. Nativefailed1onlyNEXT; unchangedwrapperPASSnotreplayed. Windowscontexttoolrepair remainsowneractive."
ix = next(i for i,line in enumerate(lines) if line.startswith("| P6 deterministic offline ARM image context |"))
lines[ix] += " ROOTclosedsettestrepairsource/staticGREEN/nativefailed1onlypending; existing47PASSretained, no wholecomponentGREEN."
first = next(i for i,line in enumerate(lines) if line.startswith("- 2026-10-30:"))
lines[first] = "- 2026-10-30: أُصلح فحص قائمة الصورة ليطابق الملفات الأربعة المضافة، مع تثبيت أننسخ الحزم يستبعد ملفالقفل من مجلد التشغيل. التحقق من الحالة الفاشلة فقط هو التالي؛ خللWindowsلدى مالك الأداة."
handoff.write_text("\n".join(lines)+"\n",encoding="utf-8",newline="\n")
for argv in (["git","add",path.relative_to(repo).as_posix(),"docs/HANDOFF.md"],["git","commit","-m","test(p6): bind image context allowlist and wheel-only runtime copy"],["git","push","origin","claude/p6-attestd-runkinds"]):
    subprocess.run(argv,cwd=repo,check=True)
