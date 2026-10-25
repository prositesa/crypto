from pathlib import Path
import ast,hashlib,json,subprocess
root=Path('C:/Users/NSDAA/CRYPTO')
tree=Path('C:/Users/NSDAA/.codex/worktrees/linux-runtime-reconciliation/CRYPTO')
base=root/'.cache/continuation-20261024'
out=base/'linux-runtime-reconciliation/cli15-v4-and-opaque-source-checkpoint'
assert not out.exists()
out.mkdir()
def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()
def git(t,*a): return subprocess.check_output(['git','-c','core.fsmonitor=false',*a],cwd=t,text=True,encoding='utf-8').strip()
def loadpin(p,digest):
    assert sha(p)==digest,str(p)
    return json.loads(p.read_text())
cli=base/'windows-runtime-audit/linux-vault-recovery/cli-integration-candidate'
v1=loadpin(cli/'source-ready.json','93c9e76c6349a0a91cf073963aacba240cf2883cfec9521149a1690999f97a01')
loadpin(cli/'handoff-source-review-v1.json','8538837861842cc39e698980f77c562302684a9dbfe79f6dd419e7e209bb951f')
v2=loadpin(cli/'v2/source-ready.json','68cc836b78fe7debda5b0692208d48d6fd61e6236893c27cb374019af9e79af1')
peer=loadpin(cli/'v2/handoff-independent-review.json','c58f13010f823e4ae398a077fa19a6f32494a6cb3bc71d7ad5b46148703fee6f')
assert peer['issues']==[]
sources={}
preimages={}
for row in v1['source']:
    name=row['path']
    sources[name]=(Path(row['candidate_path']),row['after_sha256'])
    preimages[name]=row['before_sha256']
assert len(sources)==15
for row in v2['source']:
    name=row['logical_path']
    assert sources[name][1]==row['v1']['sha256']
    sources[name]=(Path(row['candidate']['path']),row['candidate']['sha256'])
writer=base/'windows-runtime-audit/linux-vault-recovery'
v3=loadpin(writer/'transaction-owner-candidate-v3/proof/source-ready.json','19ac8783d1081e7ea52424e592a780930b5aa240549272907bc5314255b8c19e')
loadpin(writer/'transaction-owner-candidate-v3/proof/kr4-independent-review.json','2c1b5cb03a8e232b83c77c23c4a3e7e02d36ee7b5d6d9491d885e847b41f3050')
v4=loadpin(writer/'transaction-owner-candidate-v4/proof/source-ready-final.json','22b38fbe0c988460a7d1ed1ecc38b354a5796d9087d4399cdf45648e77c87bb2')
peer4=loadpin(writer/'transaction-owner-candidate-v4/proof/mv14-independent-review.json','2964b94f7cc5bea52a5d2dc892af2308be41cd6c9e71c1be490c1b991f53e760')
assert not peer4.get('issues',peer4.get('findings',[]))
core=json.loads((base/'linux-runtime-reconciliation/core16-source-checkpoint/receipt.json').read_text())
v3pins={row['path']:row['sha256'] for row in v3['files']}
for row in v4['files']:
    name=row['path']
    assert row['v3_sha256']==v3pins[name]
    sources[name]=(Path(v4['candidate_root'])/name,row['sha256'])
    preimages[name]=core['files'][name]
opaque=base/'linux-runtime-reconciliation/opaque-layer-test-correction/v2'
op=loadpin(opaque/'source-ready.json','ea7aa02557753a0aff113b43e3919d342827e98460b36763b8c3ce32a60e8d68')
loadpin(opaque/'kr4-independent-review.json','80ae24344c6c71ea950ffdab49381201d60bb158fe044c8510c0a6059103dba3')
for name,digest in op['files'].items():
    sources[name]=(Path(op['cache_source'])/name,digest)
    preimages[name]=op['preimages'][name]
