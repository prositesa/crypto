from pathlib import Path
import ast,hashlib,json,subprocess
root=Path('C:/Users/NSDAA/CRYPTO')
tree=Path('C:/Users/NSDAA/.codex/worktrees/linux-runtime-reconciliation/CRYPTO')
base=root/'.cache/continuation-20261024'
out=base/'linux-runtime-reconciliation/metadata8-and-cli-alias-checkpoint'
assert not out.exists()
out.mkdir()
def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()
def git(t,*a): return subprocess.check_output(['git','-c','core.fsmonitor=false',*a],cwd=t,text=True,encoding='utf-8').strip()
def loadpin(p,d):
    assert sha(p)==d,str(p)
    return json.loads(p.read_text())
meta=base/'linux-runtime-reconciliation/functional-metadata-candidate-v2'
m=loadpin(meta/'proof/source-ready.json','a9ad87cf73e594c698fe4565fde480e9d6fab4ff08f04650cb488942cec86e97')
peer=loadpin(meta/'proof/mv14-independent-review.json','fb014da0c98885f0f6fbb06d821037c8f8d96bd50eea6cc9857e5b78a85a713c')
assert not peer.get('findings',peer.get('issues',[]))
cli=base/'windows-runtime-audit/linux-vault-recovery/cli-integration-candidate/v3'
c=loadpin(cli/'source-ready.json','9b3cc3131698d65a4365ff5a5ede88b636c0404ae3a61388a3d6329053e331fd')
loadpin(cli/'root-independent-review.json','0844414927d44043992085699ce0cde4fe76c67386d68c816323bfc1dd530fc2')
sources={row['path']:(Path(m['source_root'])/row['path'],row['sha256'],row['preimage_sha256']) for row in m['files']}
for row in c['source']:
    sources[row['logical_path']]=(Path(row['candidate']['path']),row['candidate']['sha256'],row['before']['sha256'])
assert len(sources)==9
assert git(tree,'rev-parse','HEAD')=='8fc3149effe42de5c9f9fd573dcfb03bdf0ba605'
assert not git(tree,'status','--porcelain') and not git(root,'status','--porcelain')
for name,(p,d,before) in sources.items():
    assert sha(p)==d,name
    actual=sha(tree/name) if (tree/name).exists() else None
    assert actual==before,(name,actual,before)
    if name.endswith('.py'): ast.parse(p.read_text(encoding='utf-8'))
    if before is not None:
        saved=out/'before'/name
        saved.parent.mkdir(parents=True,exist_ok=True)
        saved.write_bytes((tree/name).read_bytes())
for name,(p,d,before) in sources.items():
    target=tree/name
    target.parent.mkdir(parents=True,exist_ok=True)
    target.write_bytes(p.read_bytes())
