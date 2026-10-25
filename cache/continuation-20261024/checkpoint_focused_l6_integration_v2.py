from pathlib import Path
import ast,hashlib,json,subprocess
root=Path('C:/Users/NSDAA/CRYPTO')
tree=Path('C:/Users/NSDAA/.codex/worktrees/linux-runtime-reconciliation/CRYPTO')
base=root/'.cache/continuation-20261024'
vault=base/'windows-runtime-audit/linux-vault-recovery'
out=base/'linux-runtime-reconciliation/focused-l6-integration-source-checkpoint-v2'
assert not out.exists()
out.mkdir()
def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()
def git(t,*a): return subprocess.check_output(['git','-c','core.fsmonitor=false',*a],cwd=t,text=True,encoding='utf-8').strip()
def pinned(p,d):
    assert sha(p)==d,str(p)
    return json.loads(p.read_text())
sources={}
i=pinned(vault/'l6-integration-candidate/proof/source-ready.json','3e8b714ea3dc8a429671b06b534285645683edfeec4dac5e57bdc792bf7964bf')
pinned(vault/'l6-integration-candidate/proof/kr4-independent-review.json','6ab2d02abc1610c4a24708b5e54725615f56a2c65228c5487430d3f6f2ede982')
for row in i['files']: sources[row['path']]=(Path(i['candidate_root'])/row['path'],row['sha256'],row['before_sha256'])
v2=pinned(vault/'l6-integration-candidate-v2/proof/source-ready.json','a01ae1a6a86f7e714331a53469d8fa37ee636ee22494ce771513c8256d956f2b')
pinned(vault/'l6-integration-candidate-v2/proof/mv14-independent-review.json','54ac8583d7a36528fe0a9e040d844e7604aecc4122b02f2119b5f4777d1d0ea2')
v3=pinned(vault/'l6-integration-candidate-v3/proof/source-ready.json','772b746dbcacca3369ad2d8b28490deece90592253e0f933a9e08ae592ee28eb')
pinned(vault/'l6-integration-candidate-v3/proof/mv14-independent-review.json','fd848d005869ee7f5366057a40c7bf09df891bc059fe8b312966138562c8569a')
assert sha(Path(v2['candidate_root'])/v3['path'])==v3['before_sha256']
p,d,b=sources[v3['path']]
sources[v3['path']]=(Path(v3['candidate_root'])/v3['path'],v3['sha256'],b)
cli=pinned(vault/'cli-integration-candidate/v4/source-ready.json','faf668a0b6e0bde4ae972c654d792cab3239facb9e57ab7a45db309d82480dc4')
pinned(vault/'cli-integration-candidate/v4/kr4-independent-review.json','3b212ca9125ea1b7a965b6d069872043d2c943dd49fe9cf4df4f01f985268558')
for row in cli['files']:
    sources[row['logical_path']]=(Path(row['candidate']['path']),row['candidate']['sha256'],row['original']['sha256'])
m=pinned(base/'linux-runtime-reconciliation/functional-metadata-candidate-v3/proof/source-ready.json','2e2bc18ee99aa0ebe71bda8d50d37797d68318c822f64136c1d2f4f8b27ac385')
pinned(base/'linux-runtime-reconciliation/functional-metadata-candidate-v3/proof/root-independent-review.json','448970bef17971bece5455e126805607f362fce6efbb73dffa334b3b89f3e09b')
for row in m['files']: sources[row['path']]=(Path(m['source_root'])/row['path'],row['sha256'],row['before_sha256'])
doc=pinned(vault/'transaction-owner-candidate-v5/proof/source-ready.json','72942d62f9d73358f0b044a2794f9df92e8de6149f403c149c83111b87519d3c')
pinned(vault/'transaction-owner-candidate-v5/proof/root-independent-review.json','b6927f8beb73acac6c37109222990a828d36c560f946b503d2aa085f38ba68b6')
sources[doc['path']]=(Path(doc['candidate_root'])/doc['path'],doc['sha256'],doc['v4_sha256'])
assert len(sources)==14,len(sources)
proposal=pinned(base/'linux-runtime-reconciliation/l6-ledger-retirement-proposal/proposal.json','cd389866918212ee0d0a33011e29af85b07b5e5eabe3116ff0ce05902cd5a9c7')
claim_paths={r['path']:r['preimage_sha256'] for r in proposal['exact_claim_paths']}
assert set(claim_paths)=={'scripts/linux_ledger.json','tests/unit/scaffold/test_linux_gate.py'}
assert git(tree,'rev-parse','HEAD')=='af5bcd0896be8c0aebe480d8317aef4f9e71900c'
assert not git(tree,'status','--porcelain') and not git(root,'status','--porcelain')
for name,(p,d,before) in sources.items():
    assert sha(p)==d and sha(tree/name)==before,name
    ast.parse(p.read_text(encoding='utf-8'))
