from __future__ import annotations
import ast,hashlib,json,subprocess
from datetime import datetime,timezone
from pathlib import Path
r=Path("C:/Users/NSDAA/CRYPTO")
w=r/".claude/worktrees/p6-portal-arabic-assets"
h=r/".cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1/portal-http-runtime-next-v1"
e=h/"packaged-assets-author-v1"
c=e/"checkpoint-001-source5"
c.mkdir()
paths=("src/trader_dash/assets.py","pyproject.toml","src/trader_dash/static/index.html","src/trader_dash/static/app.css","src/trader_dash/static/PROVENANCE.json")
def sha(b:bytes)->str:return hashlib.sha256(b).hexdigest()
def git(*args:str)->str:return subprocess.run(["git",*args],cwd=w,text=True,encoding="utf-8",capture_output=True,check=True).stdout
assert git("rev-parse","HEAD").strip()=="7d9ad22ed1e5bd1b39e7303524e90306b9e0aedc"
assert not git("diff","--cached","--name-only")
source={}
for path in paths:
    raw=(w/path).read_bytes()
    p=c/"SOURCE"/path;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(raw)
    source[path]=sha(raw)
compile((w/paths[0]).read_text(encoding="utf-8"),paths[0],"exec")
claim=json.loads((h/"arabic-packaged-asset-producer-claim-v1/CLAIM.json").read_bytes())
for path,digest in claim["fixed_existing3"].items():assert sha((w/path).read_bytes())==digest
record={"head_before":git("rev-parse","HEAD").strip(),"source_paths5":source,"fixed3":claim["fixed_existing3"],"static":{"result":"static-001-source/RESULT.json","sha256":"7150ee6c8094861525d4522efc50777a9c04b4c110e0d6ca089e2d28d8b88e6f","Ruff":"RED2 line-length","format":"RED","strictMypy":"PASS1"},"tests":"new tests authoring; all runtime/build/native UNRUN","status":"COHERENT_SOURCE5_WIP_NOT_READY","helper_refusals":["TypeError before source","StopIteration before source","inline quoting SyntaxError before source delta"],"remaining":"format declarations, finish causal source tests, finite source/cleanup proof, static all2, inverses and final source6 freeze"}
(c/"CHECKPOINT.json").write_bytes((json.dumps(record,indent=2)+"\n").encode("utf-8"))
hf=w/"docs/HANDOFF.md"; raw=hf.read_bytes();(c/"HANDOFF.before.bin").write_bytes(raw)
lines=raw.decode("utf-8").splitlines()
a=[i for i,s in enumerate(lines) if "PORTALARABIC_ASSETS CURRENT" in s]; b=[i for i,s in enumerate(lines) if s.startswith("| P6 early local Arabic portal assets |")]; d=[i for i,s in enumerate(lines) if s.startswith("- المرحلة٦ مفتوحة.")]
assert len(a)==len(b)==len(d)==1
lines[a[0]]=f"ANSWER {datetime.now(timezone.utc).isoformat()} TO ROOT / CODEX-P5: PORTALARABIC_ASSETS CURRENT SAME199 packaged initial6 SOURCE ACTIVE, coherent source5 WIP checkpoint001 atH/packaged-assets-author-v1/checkpoint-001-source5/CHECKPOINT.json. Ownbeforeclaim7d9 afterRootc368/main4ce precedes allsource. Actualassets.py +pyprojectliteral6/narrowstatic discovery +index/CSS/PROV deterministichashrefs materialized; JSade5/fontce85/OFL07fc fixed. Initial source-only7150 strictMypyPASS1/RuffRED2 line-length/formatRED; no productimport/test/build/native. Newtest_assets author child RUNNING exclusivefile. NEXT bounded declarationformat +causal tests/static/inverses/finalfreeze; WIP NOTready. Originaled40/JS47/C0bc489+3d434/preview4c3 historicalunchangedinputs only. Rootlater198H5/dependencymerge/appsecurity/serving qualification stillOPEN; full6OPEN."
lines[b[0]]="| P6 early local Arabic portal assets | originaltransport / win-naji; packaged initial6 SOURCE ACTIVE; [Draft199](https://github.com/prositesa/crypto/pull/199) | Source5coherent WIP checkpoint001; strictMypyPASS1/RuffRED2+formatRED7150; test_assets authoring/runtimeUNRUN. JS/font/OFL fixed. NEXT sourceformat/tests/proof/static/freeze; later198H5+HTTPserving/package/native/visualintegration OPEN. Full6OPEN. |"
lines[d[0]]="- المرحلة٦ مفتوحة. حُفظ أول مصدر متماسك لتغليف أصول العربية وروابط المحتوى فيPR199؛ فحص الأنواع ناجح، والتنسيق وملاحظتا طول سطر والاختبارات الجديدة قيد الإكمال. ملفاتJS والخط والترخيص ثابتة. لم تُشغّل اختبارات المنتج أو التوزيعة، وربطHTTP والقبول الأصلي باقية."
hf.write_bytes(("\n".join(lines)+"\n").encode("utf-8"))
git("add","--",*paths,"docs/HANDOFF.md")
assert set(git("diff","--cached","--name-only").splitlines())=={*paths,"docs/HANDOFF.md"}
for path in (*paths,"docs/HANDOFF.md"):
    indexed=subprocess.run(["git","show",":"+path],cwd=w,capture_output=True,check=True).stdout
    assert indexed==(w/path).read_bytes(),path
git("commit","-m","Preserve finite packaged Arabic assets source WIP")
git("push","origin","HEAD:codex/p6-portal-arabic-assets")
head=git("rev-parse","HEAD").strip();assert git("ls-remote","origin","refs/heads/codex/p6-portal-arabic-assets").split()[0]==head
receipt={"head":head,"tree":git("rev-parse","HEAD^{tree}").strip(),"count":len(git("ls-files").splitlines()),"source5":source,"static":"SOURCE_ONLY_WIP_STATIC_REFUSAL","index_empty":not git("diff","--cached","--name-only"),"remaining_unstaged":git("status","--short")}
(c/"SOURCE_COMMIT.json").write_bytes((json.dumps(receipt,indent=2)+"\n").encode("utf-8"))
print(json.dumps(receipt,indent=2))

