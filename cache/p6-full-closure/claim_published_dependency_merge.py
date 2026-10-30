from pathlib import Path
import json
import subprocess

root = Path("C:/Users/NSDAA/CRYPTO")
repo = root / ".claude/worktrees/wf_9d669769-6a3-9"
subprocess.run(["git","fetch","origin","main"],cwd=repo,check=True)
target = subprocess.check_output(["git","rev-parse","origin/main"],cwd=repo,encoding="utf-8").strip()
base = root / ".cache/p6-full-closure/published-dependency-integration"
base.mkdir(exist_ok=True)
before = subprocess.check_output(["git","rev-parse","HEAD"],cwd=repo,encoding="utf-8").strip()
incoming = subprocess.check_output(["git","diff","--name-only","HEAD...origin/main"],cwd=repo,encoding="utf-8").splitlines()
(base/"claim.json").write_text(json.dumps({
    "owner":"ROOT01a187fc / win-naji", "before":before, "published_main":target,
    "verified_merges":{"PR41":"456167ed3","PR52":"5edc5b805e2e42c1430a9148a3ed856a99452b2d"},
    "incoming":incoming,
    "scope":"Ordinary merge published main dependencies into existing PR48; preserve full P6 source and actual SI7+engine+paper exact union grants; reread HANDOFF and retain sourcebranch current ROOT state plus new canonical otherowners. Current tests frozena61 beforemerge validonlytheirinputbasis. Source inputs package/grants/config changed require affectedarchitecture first, then actualaffectedsharedruntime inputs; not replay entirepassedcohorts.",
},indent=2)+"\n",encoding="utf-8",newline="\n")
path=repo/"docs/HANDOFF.md"
original=path.read_bytes()
lines=original.decode("utf-8").splitlines()
i=next(i for i,line in enumerate(lines) if line.startswith("- **P6 integrated startup CURRENT CLAIM"))
lines[i]+=" ROOTCLAIM published-dependency-integration/claim.json ordinarymerge publishedmain"+target+" (PR41/52) intoexistingPR48; scope/grants/engine/paper inputs qualifybeforefullgate, currentfrozen_a61checksbasispremerge; no sourceoverwrite/rebase/forcepush."
row="| P6 published Phase5 dependency integration | ROOT01a187fc / win-naji | CLAIM published-dependency-integration/claim.json PR41+52 actuallypublished; ordinarymerge intoPR48preservingP6 andexactSI7/paper/enginegrants union; currenta61frozenchecks premergebasis. Resolveconflicts/sourceidentity, thenaffectedarchitectureFIRST; no wholephaseacceptance. |"
assert not any(line.startswith("| P6 published Phase5 dependency integration |") for line in lines)
i=next(i for i,line in enumerate(lines) if line.startswith("| Phase 6 full closure ("))
lines.insert(i+1,row)
i=next(i for i,line in enumerate(lines) if line.startswith("- 2026-10-30 (ROOT الحالي):"))
lines[i]+=" يجري ربط تحديث الخامسة المنشور مع الحفاظ على عمل السادسة وفحص مدخلات الربط المتغيرة."
assert path.read_bytes()==original
path.write_text("\n".join(lines)+"\n",encoding="utf-8",newline="\n")
for command in (["git","add","docs/HANDOFF.md"],["git","commit","-m","docs(p6): claim published engine and paper dependency integration"],["git","push","origin","claude/p6-attestd-runkinds"]):
    subprocess.run(command,cwd=repo,check=True)
result=subprocess.run(["git","merge","--no-ff","--no-commit",target],cwd=repo,stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
(base/"merge-first.log").write_bytes(result.stdout)
print(result.stdout.decode("utf-8","replace"),flush=True)
assert result.returncode in (0,1)
print(subprocess.check_output(["git","status","--short"],cwd=repo,encoding="utf-8"),flush=True)
