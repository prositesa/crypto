"""Claim exact existing producers/runners before cache-only authoring."""
from pathlib import Path
from datetime import datetime, timezone
import hashlib
import json
import os
import subprocess

R=Path('C:/Users/NSDAA/CRYPTO'); W=R/'.claude/worktrees/wf_716d3a0b-6d1-1'
TA=R/'.cache/claude-85437152/p5-primary-receiver/root-takeover-20261113'
C=R/'.cache/p6-full-closure/native-execution-prerequisites-20261107/native-paper-entry-preflight-v1/nonempty-recovery-v1/s0b-replay-index-v1/work-lifetime-refusal-v1/market-child/expiry-outcome/prewrite-stale-repair-v1/clock-publication-remedy-v1'
B=R/'.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1/native-release-root-control-source3-proposal-v1'
sha=lambda b:hashlib.sha256(b).hexdigest()
def xp(p):return Path(str(p) if str(p).startswith('\\\\?\\') else '\\\\?\\'+str(p))
def packet(p,s):
    raw=xp(p).read_bytes();assert sha(raw)==s,str(p)
    return json.loads(raw)
env=dict(os.environ,GIT_OPTIONAL_LOCKS='0')
at=datetime.now(timezone.utc).isoformat()
parent='src/trader/risk/__init__.py'; parent_sha='df326b0f94909d0ce17d215ce82df9f61193461911e6a34494017c7885af02be'
proposal_sha='f03d1ffc2eade8510048c3c451935976bc02fa333cf753989f2cf6e05156c6f6'
packet(C/'genuine-native-paper-default-factory-r17-v1/factory-f17-core-caller-r9-v1/cold-store-parent-publication-proposal-v1/MINIMAL_EXISTING_PARENT_PUBLICATION_PROPOSAL.json',proposal_sha)
assert sha((W/parent).read_bytes())==parent_sha
assert sha((W/'src/trader/risk/native_paper.py').read_bytes())=='3932aef6be930cbd9145cbe513a50054a66a768830bcbc70d37b9ce32592cecb'
request=packet(B/'P5_REQUEST.json','6d22015be86b91d69d2c3a7d8d5202ba7041edabaa097bf48d8aa49788cc7d09')
proof=packet(B/'PACK_SCOPE_PROOF.json','93aca4304ff2631afa9aa23c4b1f73e7666b16a891a793687f7aca558aad4b81')
packet(B/'p5-readonly-authorization-audit-v1/PACK_SCOPE_DESIGN_REVIEW.json','bb7ed90ce6795e0313cfdfdad81969905bdd2f611bbf5a17a2fbc55b5dc293de')
assert request['before3']==proof['before_source3']
P6=R/'.claude/worktrees/p6-native-release-facts'
for name,digest in request['before3'].items():assert sha((P6/name).read_bytes())==digest,name
for name,digest in proof['effective5_unchanged'].items():assert sha(xp(R/name).read_bytes())==digest,name
parent_grant={'at':at,'owner':'RootCodex01a1d35d/native_quote_integrated_review/win-naji/samePR181','effective_owner':'P5 d89 AMENDMENT5 E17/E19 earlier original CORE producer prerequisite; actual e78 cold Store canonical-before-custody OPEN4 finding01e70','parent_lease_sha256':'4cad995483bcb27c19b08c9a3da7880f08fb0883744fc01d709d67fb84ff696e','proposal_sha256':proposal_sha,'extra_cache_write_paths_before_sha256':{parent:parent_sha},'scope':'Extend SAME original zero-argument Native operating origin declare role to recognize genuine Store runtime EOF and seal tuple4 in SAME existing completed[store]. Native issued list/require/metadata7/operations2/Fn8/NativeOrigin4 unchanged. Already-leased Store EOF publishes before return; Prepared consumes held original parent closure slot before any live Store canonical call. Both import orders must work. No new issuer/map/public ABI/financial authority.','native3932':'READONLY_RAW_UNCHANGED','test_requirements':['Genuine both import orders','Cold canonical-only and paired export/canonical donation refuse before donor','Repeat application declaration refuses','Existing Native original4/8 controls retained'],'limits':'CACHE-only source authoring/AST/Ruff/compile/freeze. No physical/Git/product import/type/native/runtime. Concrete integrated source review and meaningful gates remain OPEN.','source_authoring_authorized':True,'phase5':'OPEN'}
p6_grant={'at':at,'owner':'RootP6Codex01a1d35d-6f16/win-naji, coordinationRoot01a1d35d','effective_inputs':proof['effective5_unchanged'],'request_sha256':'6d22015be86b91d69d2c3a7d8d5202ba7041edabaa097bf48d8aa49788cc7d09','pack_scope_proof_sha256':'93aca4304ff2631afa9aa23c4b1f73e7666b16a891a793687f7aca558aad4b81','independent_scope_review_sha256':'bb7ed90ce6795e0313cfdfdad81969905bdd2f611bbf5a17a2fbc55b5dc293de','source_only_paths_before_sha256':request['before3'],'isolated_branch':'codex/p6-native-release-facts','case':'release-native-observe-hold','scope':'Exact closed native Root component SOURCE3 + finite DATA/source controls; actual original sources/context/native artifact producer, not synthetic native readiness. Metadata-complete two-pass name/mode/OID deny BEFORE any archive/catfile/stat/content; old router entry before write_pack/venv_key AND direct fresh-artifacts prearchive guard. New case bypasses old fullarchive route and packs admitted immutable public OIDs via unchanged write_pack. Preserve all-public old v2 semantics; never relabel old packets/acceptance.','limits':['Only isolated branch3; canonical/P5 runners held. Additional external producer needs exact lease.','No product9/CoreSchema/UID/argv/guards/deadlines/LIVE authority or old155 replay','No protected byte/blob/stat/read/hash/archive; artificial denied metadata only.','No Docker/build/SSH/native ARM/Root runtime/router/RouterOS/deploy grant. Any actual .3 window coordinated separately; no emulation/.2 tests.','Existing120s/5s/cleanup/custody preserved; source/AST/static/independent integrated review before runtime.'],'source_authoring_authorized':True,'phase6':'OPEN'}
def save(name,obj):
    p=TA/name
    with p.open('xb') as f:f.write(json.dumps(obj,sort_keys=True,ensure_ascii=False,indent=2).encode('utf-8'))
    return sha(p.read_bytes())