for n,d in claim_paths.items(): assert sha(tree/n)==d,n
prepared=[]
for number,t in enumerate((tree,root)):
    p=t/'docs/HANDOFF.md'
    raw=p.read_bytes()
    text=raw.decode('utf-8')
    (out/(str(number)+'.HANDOFF.before.md')).write_bytes(raw)
    a=text.index('## Now (')
    b=text.index('## Work board (',a)
    now=text[a:b]
    now=now.replace('  minimal V4 exact4 repair, no production key-validation relaxation or133 replay.','  minimal V4 exact4 repair is now APPLIED faf668a0/peer3b212ca9; old280 assertions\n  retained plus3 real console-boundary controls. Native12failed+1affected PENDING; no\n  production key-validation relaxation or133 replay.')
    old='ActualWT typecheck and first native metadata controls PENDING.'
    new='Actual167 nativePASS on af5b/all1301pins unchanged/raw546ece5ed32cad41804982364efe1ad475aab5843dfab21819099b967ac8696f.\n  ActualWT39mypy RED only1 local generator/tuple inference/raw26212304. Annotation-only\n  V3/2e2bc18e/ROOTpeer448970be is now APPLIED; no167replay. Fresh coherent mypy47 PENDING.\n'
    assert now.count(old)==1
    now=now.replace(old,new,1)
    start=now.index('  Integration8 original3e8b714e is frozen/cache-only;')
    end=now.index('  Claims released completedwatch',start)
    new='''  Integration8 is now source-applied from original3e8b714e plus reviewed staticV3/772b746d,
  peerchain6ab2d02a/54ac8583/fd848d00. All old contract/security assertions retained,
  native FileVault parameter/private-half/RSA/FIFO-canary/8closedzero-request controls new.
  FileVault V5DOCONLY/72942d62/ROOTpeerb6927f8b now names A3/L6 owner untilSI9; all
  executable AST exact. Existing32 reader/atomic kernels and original KeyManager/Secret ABI
  retained. Native integration and actualWT checks PENDING; no source-only pass donation.
'''
    now=now[:start]+new+now[end:]
    extra='''- **Publication:** source is under actual draft PR18
  https://github.com/prositesa/crypto/pull/18, attached to this task. No merge before required
  authoritative GREEN/source review; no fullL6/L7/ARM/deployment claim from focused proofs.
- **L6 closure ledger exact2 paths CLAIMED, source AFTER successful sync:** scripts/linux_ledger.json
  and tests/unit/scaffold/test_linux_gate.py (cd389866 proposal). Retire only14 proved L6
  pytest rows plus2 console mypy rows AFTER exact A/B collection, command and type evidence.
  Keep2L7pytest/2mypy(count4)/skip113+2 unchanged; no baseline/generic compare/digest/resource/
  deadline/count/ceiling/PASSED_FLOOR change. Generic policy-test fixture must be explicit
  frozen historical L6/L7 data, keeping all assertions; live repository validation remains live.
  ROOT owns coordination/proof and KR4 may author cache only AFTER released claim sync.
'''
    now=now.replace('weakened; two new regression controls await native.', 'weakened; both new regression controls passed in the retained133.')
    now=now.replace('- **NEXT:**',extra+'- **NEXT:**',1)
    text=text[:a]+now+text[b:]
    text=text.replace('- ربط أوامر الإدارة صار بخزنة Linux في فرع الإصلاح. فحص الربط133نجاحًا و12إخفاقًا في تجهيزات الاختبار ونص الإرشاد قيد الإصلاح؛ الحالات الأربع السابقة اجتازت، والبوابات الكاملة باقية دون ادعاء اكتمال النقل.','- ربط أوامر الإدارة وخزنة Linux وضوابط التكامل مصححة ومراجَعة على PR18. اجتازت عقود الفصل167حالة؛ أُدخل إصلاح12إخفاقًا سابقًا وفحصه التالي، والبوابات الكاملة وإزالة البقايا باقية دون ادعاء اكتمال النقل.')
    rows={
      'Linux CLI native vault integration':' SOURCE FIXED V4four/faf668a0 independentpeer3b212 CLOSED; actualoriginal8fc133P12F/rawdcfafc5c retained. Four fakeKEY_MISSING facts/Linuxconsolewording corrected, all280assertions+3actualconsolecontrols retained. New13focused verification PENDING; no133replay/productionvalidationwaiver. PR18draft, fullL6/L7 OPEN. ',
      'Linux L6 functional scope and import contracts':' BOUNDED NATIVE167PASS af5b/all1301pins unchanged/raw546ece5e. Actual39mypy only1newlocalinference/raw26212304; annotation-onlyV3/2e2bc18e peer448970be nowapplied, fresh47typecheckPENDING/no167replay. Original22contracts/rawscope/exact1CREDrow retained; no fullL6 claim. ',
      'Linux supported primitive import fence':' NATIVE167PASS sourceaf5b/1301pins/raw546ece5e; new23rd directAST contract exact13scope/2prefix andoldcontracts unchanged. LocalannotationonlyV3c0d7/peer4489 applied; no dynamic/transitive/universal-linkclaim, no167replay; wholegate/ARM OPEN. ',
      'Linux L6 integration and portable API docs':' SOURCE CHECKPOINT original8/3e8b714e+staticV3/772b746d, peerchain6ab2/54ac/fd848d CLOSED. Other7frozen; exactnativeFileVaultcontract/private0and1decrypt/RSA/FIFOcanary/8actualclosedstates0requests; oldassertions preserved. Local/global/nonlocalaliases+owner/phaseguards repaired. Actualnative/mypyPENDING; noWindowsdelete/fullL7 acceptance. ',
      'Linux L6 public transaction owner (A3)':' SOURCE V4f9f plusV5DOCONLY49ce/72942d62 peerb6927f8b; executableAST exact/32kernels retained. Missing/wiped2 ACTUALPASS in8fc133P12F. NativeV2owner suite retained from1190P, no writer reimplementation or oldproof replay. FullL6/--replace/exportcustody/ARM OPEN. '
    }
    lines=text.splitlines()
    for task,state in rows.items():
        found=[j for j,line in enumerate(lines) if line.startswith('| '+task+' |')]
        assert len(found)==1,task
        parts=lines[found[0]].split('|')
        parts[3]=state
        lines[found[0]]='|'.join(parts)
    text='\n'.join(lines)+'\n'
    board=text.index('## Work board (')
    marker='|---|---|\n'
    pos=text.index(marker,board)+len(marker)
    row='| Linux L6 proven ledger retirement | win-naji; Codex01a16a93 ROOT / kr4_review; codex/linux-runtime-reconciliation PR18 | CLAIMED exact2 scripts/linux_ledger.json and tests/unit/scaffold/test_linux_gate.py; proposalcd389866. Source AFTER successfulsync. Retire14L6pytest+2consolemypy only after actualA/Bcollection/command/type proofs; keep allL7rows, baseline/digest/equality/resources/PASSED_FLOOR. Generic policy fixture explicit historical data, oldasserts preserved. No acceptance or sourceimplementation yet. |\n'
    text=text[:pos]+row+text[pos:]
    prepared.append((t,p,raw,text))