updates=[]
for number,t in enumerate((tree,root)):
    p=t/'docs/HANDOFF.md'
    raw=p.read_bytes()
    text=raw.decode('utf-8')
    (out/(str(number)+'.HANDOFF.before.md')).write_bytes(raw)
    summary='- استُبدل ربط أوامر الإدارة بخزنة Linux في فرع الإصلاح. الفحص الفعلي السابق1190نجاحًا و4إخفاقات لاختبار قديم صُحح؛ فحص الربط الجديد والبوابات الكاملة باقية، دون ادعاء اكتمال النقل أو النشر.'
    replacement='- ربط أوامر الإدارة صار بخزنة Linux في فرع الإصلاح. فحص الربط133نجاحًا و12إخفاقًا في تجهيزات الاختبار ونص الإرشاد قيد الإصلاح؛ الحالات الأربع السابقة اجتازت، والبوابات الكاملة باقية دون ادعاء اكتمال النقل.'
    assert text.count(summary)==1
    text=text.replace(summary,replacement,1)
    a=text.index('## Now (')
    b=text.index('## Work board (',a)
    now=text[a:b]
    old='  Public market/risk remains strictly Vault-cold. Old9 handlers/argument/exit/private-export\n  assertions retained, seven native lifecycle verbs added. Fresh actualWT mypy/native PENDING.\n'
    new='  Public market/risk remains strictly Vault-cold. Old9 handlers/argument/exit/private-export\n  assertions retained, seven native lifecycle verbs added. Actual source8fc/1300pins unchanged\n  yielded133PASS/12FAIL, rawdcfafc5c103833f4026fff4d029a4806e2069e6f982674290a74abdd0c988fc5:\n  all63 new CLI cases, repaired4opaque and2owner regressions PASS. Nine failures use invalid\n  legacy fake FileKeys(None,None,()) metadata; three require old console wording. MV owns\n  minimal V4 exact4 repair, no production key-validation relaxation or133 replay.\n  Initial CLI attempt INFRA/Docker pipe absent,0tests/raw14303089, retained; normal Docker\n  Desktop startup restored Linux engine and the above actual run completed.\n  ActualWT mypy32 is RED only4 implicit-export references in ONE test/raw7a5caaa7; reviewed\n  V3test9b3cc313/ROOTpeer08444149 now applied, no producer change; fresh check PENDING.\n'
    assert now.count(old)==1
    now=now.replace(old,new,1)
    now=now.replace('  Next run only repaired4 and genuinely new/affected integration cases; do not replay1190.','  Repaired4 now PASS in the actual133 above; retain qualified1190 earlier passes, no replay.')
    start=now.index('- **Metadata8 and integration8 remain cache-only work under disjoint ownership.**')
    end=now.index('- **Phase4 is CLOSED',start)
    replacement='''- **Metadata8 source is applied, reviewed a9ad87cf/peerfb014da0.** Supported separate
  AR-B-01-VAULT-PRIMITIVES direct AST contract, exact13scopes/two dot-prefixes; original22
  native contracts/Windows fixtures, exactone CRED grant and raw scanner unchanged. Precise
  scope: direct imports, not dynamic/transitive enforcement; no universal internal-root-symlink
  rejection claim. ActualWT typecheck and first native metadata controls PENDING.
  Integration8 original3e8b714e is frozen/cache-only; peer6ab2d02a found two new static-fence
  gaps: local IO/environment aliases and missing-owner/phase acceptance on migrated docs.
  Handoff_audit prepares one-file V2 static overlay and an explicit FileVault DOCONLY owner
  marker; other7 integration files/old assertions unchanged. No new bypass or waiver.
  Claims released completedwatch1532/1591/0975aa7b and manual7852 EXIT0 at ee52c684/up0/
  down0/conflicts0. No lock breaking, process stopping or mass cache-deletion propagation.
'''
    now=now[:start]+replacement+now[end:]
    now=now.replace('  selection including repaired4, close any actual failures, review/apply metadata8/integration8,','  selection for actual12failed/new metadata/integration controls; retain133/1190 valid passes,')
    text=text[:a]+now+text[b:]
    states={
      'Linux L6 functional scope and import contracts':' SOURCE CHECKPOINT exact8/a9ad87cf independentpeerfb014da0 CLOSED. Original22 native contracts/fixtures andexact1grant/rawscanner preserved; separate supported13scope/2prefix AST contract. ActualWT mypy/native PENDING. Directimport scope only, no universal internalrootlink or transitive/dynamic claim. ',
      'Linux supported primitive import fence':' SOURCE CHECKPOINT partofmetadata8/a9ad87cf peerfb014da0 CLOSED; originalWindowscontract preserved, realfixture/plugin/producer-origin controls andindependent AEAD/HKDF/near-prefix negatives. Firstactualnative/typecheck PENDING; no broadcrypto ban or fullL6 acceptance. ',
      'Linux CLI native vault integration':' ACTUAL8fc/1300pins unchanged133PASS/12FAIL/rawdcfafc5c; new63CLI+publiccold/opaque4/owner2 passed, failed9invalidlegacyFileKeys fixture+3oldconsolewording. MV V4exact4 repair pending; novalidationwaiver/no133replay. Actual32mypy4testalias diagnostics/raw7a5c fixedSOURCEV3test9b3/ROOTpeer0844 nowapplied, freshcheckPENDING. FullCLI/L6/L7/deployment OPEN. ',
      'Linux L6 integration and portable API docs':' FROZEN CACHE8/3e8b714e peer6ab2d02a CHANGES_REQUESTED2 staticguard gaps(localIO/env aliases andowner/phase bypass); authorhandoff_audit preparesnarrow1fileV2 plusROOTauthorized FileVaultDOCONLYmarker. Other7files andalloldcontractassertions retained, source/native application PENDING. ',
      'Linux L6 CORE format/key reuse (A3)':' CORE source12/35623568 peer971061ea retained. Original2e89/1296pins1190P4opaqueF/raw59158804; repairedopaque4 ACTUALPASS in8fc133P12F/rawdcfafc5c. Purecrypto unchanged; qualifiedreuse explicit, no fresh1194whole-run claim/no1429donation. Metadataexactgrant nowapplied; fullL6 OPEN. '
    }
    lines=text.splitlines()
    for task,state in states.items():
        found=[i for i,line in enumerate(lines) if line.startswith('| '+task+' |')]
        assert len(found)==1,task
        parts=lines[found[0]].split('|')
        parts[3]=state
        lines[found[0]]='|'.join(parts)
    text='\n'.join(lines)+'\n'
    assert p.read_bytes()==raw
    p.write_text(text,encoding='utf-8',newline='\n')
    paths=[*sources,'docs/HANDOFF.md'] if t==tree else ['docs/HANDOFF.md']
    for args in [('diff','--check','--',*paths),('add','--',*paths),('commit','-m','vault: enforce supported Linux primitive boundaries and correct test imports')]:
        subprocess.run(['git','-c','core.fsmonitor=false',*args],cwd=t,check=True)
    branch=git(t,'branch','--show-current')
    subprocess.run(['git','-c','core.fsmonitor=false','push','origin',branch],cwd=t,check=True)
    updates.append({'branch':branch,'head':git(t,'rev-parse','HEAD')})
record={'updates':updates,'files':{n:d for n,(_,d,_) in sources.items()},'preimages':{n:d for n,(_,_,d) in sources.items()},'metadata_ready':'a9ad87cf73e594c698fe4565fde480e9d6fab4ff08f04650cb488942cec86e97','metadata_peer':'fb014da0c98885f0f6fbb06d821037c8f8d96bd50eea6cc9857e5b78a85a713c','nativeCLI':{'source':'8fc3149effe42de5c9f9fd573dcfb03bdf0ba605','passed':133,'failed':12,'pins_unchanged':1300,'raw_sha256':'dcfafc5c103833f4026fff4d029a4806e2069e6f982674290a74abdd0c988fc5'},'actualWT_mypy_new':'PENDING','metadata_native':0,'full_runtime_migration':'OPEN'}
(out/'receipt.json').write_text(json.dumps(record,indent=2),encoding='utf-8',newline='\n')
print(json.dumps(record),flush=True)