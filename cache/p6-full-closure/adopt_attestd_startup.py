import ast
import hashlib
import json
import pathlib
import subprocess
import sys

sys.stdout.reconfigure(encoding="utf-8")
repo = pathlib.Path("C:/Users/NSDAA/CRYPTO/.claude/worktrees/wf_9d669769-6a3-9")
evidence = pathlib.Path("C:/Users/NSDAA/CRYPTO/.cache/p6-full-closure/attestd-startup-v1")
expected = {
    "src/trader_safebox/attestd/runtime.py": "757d48c725ee61df53e8a5f5b8eb1cb248f1129d41751e320ff95f2341b07d98",
    "src/trader_safebox/attestd/__main__.py": "09d9c8364a405b2c91ae0f1a04cae9342043ddb5e3a5a6e3ed35ffc07da67e41",
    "tests/safebox/attestd/test_runtime.py": "a6fb1674d286968cc8d369b13907f7dbb5b3d1f64b12a879f22bbfa55c3f374e",
}
for path, sha in expected.items():
    assert hashlib.sha256((repo / path).read_bytes()).hexdigest() == sha, path
test = repo / "tests/safebox/attestd/test_runtime.py"
before = test.read_text(encoding="utf-8")
original = """                    "-m",
                    "tests.safebox.attestd.test_runtime",
                    "--uid-listener",
"""
replacement = """                    "-c",
                    "import runpy,sys; sys.path.insert(0,sys.argv[1]); "
                    "sys.argv=['tests.safebox.attestd.test_runtime','--uid-listener']; "
                    "runpy.run_module('tests.safebox.attestd.test_runtime',run_name='__main__')",
                    str(Path(__file__).resolve().parents[3]),
"""
assert before.count(original) == 1
after = before.replace(original, replacement)
old_ast = ast.parse(before)
new_ast = ast.parse(after)
for old in old_ast.body:
    if isinstance(old, (ast.FunctionDef, ast.AsyncFunctionDef)) and old.name.startswith("test_"):
        new = next(item for item in new_ast.body if isinstance(item, type(old)) and item.name == old.name)
        assert ast.dump(old, include_attributes=False) == ast.dump(new, include_attributes=False), old.name
test.write_text(after, encoding="utf-8")
manifest = repo / "src/trader_safebox/data/MANIFEST.toml"
text = manifest.read_text(encoding="utf-8")
for path in expected:
    assert 'path = "' + path + '"' not in text
    sha = hashlib.sha256((repo / path).read_bytes()).hexdigest()
    text += f'\n[[file]]\npath = "{path}"\nkind = "FILE"\nsha256 = "{sha}"\n'
manifest.write_text(text, encoding="utf-8")
scope = repo / "tests/architecture/rules/scope_sb.py"
text = scope.read_text(encoding="utf-8")
marker = "SB_GRANTS: tuple[Grant, ...] = (\n"
assert text.count(marker) == 1
rows = ""
for detail, reason in (
    ("imports socket", "Validate only inherited local AF_UNIX listener custody and actual uid1120 peer identity."),
    ("calls sock_connect", "Self-connect only the fixed inherited attestd socket after uid1120 relisten, before READY."),
    ("calls sock_accept", "Drain only that bounded self-probe queue and verify actual kernel process credentials."),
):
    rows += ('    Grant(\n        "src/trader_safebox/attestd/runtime.py",\n'
             '        "SCOPE-NET",\n' + f'        "{detail}",\n'
             '        SB_PLAN + " 4.7; SI6A IMAGE inherited listener startup",\n'
             f'        "{reason}",\n    ),\n')
scope.write_text(text.replace(marker, marker + rows, 1), encoding="utf-8")
handoff = repo / "docs/HANDOFF.md"
lines = handoff.read_text(encoding="utf-8").splitlines()
index = next(i for i, line in enumerate(lines) if line.startswith("- **P6 integrated startup CURRENT CLAIM"))
lines[index] += " Adoptedattestdstartup3 exactproducerready runtime757d48c7/main09d9c836; testoriginala6fb preserved inreadyreceipt, ROOTchangesONLYnativechildbootstrap -I -m tests(uninstalled) to frozenknown-testroot runpy, all10ordinarytestASTsexact. MANIFESTaddsONLY3FILErows andscopeSBONLY3exactNETrows fixedlocalsocket selfprobe; restrictedpins/stdlib/oldassertionsheld. NEXT actualnative24+affectedmanifest/import/grant androotUID1120listener, missingfactory/charter/ACK/account/timing stillHELD78, notfullstartupacceptance."
index = next(i for i, line in enumerate(lines) if line.startswith("- 2026-10-30:"))
lines[index] = "- 2026-10-30: حُفظ مصدر بدءattestdوتسجيل ملفاته وصلاحيات الاتصال المحلي المحددة. فحصه التشغيلي وفحص هوية المستمع التاليان؛ الميثاق والتأكيد وربط الحساب والتوقيت ما زالت تحتاج مصادرها الفعلية قبل تشغيل كامل."
handoff.write_text("\n".join(lines) + "\n", encoding="utf-8")
result = {"source": {p: hashlib.sha256((repo / p).read_bytes()).hexdigest() for p in expected}, "ordinary_test_AST_exact": True, "native_status": "UNRUN", "root_fixture_bootstrap": "explicit frozen test root only, no installed test package assumption", "manifest_added": list(expected), "scope_grants_added": 3}
(evidence / "root-adoption.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
paths = [*expected, "src/trader_safebox/data/MANIFEST.toml", "tests/architecture/rules/scope_sb.py", "docs/HANDOFF.md"]
for argv in (["git", "add", *paths], ["git", "commit", "-m", "feat(p6): compose verified attestd startup on inherited listener"], ["git", "push", "origin", "claude/p6-attestd-runkinds"]):
    subprocess.run(argv, cwd=repo, check=True)
