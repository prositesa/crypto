from pathlib import Path
import datetime
import hashlib
import json
import subprocess

R=Path('C:/Users/NSDAA/CRYPTO')
B=R/'.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1'
P=B/'native-core-schema-export-proposal-v1/preflight/PRE_EDIT_PREFLIGHT_RESULT_v2.json'
E=B/'native-core-schema-export-proposal-v1/root-before-cache-edit-claim-v1'
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
assert sha(P)=='7932a3d1c41ee6e4d7307b19240c2f0a4289ba6f5d6dbbefa980bc8098c0852b' and not E.exists()
j=json.loads(P.read_text(encoding='utf-8'));W=Path(j['base']['worktree'])
for group in ['Core5_before_after_exact','test6_before_after_exact','finite_wire_ARCH_doc_companions_proposed','read_only_held_inputs']:
 for n,row in j[group].items():assert sha(W/n)==row['sha256'],n
for n,row in j['effective'].items():assert sha(R/n)==row['sha256'],n
def g(*a):return subprocess.check_output(['git',*a],cwd=R).decode('utf-8').strip()
assert not g('status','--porcelain=v1')
stamp=datetime.datetime.now(datetime.UTC).isoformat()
claim={'at':stamp,'status':'BEFORE_CACHE_PROPOSAL_IMPLEMENTATION_ONLY_NO_PHYSICAL_SOURCE_LEASE',
'owner':'RootP6Codex01a1d35d-6f16 / p6_http_source cache proposal only / win-naji',
'P5_source_owner':'01a1d35d-362d-72b2-9d1e-b6f979dd9599; explicit readonly/cacheproposal grant; source5/test6 and developmentjoin remain HOLD',
'base':j['base'],'diagnostic_e9c_snapshot':j['e9c_snapshot'],'preflight_sha256':sha(P),
'source5_before':j['Core5_before_after_exact'],'test6_before':j['test6_before_after_exact'],
'finite_companion4_before':j['finite_wire_ARCH_doc_companions_proposed'],'held_input_pins':j['read_only_held_inputs'],
'effective':j['effective'],'effective_scope':j['effective_scope_reused'],
'Meta202_dependency':'Exact e557 metadata10 copied/qualified separately as UNQUALIFIED planned dependency overlay only; preserve current owner runtimea130/Store-R17-health-constructor-collector and original tests. No ordinary development join or physical source overwrite granted.',
'proposed_NEW_ABI':'Root0-only closed READ release.schemas over existing core.sock and original AdminWire1. Exact ordered core.db+market.db rows with six genuine SchemaFact fields/native types. Unknown->typedUNAVAILABLE/HOLD. No caller database/path/version/UID/clock/authority fields and no PAPER substitution or manifest-range facts.',
'budget_lifetime':'Reuse existing async WriterThread.read_snapshot/ReaderThread for core fact without Writer queue or blocking event loop. Original MarketSchemaOwner synchronous getter through original service-owned RetainedJob. One caller outer deadline governs admission/result; do not invent existing absolute physical deadline for relative APIs. Late work remains retained and physically quiesced/reaped before Store.close through original AdminServerFactory/_ResourceClose. Prefer app byteheld if existing retirement hook suffices after qualified dependency.',
'allowed_destination':'Only immutable proposal/source/evidence under existing B/native-core-schema-export-proposal-v1. Original physical/source/index/HF/PR/worktrees/branches untouched by author. Root canonicalHF owns currentclaim. No replacement project/memory.',
'allowed_work':'Produce concrete minimal source5/test6 + exact finite architecture/doc companion proposal and optional separately pinned metadata dependency overlay; byte/AST inverses, old test/function preservation, selectors/census/reservedrequest, public-source static qualification. Stop and record unresolved exact join conflicts/extra scope instead of silently replacing files or using getattr/stub authority.',
'not_granted':['No physicalP5/Core5/test6/Nativeproduct9 edits','No consumer2 or supervisor._release_finish third parser edits; separate future lease','No generic architecture grants/peer/socket/path/UID/API permissions','No RootSQLite/newWriter/exchange/financial/risk/approval mutations','No actualproduct imports/pytest/PG/Docker/build/SSH/nativeRoot/ARM/router/RouterOS/deploy/LIVE','No Meta202 main/development merge or new branch/PR before sourceowner release'],
'next':'Concrete cached implementation/static/inverses/freeze -> P5 sourceowner independentreview of goal/dependency join -> exact physical lease if qualified, then actual gates/native/default/full6 remain OPEN.'}
E.mkdir();(E/'CLAIM.json').write_bytes((json.dumps(claim,indent=2)+'\n').encode('utf-8'));cs=sha(E/'CLAIM.json')
hp=R/'docs/HANDOFF.md';raw=hp.read_bytes();ls=raw.decode('utf-8').splitlines()
key='CORE_SCHEMA_ROOT_READ_PROPOSAL CURRENT';assert not any(key in l for l in ls)
anchor=[i for i,l in enumerate(ls) if l.startswith('ANSWER ') and 'NATIVE_RELEASE_L10_PRODUCER_CURRENT' in l];assert len(anchor)==1
line=(f'ANSWER {stamp} TO ROOT / CODEX-P5: '+key+' BEFORE_CACHE_ONLY_IMPLEMENTATION '+cs+'. '
'P5explicitreadonly-cacheproposalgrant/audit9993/preflight7932; actualownerW wf_716d3a0b-6d1-1 H06eccff6/T1dbb97/e9cancestor; Core5/test6/Store12publicbeforeafterRAW-indexexact/selectedclean/runtimea130. '
'p6_http_source ownsONLYcachedproposal atB/native-core-schema-export-proposal-v1 underroot-before-cache-edit-claim-v1/CLAIM.json; originalsP5source/index/HF/PR/branchesheld. '
'NewproposedRoot0-onlyrelease.schemas existingcore.sock/AdminWire1/exactcore-marketSchemaFactpair; no existingAPIclaim/RootDB/Writer/financialauthority. '
'OriginalasyncReaderThread+serviceRetainedJob/oneouterresultdeadline/lateworkretained+existingfactoryquiesce-reapbeforeStore; no inventedabsolutephysicalbudget. '
'Meta202e557 dependencyoverlayplannedUNQUALIFIED/no physicaljoin/no wholefileoverwrite/preserveR17-health-constructors-collectors. '
'Source5/test6+finiteARCH/doc4beforepins/effectiveL10-AMEND5-QSI3/B12held; no consumer2/kernelthird/parserlease/newRootAPI. '
'NEXT concretecacheimplementation/static/inverses/census/proposalreview beforeanyphysicalsourcelease/gates/native/default/full6. No runtime/Root/build/nativegrant.')
ls.insert(anchor[0]+1,line)
row='| P6 Root-only Core schema read cache proposal |'
assert not any(l.startswith(row) for l in ls)
anchor=[i for i,l in enumerate(ls) if l.startswith('| P6 L10 bundle and manifest |')];assert len(anchor)==1
ls.insert(anchor[0]+1,row+' RootP6Codex01a1d35d-6f16 / p6_http_source CACHEONLY / win-naji; P5 owner01a1d35d-362d | BEFORE cacheclaim'+cs[:8]+'/preflight7932/audit9993; base06ec/ownerruntimea130. NewRoot0-onlyrelease.schemas proposal source5/test6+finite4companions, originalReaderThread+RetainedJob/physicalreap. Meta202dependencyUNQUALIFIED/no physicalsourcejoin/lease/consumers/runtime. NEXT cachecode/static/inverses/freeze/P5review; full6OPEN. |')
ids=[i for i,l in enumerate(ls) if l.startswith('- المرحلة٦ مفتوحة.')];assert len(ids)==1
ls[ids[0]]='- المرحلة٦ مفتوحة. نجحت١٣٤ حالة لإصلاح اتصال السوق مع التنظيف وثبات المصدر. إصلاح ترتيب الواجهة اجتاز مراجعة المصدر وفحصه الأصلي الحالي؛ إعادة الحالة الفاشلة جاهزة. حُجز مقترح معزول لقراءة حقائق المخطط منCore إلىRoot، دون تعديل ملفات المالك النشطة أو ادعاء أن الربط منفذ. PAPER والقبول الكامل باقيان.'
new=('\n'.join(ls)+'\n').encode('utf-8');assert hp.read_bytes()==raw;(E/'BEFORE_HANDOFF.md').write_bytes(raw);hp.write_bytes(new)
for a in [['add','--','docs/HANDOFF.md'],['diff','--cached','--check'],['commit','-m','Claim cached bounded Core schema export proposal on frozen P5 source'],['push','origin','HEAD:main']]:subprocess.run(['git',*a],cwd=R,check=True)
head=g('rev-parse','HEAD');assert g('ls-remote','origin','refs/heads/main').split()[0]==head
(E/'PUBLICATION.json').write_bytes((json.dumps({'at':stamp,'claim_sha256':cs,'main_claim_commit':head,'remote_verified':True,'source_originals_untouched':True,'cache_only':True,'before_cacheimplementation':True},indent=2)+'\n').encode('utf-8'))
print('CLAIM',cs,'MAIN',head,flush=True)