a=save('P5_F17_EXISTING_RISK_PARENT1_CACHE_ADDENDUM.json',parent_grant)
b=save('P6_NATIVE_ROOT_CONTROL3_SOURCE_ONLY_HANDOVER.json',p6_grant)
updates=[]
for root in (W,R):
    p=root/'docs/HANDOFF.md';old=p.read_bytes();lines=old.decode('utf-8').splitlines()
    idx=next(i for i,s in enumerate(lines) if s.startswith('ANSWER ') and 'Phase5 OPEN samePR181 RootCodex01a1d35d/win-naji.' in s)
    lines[idx]=lines[idx].replace('Native3932/riskparentdf326 READONLY pending minimal addendum','Native3932 RAW readonly; existingriskparentdf326 cache-only addendum'+a[:12]+' seals StoreEOF in SAME issuer completed[store], no new map/issuer/ABI')
    lines[idx]=lines[idx].replace('source3 root-control packing proof under read-only audit, no runtime/root window implied','source3 root-control source-only handover'+b[:12]+' afterPACK93aca/independentbb7e, exact3isolatedNative201; metadata/OID beforecontent/oldrouteguards required; no runtime/root window implied')
    for i,s in enumerate(lines):
        if s.startswith('| P5 genuine native PAPER input factory |'):
            lines[i]=s.replace('Native3932/parentdf326 stillREADONLY pending minimal extension','Native3932 RAW readonly; existingparentdf326 only cacheaddendum'+a[:12]+' original issuer StoreEOF slot, no new registry/ABI')
        elif s.startswith('| P6 L10') and ('native' in s.lower() or 'bundle' in s.lower()):
            lines[i]=s[:-2]+' Source-only control3handover'+b[:12]+' Native201/exactcase; PACK93aca+scopeC0bb7e, no actualRoot/runtime release. |'
    lines[idx]+=' NEXT source authors follow exact claim; ordinary sync/push preserve all failures. '
    updates.append((p,old,('\n'.join(lines)+'\n').encode('utf-8')))
    p=root/'docs/evidence/phase-5/report.md';old=p.read_bytes();lines=old.decode('utf-8').splitlines()
    i=next(i for i,s in enumerate(lines) if s.startswith('Current checkpoint'))
    lines[i]+=' أُضيف نطاق ملفriskالأب الأصلي فقط '+a[:12]+' لحفظ إصدارStoreفي نفسissuerقبل الاستدعاء الأول؛ Nativeباقٍ دون تغيير ولا قبول قبل التطبيق والفحص. وسُجل تسليم مصدرP6المعزول بثلاثة ملفات '+b[:12]+' بعد مراجعة خطة الاستبعاد قبل قراءةالبيانات؛ لا تصريحRootتشغيلي من هذاالتسليم.'
    updates.append((p,old,('\n'.join(lines)+'\n').encode('utf-8')))
for p,old,new in updates:assert p.read_bytes()==old
for p,old,new in updates:p.write_bytes(new)
for root in (W,R):
    subprocess.run(['git','-c','core.fsmonitor=false','diff','--check','--','docs/HANDOFF.md','docs/evidence/phase-5/report.md'],cwd=root,env=env,check=True)
    subprocess.run(['git','-c','core.fsmonitor=false','commit','--only','-m','docs: claim existing origin producer and isolated native controls','--','docs/HANDOFF.md','docs/evidence/phase-5/report.md'],cwd=root,env=env,check=True)
    print('COMMIT',root,subprocess.check_output(['git','rev-parse','HEAD'],cwd=root,env=env,text=True).strip(),flush=True)
with (TA/'ACTIONS_01A1D35D.jsonl').open('a',encoding='utf-8') as f:f.write(json.dumps({'at':at,'action':'claim_original_parent1_and_P6_source3_before_authoring','parent1_sha256':a,'p6_source3_sha256':b,'runtime_release':False,'phase5':'OPEN'},ensure_ascii=False)+'\n')
print('GRANTS',a,b,flush=True)