assert len(sources)==18
assert git(tree,'rev-parse','HEAD')=='2e89d0413f23af83ebfc8b78ce820a10175ac39f'
assert not git(tree,'status','--porcelain')
assert not git(root,'status','--porcelain')
for name,(source,digest) in sources.items():
    assert sha(source)==digest,name
    ast.parse(source.read_text(encoding='utf-8'))
    target=tree/name
    actual=sha(target) if target.exists() else None
    assert actual==preimages[name],(name,actual,preimages[name])
    if target.exists():
        saved=out/'before'/name
        saved.parent.mkdir(parents=True,exist_ok=True)
        saved.write_bytes(target.read_bytes())
for name,(source,digest) in sources.items():
    target=tree/name
    target.parent.mkdir(parents=True,exist_ok=True)
    target.write_bytes(source.read_bytes())
updates=[]
now='''## Now (single current state; 2026-10-25; owners remain on the work board)

- **User priority: Linux-only product on the CCR2116 containers.** Windows is development,
  build/Linux-test/sync/browser only. A3 retains CORE Linux vault/KeyManager until SI9 plus
  separate SI3 implementation sharing format/KAT DATA only; no cross-import/locked exception.
- **Documentation is CLOSED/published/merged PR17:** headfad0dfb6/main1fecfae8, GitHub
  merged=true. All six active branches received it with runtime entries and UserEvent2 preserved.
  Master/ARCH and16 references no longer instruct Windows production; old answers/research historical.
- **Actual CLI composition source is now corrected on the task branch:** reviewed15/v1
  93c9e76c plus exact2 custody overlay68cc836b, independent peers85388378/c58f1301.
  ctl/entry.py and vault/__main__.py use the real lazy Linux FileVault/FIFO factory, guard
  before actual secret custody, and same registered Masker; both original masters are wiped.
  Public market/risk remains strictly Vault-cold. Old9 handlers/argument/exit/private-export
  assertions retained, seven native lifecycle verbs added. Fresh actualWT mypy/native PENDING.
  This is source application, not full CLI/L6/L7/runtime deployment acceptance.
- **CORE native result is retained, overall RED:** source2e89d041, all1296pins unchanged,
  Python3.14.8,1190PASS/4FAIL, raw5915880419b363947f216557562e3c0db8d3bc89e88f50fd6054bf593c23d6b7.
  All four failures are one opaque-payload test's obsolete split-module placement assertions;
  reviewed correctionea7aa025/peer80ae2434 is applied: poison actual higher index/entry
  functions, preserve arbitrary-byte roundtrip/length and assert zero higher-layer calls.
  V1 poison-symbol review14f106de is retained; its one literal was fixed before native execution.
  Next run only repaired4 and genuinely new/affected integration cases; do not replay1190.
- **Writer source includes reviewed V3/V4 deltas:** V3/19ac8783 peer2c1b5cb0 removes2
  redundant type casts and fixes1 test binding; V4/22b38fbe peer2964b94f restores the
  original named missing-entry and native SecretWipedError contract with closed cleanup.
  Original32 IO kernels/V2 fixes preserved. Existing original contract assertions are not
  weakened; two new regression controls await native. CORE15-target mypy source2e89 was
  RED5:3new bounded diagnostics plus2oldconsole78/79, raw430e65bb; current source fixes
  those diagnosed forms, but fresh actualWT typecheck is required before GREEN.
  Public synthetic KAT was Git-normalized CRLFdd445f21 to LFe96062b0, JSON data exact;
  original bytes preserved, all native archive pins refer to committed LF source.
- **Guard bounded proof retained:** source0ea3876f,1281pins unchanged,11LinuxPASS/raw067709bf,
  source11a79ddf/peerf20e665d. Guard-before-custody does not claim eager package definition
  imports were pre-import hardened. No unchanged guard replay requested.
- **Metadata8 and integration8 remain cache-only work under disjoint ownership.** KR4 authors
  supported separate AR-B-01-VAULT-PRIMITIVES exact2-prefix AST contract; original native
  Windows contract/fixture and generic raw scanner remain. Unsupported b2f21df8 historical,
  not applied. Handoff_audit authors FileVault contract/private-half/RSA/no-leak/locked signing
  and static checks plus2 portable docstrings. Source release verified at completed watch
  rounds1532/1591 on claimed89fb5641, evidence0975aa7b; subsequent manual sync7852 EXIT0
  at ee52c684/up0/down0/conflicts0 confirms it. No lock breaking or process stopping.
- **Phase4 is CLOSED/published/merged PR9 bcdf167c2.** Accepted native pair/40x10k/H4/ARM/
  literal exit evidence retained; actual publicCHECK REJECTED, no LIVE. Do not reopen old gates.
- **PR10 and PR14 remain RED.** PR10 whole-gate6StageA failures/raw02377b77; diagnostic6PASS/
  rawda5b9e7a only nonreproduction. PR14 has2uniqueR12 failures/raw4b1b5beb; observereb93
  remains unapplied. No whole-gate restart or completed-scope replay.
- **P5/P6 preserved:** PR13 server65LinuxPASS/1360pins and earlier components retained;
  IMAGE/SF1/charter/attestation/authority ledger/toolobserver/context/fullP6 OPEN. PR15
  models qualified148union(143retained+5fixed),IDs94,write426+2OP4x10k retained; UserEvent2
  c46eb815/a574dfb6 frozen/static/peer,133expected/native0; STREAM78c4b21f/VenueEvents97534bb0
  proposals unapplied; fullP5 OPEN. Accounts/subscriptions deferred, no credentials/login/LIVE.
- **Remaining Linux closure:** actualCLI/metadata/integration checks, required whole gates/ARM,
  legitimate L7 removal/ledger disposition, init--replace archive and custody/export obligations.
  No full migration/deployment claim. Handoff/memory use the existing canonical owners only.
- **NEXT:** freeze this exact applied source, run actualWT typecheck and new/affected Linux
  selection including repaired4, close any actual failures, review/apply metadata8/integration8,
  then satisfy required closure gates. Preserve old proofs and each new terminal result in this
  same current summary/Now/row discipline; ready PRs merge only after authoritative acceptance.

'''
states={
'Linux CLI native vault integration':' SOURCE CHECKPOINT reviewed15/v193c9+V2overlay68cc; peers85388378/c58f1301 CLOSED. Actual ctl/vault roots now nativeFileVault/FIFO/sharedMasker/captured-master cleanup, publicmarket/risk Vault-cold, old9handlers preserved+7verbs. FreshactualWT mypy/native PENDING, no fullL6/L7/deployment acceptance. ',
'Linux L6 public transaction owner (A3)':' SOURCE CHECKPOINT V2four/e456 plusV3static2/19ac peer2c1 andV4compatibility2/22b peer2964 CLOSED. Producerf9f0827a/IObef5d822, errors86/states624f retained. Native source2e89 overall1190PASS/4obsoleteopaque FAIL/raw59158804; newnamedmissing/wiped2 controls PENDING. Original32kernels retained; fullL6 OPEN. ',
'Linux L6 CORE format/key reuse (A3)':' CORE SOURCE applied35623568/independentpeer971061ea. Actualsource2e89/all1296pins unchanged overall1190PASS/4opaqueplacement FAIL/raw59158804. Opaque1correctionea7aa025/peer80ae2434 nowapplied, retestONLY4 pending. Purebyteformat/limits/KAT/source32kernels retained; KAT GitLFqualification exactJSON. No old1429 donation/fullL6 claim. ',
'Linux L6 functional scope and import contracts':' ACTIVE CACHE metadataV2 exact8 under KR4; new3claims released completedwatch1532/1591/evidence0975aa7b and manual7852EXIT0. Originalunsupported b2f21df8 is historicalnotapplied. Exactonegrant/rawscanner preserved, separate2-prefix supportedAST fence pendingreview/native. ',
'Linux supported primitive import fence':' ACTIVE CACHE metadataV2 exact8 authorKR4. Additional3paths releasedwatch1532/1591 andmanual7852EXIT0; originalWindowscontract/fixture exact, separate2prefix/13scope contract with origin+independent negatives. Source/native application PENDING; no broadcryptoban. ',
'Linux L6 integration and portable API docs':' ACTIVE CACHE exact8 authorhandoff_audit under ROOT claim, releasedwatch1532/1591/manual7852EXIT0. Preserve oldcontractassertions; nativefileparameter/private-half/RSA/canary/8lockedzero-signed requests/staticguards plus2docstrings. No Windows deletion or fullL7 acceptance. ',
'Linux-only runtime reconciliation (Windows remnants)':' ACTIVE: documentation CLOSED/mergedPR17 main1fecfae8. ActualCLI WindowsVault composition replaced in reviewedtask source15+V2, freshnative/static pending. COREnative1190P/4obsoleteplacementF retained and repairapplied. Metadata/integration/L7/removal/requiredgates/ARM/deployment OPEN; A3/noCrossImport binding. '
}
for number,t in enumerate((tree,root)):
    p=t/'docs/HANDOFF.md'
    raw=p.read_bytes()
    text=raw.decode('utf-8')
    (out/(str(number)+'.HANDOFF.before.md')).write_bytes(raw)
    a=text.index('## Now (')
    b=text.index('## Work board (',a)
    text=text[:a]+now+text[b:]
    summary='- اعتماد CLI الفعلي على WindowsVault قيد الإصلاح. نجحت حراسة العملية في11حالة Linux فعلية؛ بقي تركيب الخزنة والأوامر وفحص الأنواع وإزالة بقايا Windows، دون ادعاء اكتمال التشغيل أو النشر.'
    replacement='- استُبدل ربط أوامر الإدارة بخزنة Linux في فرع الإصلاح. الفحص الفعلي السابق1190نجاحًا و4إخفاقات لاختبار قديم صُحح؛ فحص الربط الجديد والبوابات الكاملة باقية، دون ادعاء اكتمال النقل أو النشر.'
    assert text.count(summary)==1
    text=text.replace(summary,replacement,1)
    lines=text.splitlines()
    for task,state in states.items():
        found=[i for i,line in enumerate(lines) if line.startswith('| '+task+' |')]
        assert len(found)==1,task
        parts=lines[found[0]].split('|')
        parts[3]=state
        if task=='Linux L6 integration and portable API docs': parts[2]=' win-naji; Codex01a16a93 ROOT / handoff_audit; codex/linux-runtime-reconciliation '
        lines[found[0]]='|'.join(parts)
    text='\n'.join(lines)+'\n'
    assert p.read_bytes()==raw
    p.write_text(text,encoding='utf-8',newline='\n')
    paths=[*sources,'docs/HANDOFF.md'] if t==tree else ['docs/HANDOFF.md']
    subprocess.run(['git','-c','core.fsmonitor=false','diff','--check','--',*paths],cwd=t,check=True)
    subprocess.run(['git','-c','core.fsmonitor=false','add','--',*paths],cwd=t,check=True)
    subprocess.run(['git','-c','core.fsmonitor=false','commit','-m','vault: switch native CLI composition and preserve portable error contracts'],cwd=t,check=True)
    branch=git(t,'branch','--show-current')
    subprocess.run(['git','-c','core.fsmonitor=false','push','origin',branch],cwd=t,check=True)
    updates.append({'branch':branch,'head':git(t,'rev-parse','HEAD')})
record={'updates':updates,'files':{n:d for n,(_,d) in sources.items()},'preimages':preimages,'native_old':op['native_RED'],'new_source_native':'PENDING','actualWT_mypy':'PENDING','CLI_peer':'c58f13010f823e4ae398a077fa19a6f32494a6cb3bc71d7ad5b46148703fee6f','owner_peer':'2964b94f7cc5bea52a5d2dc892af2308be41cd6c9e71c1be490c1b991f53e760','opaque_peer':'80ae24344c6c71ea950ffdab49381201d60bb158fe044c8510c0a6059103dba3','full_runtime_migration':'OPEN'}
(out/'receipt.json').write_text(json.dumps(record,indent=2),encoding='utf-8',newline='\n')
print(json.dumps(record),flush=True)