for n,(p,d,before) in sources.items():
    saved=out/'before'/n
    saved.parent.mkdir(parents=True,exist_ok=True)
    saved.write_bytes((tree/n).read_bytes())
for t,p,raw,text in prepared: assert p.read_bytes()==raw
for n,(p,d,before) in sources.items(): (tree/n).write_bytes(p.read_bytes())
updates=[]
for t,p,raw,text in prepared:
    assert p.read_bytes()==raw
    p.write_text(text,encoding='utf-8',newline='\n')
    paths=[*sources,'docs/HANDOFF.md'] if t==tree else ['docs/HANDOFF.md']
    for args in [('diff','--check','--',*paths),('add','--',*paths),('commit','-m','vault: integrate reviewed Linux contracts and close bounded fixture repairs')]:
        subprocess.run(['git','-c','core.fsmonitor=false',*args],cwd=t,check=True)
    branch=git(t,'branch','--show-current')
    subprocess.run(['git','-c','core.fsmonitor=false','push','origin',branch],cwd=t,check=True)
    updates.append({'branch':branch,'head':git(t,'rev-parse','HEAD')})
record={'updates':updates,'files':{n:d for n,(_,d,_) in sources.items()},'preimages':{n:d for n,(_,_,d) in sources.items()},'new_claim2':claim_paths,'claim2_source_release':'PENDING_SUCCESSFUL_SYNC','integration_peer':'fd848d005869ee7f5366057a40c7bf09df891bc059fe8b312966138562c8569a','CLI4_peer':'3b212ca9125ea1b7a965b6d069872043d2c943dd49fe9cf4df4f01f985268558','metadata_native':{'source':'af5bcd0896be8c0aebe480d8317aef4f9e71900c','passed':167,'pins_unchanged':1301,'raw_sha256':'546ece5ed32cad41804982364efe1ad475aab5843dfab21819099b967ac8696f'},'new_native_typecheck':'PENDING','full_runtime_migration':'OPEN'}
(out/'receipt.json').write_text(json.dumps(record,indent=2),encoding='utf-8',newline='\n')
print(json.dumps(record),flush=True)