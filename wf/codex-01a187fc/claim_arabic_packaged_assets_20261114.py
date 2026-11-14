from __future__ import annotations
import hashlib,json,subprocess
from datetime import datetime,timezone
from pathlib import Path
r=Path("C:/Users/NSDAA/CRYPTO")
w=r/".claude/worktrees/p6-portal-arabic-assets"
h=r/".cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1/portal-http-runtime-next-v1"
e=h/"packaged-assets-author-v1"
def git(*args:str)->str:
    return subprocess.run(["git",*args],cwd=w,capture_output=True,text=True,encoding="utf-8",check=True).stdout
def sha(b:bytes)->str:return hashlib.sha256(b).hexdigest()
assert git("rev-parse","HEAD").strip()=="03ddd4a441f4b77ec73faab3d4031ef43b422ba1"
assert git("status","--porcelain")==""
assert git("diff","--cached","--name-only")==""
claim_path=h/"arabic-packaged-asset-producer-claim-v1/CLAIM.json"
claim_raw=claim_path.read_bytes()
assert sha(claim_raw)=="c368be53dc72cf4bb79f403d176c7c4d0f34511b49a3638edd50f4882141317a"
claim=json.loads(claim_raw)
for path,digest in {**claim["source_paths6"],**claim["fixed_existing3"]}.items():
    p=w/path
    assert (sha(p.read_bytes()) if p.exists() else None)==digest,path
hf=w/"docs/HANDOFF.md"
before=hf.read_bytes()
lines=before.decode("utf-8").splitlines()
a=[i for i,s in enumerate(lines) if "PORTALARABIC_ASSETS CURRENT" in s]
b=[i for i,s in enumerate(lines) if s.startswith("| P6 early local Arabic portal assets |")]
c=[i for i,s in enumerate(lines) if s.startswith("- المرحلة٦ مفتوحة.")]
assert len(a)==len(b)==len(c)==1,(a,b,c)
now=datetime.now(timezone.utc).isoformat()
lines[a[0]]=f"ANSWER {now} TO ROOT / CODEX-P5: PORTALARABIC_ASSETS CURRENT SAME199 packaged-asset producer initial6 CLAIMED by originaltransport / win-naji after Root BEFOREEDIT c368be53/main4ce6024; own HF claim precedes source edits. Exact scope assets.py+test_assets.py NEW, pyproject literal6/narrow static discovery, index/CSS/PROVENANCE refs/hashfacts only; fixedJSade5/fontce85/OFL07fc. Source currently remains originaled40/source6; original47 JS DATA controls + C0bc489/3d434 and preview4c3 reused only unchanged inputs. Implement finite nofollow singlelink bounded original-package FD/hash/pathidentity producer, immutable owned entries and meaningful Linux FS/wheel tests SOURCE ONLY; no host productimports/pytest/build/PG/Docker/native. Known claim-helper TypeError and anchor StopIteration were preparation-only refusals before tracked writes. Root exclusively owns later health198H5 qualification/dependency merge and app/security/grants/serving release. HTTP/package/native/visual integration remains OPEN; full6 OPEN."
lines[b[0]]="| P6 early local Arabic portal assets | originaltransport / win-naji; packaged producer initial6 SOURCE ACTIVE; [Draft199](https://github.com/prositesa/crypto/pull/199) | Rootbeforeedit c368be53/main4ce6024; own HF claim before source. assets.py/test_assets.py new+pyproject+index/CSS/PROV only; JS/font/OFL fixed. Originaled40/source6 retained; source/static/tests pending. NEXT finite producer/hashlinks/package controls then freeze; app/security/serving waits198H5+Root explicit release. Full6OPEN. |"
lines[c[0]]="- المرحلة٦ مفتوحة. أصول العربية السابقة محفوظة ومراجعتها مغلقة على نطاق المصدر. العمل الجاري فيPR199 هو منتج تغليف محلي محدود وروابط محتوى؛ ملفاتJS والخط والترخيص ثابتة، والاختبارات الفعلية وربطHTTP والتشغيل الأصلي باقية. لا يُنسب فحص الملفات السابق إلى قبول الخدمة أو المرحلة."
after=("\n".join(lines)+"\n").encode("utf-8")
(e/"AUTHOR_CLAIM_HELPER_REFUSAL_02.json").write_text(json.dumps({"failure_type":"StopIteration","stage":"HF anchor lookup before tracked write","source_changes":False,"before_hf_sha256":sha(before),"outcome":"UNQUALIFIED_PREPARATION_ONLY"},indent=2)+"\n",encoding="utf-8",newline="\n")
hf.write_bytes(after)
assert git("diff","--name-only").splitlines()==["docs/HANDOFF.md"]
git("add","--","docs/HANDOFF.md")
assert git("diff","--cached","--name-only").splitlines()==["docs/HANDOFF.md"]
indexed=subprocess.run(["git","show",":docs/HANDOFF.md"],cwd=w,capture_output=True,check=True).stdout
assert indexed==after
git("commit","-m","Claim same Arabic packaged asset producer before source")
git("push","origin","HEAD:codex/p6-portal-arabic-assets")
head=git("rev-parse","HEAD").strip()
remote=git("ls-remote","origin","refs/heads/codex/p6-portal-arabic-assets").split()[0]
assert remote==head
assert git("status","--porcelain")==""
receipt={"at":now,"head":head,"tree":git("rev-parse","HEAD^{tree}").strip(),"remote_head":remote,"scope":"OWN_HF_ONLY_BEFORE_SOURCE","claim_sha256":sha(claim_raw),"hf_before":sha(before),"hf_after":sha(after),"source_pins":claim["source_paths6"],"fixed3":claim["fixed_existing3"],"tracked_source_changes":False,"clean":True}
(e/"BEFOREEDIT_CLAIM_COMMIT.json").write_text(json.dumps(receipt,indent=2)+"\n",encoding="utf-8",newline="\n")
print(json.dumps(receipt,indent=2))

