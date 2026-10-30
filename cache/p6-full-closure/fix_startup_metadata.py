import ast
import hashlib
import json
import pathlib
import re
import subprocess
import sys

sys.stdout.reconfigure(encoding="utf-8")
repo = pathlib.Path("C:/Users/NSDAA/CRYPTO/.claude/worktrees/wf_9d669769-6a3-9")
cache = pathlib.Path("C:/Users/NSDAA/CRYPTO/.cache/p6-full-closure/attestd-startup-v1/root-format-repair")
cache.mkdir(exist_ok=False)
python = "C:/Users/NSDAA/CRYPTO/.venv/Scripts/python.exe"
names = ["tests/architecture/rules/scope_sb.py", "tests/safebox/attestd/test_runtime.py"]
proof = {}
for name in names:
    path = repo / name
    before = path.read_bytes()
    (cache / (path.name + ".before")).write_bytes(before)
    finished = subprocess.run([python, "-I", "-m", "ruff", "format", "--no-cache", "--stdin-filename", name, "-"], input=before, stdout=subprocess.PIPE, stderr=subprocess.PIPE, cwd=repo, check=True)
    after = finished.stdout
    assert b"\r" not in after
    assert ast.dump(ast.parse(before), include_attributes=False) == ast.dump(ast.parse(after), include_attributes=False)
    path.write_bytes(after)
    proof[name] = {"before": hashlib.sha256(before).hexdigest(), "after": hashlib.sha256(after).hexdigest(), "AST_exact": True}
manifest = repo / "src/trader_safebox/data/MANIFEST.toml"
before = manifest.read_bytes()
text = before.decode("utf-8").replace("\r\n", "\n")
new_sha = hashlib.sha256((repo / names[1]).read_bytes()).hexdigest()
pattern = r'(path = "tests/safebox/attestd/test_runtime.py"\nkind = "FILE"\nsha256 = ")[0-9a-f]{64}("\n)'
text, count = re.subn(pattern, lambda match: match[1] + new_sha + match[2], text)
assert count == 1
manifest.write_bytes(text.encode("utf-8"))
proof["manifest_update"] = "Only test_runtime FILE hash follows canonical LF bytes; all old rows/kinds held"
for argv in ([python, "-I", "-m", "ruff", "check", "--no-cache", *names], [python, "-I", "-m", "ruff", "format", "--check", "--no-cache", *names]):
    result = subprocess.run(argv, cwd=repo, check=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    (cache / ("check.log" if "check" in argv else "format.log")).write_bytes(result.stdout)
proof["native_before"] = "6279/1729/ZIPece49668 B45PASS1FAIL(raw8e65418f): only test_runtime hash CRLF-vs-Git-LF. SourceIR0613/runtime24/affected8 PASS. ROOTpolicy10/e41a4f68 andUID1120listener/0affc9d4 PASS, no ARM/full-runtime acceptance"
(cache / "receipt.json").write_text(json.dumps(proof, indent=2) + "\n", encoding="utf-8", newline="\n")
handoff = repo / "docs/HANDOFF.md"
lines = handoff.read_text(encoding="utf-8").splitlines()
i = next(i for i, line in enumerate(lines) if line.startswith("- **P6 integrated startup CURRENT CLAIM"))
lines[i] += " ACTUAL6279/1729/ZIPece49668 B45PASS1FAIL/raw8e65418f: functionalIR0613+startup24+affected8PASS, only newtest FILEhashwrong CRLFbeforeGit-normalizesLF. ROOTcorrectedLF/formatviaSTDIN; fullASTsemanticsheld/testassertionsunchanged; MANIFESTONLYtestFILEsha repaired. Ruff2stylefailures/rootformatpreimages retained root-format-repair; latestcheck+formatGREEN. ActualROOTIR0610PASS/e41a4f68; actualROOTprebind->UID1120/relisten/twokernelcontrolsPASS/0affc9d4. NEXT ONLYfailedmanifest thenrunner63/newscope; no replay45/root10/listener. Fullphase6OPEN/actualfactory andtarget mandatory."
i = next(i for i, line in enumerate(lines) if line.startswith("| P6 helper production runtime |"))
lines[i] = "| P6 helper production runtime | ROOT01a187fc / win-naji; integratedPR48 | IR06 policy1b7a75a0/testc9639fe1 current13functionalPASS within6279B45P1F +actualROOT10PASS/e41a4f68; original94c1FAIL2PASS/c38 preserved. OnlystartupFILEhashcausedwholefocusedRED, repairedLFpending1failedmanifest. Samebatchreview/target/fullgates stillOPEN. |"
i = next(i for i, line in enumerate(lines) if line.startswith("| P6 attestd production startup |"))
lines[i] = "| P6 attestd production startup | ROOT01a187fc / win-naji; integratedPR48 | Runtime24PASS within6279B45P1F, actualUID1120inheritedlistener2kernelcontrolsPASS/raw0affc9d4; identityisolated tests notfullrelease/produceracceptance. OnlynewtestFILEhashwrongCRLFvsGitLF fixed/rootASTsame/check+formatGREEN, failedmanifest-onlynext. Actualfactory/charter/ACK/account/timing/target/fullphaseOPEN. |"
i = next(i for i, line in enumerate(lines) if line.startswith("- 2026-10-30:"))
lines[i] = "- 2026-10-30: نجحت13حالة للإصلاح و24لبدءattestd، وشواهدRootالعشرة وهوية المستمع1120. إخفاق بصمة الاختبار بسبب نهايات الأسطر محفوظ ومصحح؛ يعاد فحص البصمة المحدد، مع بقاء الربط والقبول والنشر مفتوحة."
handoff.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
for argv in (["git", "add", *names, "src/trader_safebox/data/MANIFEST.toml", "docs/HANDOFF.md"], ["git", "commit", "-m", "fix(p6): pin startup test to canonical LF source bytes"], ["git", "push", "origin", "claude/p6-attestd-runkinds"]):
    subprocess.run(argv, cwd=repo, check=True)
