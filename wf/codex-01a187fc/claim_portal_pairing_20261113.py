"""Claim the existing L12 operator pairing prerequisite with explicit local wire."""
from pathlib import Path
import datetime
import hashlib
import json
import os
import subprocess

R=Path("C:/Users/NSDAA/CRYPTO")
E=R/".cache/p6-full-closure/early-portal-20261113/pairing-unix-preflight-v1"
raw=(E/"PREFLIGHT.json").read_bytes()
assert hashlib.sha256(raw).hexdigest()=="ce4a3fe2776b48b26fbea4706296164850464332bd70ddaa765bb51dadc3450d"
preflight=json.loads(raw)
files=preflight["recommended_first_disjoint_lease"]["files"]
assert len(files)==4
branch="codex/p6-portal-pairing"
W=R/".claude/worktrees/p6-portal-pairing"
assert not W.exists()
assert not subprocess.check_output(["git","status","--porcelain","--","docs/HANDOFF.md"],cwd=R).strip()
parent="cc5f2684ed50518ff891cb483dadd519442f0ab4"
created=subprocess.run(["git","-c","core.fsmonitor=false","worktree","add","-b",branch,str(W),parent],cwd=R,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
(E/"WORKTREE_CREATE.stdout.bin").write_bytes(created.stdout)
(E/"WORKTREE_CREATE.stderr.bin").write_bytes(created.stderr)
assert created.returncode==0
for name in files:
    assert not (W/name).exists(),name
utc=datetime.datetime.now(datetime.timezone.utc).isoformat()
now=(
    f"ANSWER {utc} TO ROOT / CODEX-P5: Root-P6 CLAIMS requiredL12 paired-device operator Unix transport on codex/p6-portal-pairing basedDevicecc5 (healthy22PASS e66/IRa58, formal6stillrunning). "
    "Effectivepreflightce4a3fe2/Linux614aL12+brain0b990B11 reused; samefour-current-requirements scope, no unrelatedfeature. "
    "Lease ONLY4NEW portal_pairing_wire.py, trader_dash/pairing.py anddomain/dash dedicatedtests. Consume originalDeviceCustody.issue_pairing/revoke, no custody/Core/brain/IMAGE/release/architecture/sharedfileedit. "
    "Root chooses proposedLOCALcontract explicitly, nothistoricalwire: fixed/run/trader-portal/pair.sock, existingportalUID1002:coresockGID1004 parent0750/socket0660, actualLinuxprocess1002 and actualSO_PEERCREDoperatorUID1003ONLY beforedecode andagainbeforemutation/reply; no root/peerUIDJSON/authflag grant. "
    "Strictv1 canonicalJSON/4byteBE length/1024byte engineeringcap/oneframe+EOF/1s IOdeadline, boundedclients/serialmutation. Onlypair noargs andunpair exact64lowerhexdevice_digest; correlationIDnotauth. Pairreturns onlydurablyissued code/issued/expires, revokeaftercommit; no cookie/CSRF/browser-code exchange/Core/LIVE verb. "
    "Startup holds onforeign/existing/replaced/symlink path; tracklistenerFD andpathnameinode separately, ownedacceptedFD/task beforeawait, exact-ownedunlink onclose only, unknownprimarypreserved andlostreplyuncertain/noreplay. Rawcode/tokens notlogged/repr/journal. "
    "Initialserver sourcecomponentUNHOOKED: laterRoot IMAGE/run-dir/service/stdlib1003SSHclient/ForceCommand andHTTPpaired/TLS/CSRF/SSE required; oldplainexpectedCSRFcannotbefakedfrompresentedhash. Rootseparatelyowns exactSCOPE-NET registrations afterfrozen source, no scannerwaiver. "
    "Purewire/negativeactualUID/mechanicsDATA tests neverpositive1002/1003 approval; governednativepositive/group/namespace/defaultqualification remainsOPEN. Parentfull6/finaltrain/phase6OPEN."
)
row="CLAIMED requiredL12 Unixoperator transport/new4 source, branchcodex/p6-portal-pairing/basecc5/preflightce4. Fixedactual1003peer to1002server/localv1proposedwire, originalcustody/noCore/IMAGE edits. Architecture/native/SSHclient/HTTPS/CSRF/default/full6OPEN."
for root,ref in [(W,branch),(R,"main")]:
    path=root/"docs/HANDOFF.md"
    before=path.read_bytes()
    text=before.decode("utf-8").replace("\r\n","\n")
    marker="## Now (current entries only)\n"
    summary="## ملخص للمستخدم (Arabic summary for the user)\n"
    assert text.count(marker)==text.count(summary)==1
    text=text.replace(marker,marker+"\n"+now+"\n",1)
    lines=text.splitlines()
    anchor=[i for i,line in enumerate(lines) if line.startswith("| P6 early portal device custody |")]
    assert len(anchor)==1
    assert not any(line.startswith("| P6 portal operator pairing Unix transport |") for line in lines)
    lines.insert(anchor[0],"| P6 portal operator pairing Unix transport | Codex01a1d35d-6f16 / sourceauthor / win-naji; "+branch+" | "+row+" |")
    text=("\n".join(lines)+"\n").replace(summary,summary+"\n- يستمر ربط الاقتران المطلوب في٦ عبر قناة Unix تتحقق من هوية مشغّل النظام الفعلية وتستخدم الحفظ القائم. هذا جزء من متطلب الأجهزة؛ ربط SSH وHTTPS والتأهيل الأصلي والنشر باقٍ.\n",1)
    temporary=path.with_name("."+path.name+".pairclaim.tmp")
    assert not temporary.exists()
    temporary.write_text(text,encoding="utf-8",newline="\n")
    assert path.read_bytes()==before
    os.replace(temporary,path)
    subprocess.run(["git","add","--","docs/HANDOFF.md"],cwd=root,check=True)
    subprocess.run(["git","commit","-m","Claim native operator pairing transport for the Phase 6 portal"],cwd=root,check=True)
    subprocess.run(["git","push","-u","origin",ref] if root==W else ["git","push","origin",ref],cwd=root,check=True)
print("PAIRING_SOURCE_LEASE_PUBLISHED",files)
