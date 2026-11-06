from pathlib import Path
import ast
from collections import Counter
import hashlib
import json
import subprocess

ROOT=Path('C:/Users/NSDAA/CRYPTO')
WORK=ROOT/'.claude/worktrees/p6-attestd-runkinds'
B=ROOT/'.cache/p6-full-closure/p6-account-control-H2-20261105/logout-producer'
def sha(data):return hashlib.sha256(data).hexdigest()
def checked(work,*args):return subprocess.check_output(args,cwd=work,encoding='utf-8').strip()
assert checked(WORK,'git','branch','--show-current')=='claude/p6-attestd-runkinds'
assert checked(WORK,'git','rev-parse','HEAD')=='3ea1bd9c8642b98b9b5b760996fb6f63845c1347'
assert not checked(WORK,'git','status','--porcelain')
u=json.loads((B/'effective43-union-20261105/UNION_MAP.json').read_text(encoding='utf-8'))
base=json.loads(Path(u['basis']['manifest_absolute']).read_text(encoding='utf-8'))
assert len(base['files'])==2271
for name,digest in base['files'].items():
    if name!='docs/HANDOFF.md':
        assert sha((WORK/name).read_bytes())==digest,('unexpected_parent_source_change',name)
members={r['path']:Path(r['source_absolute']) for r in u['paths']}
assert len(members)==43 and not u['conflicts']
for row in u['paths']:
    assert sha(Path(row['source_absolute']).read_bytes())==row['sha256'],row['path']
root_files=B/'implementation/root/files'
members['src/trader_safebox/data/MANIFEST.toml']=root_files/'src/trader_safebox/data/MANIFEST.toml'
assert sha(members['src/trader_safebox/data/MANIFEST.toml'].read_bytes())=='1b7775a751a5414667ef23cf64883959a39600ceb86c84f78a5b6f937c0e0bcf'
helper=json.loads((B/'implementation/helper-nostart-v2/SOURCE_READY.json').read_text(encoding='utf-8'))
assert sha((B/'implementation/helper-nostart-v2/INDEPENDENT_DELTA_REVIEW_UID.json').read_bytes())=='380e22f4551b53e6a1b631c19147aa6065bade9327bb824065402db26b54220c'
for name,digest in helper['source_pins'].items():
    path=B/'implementation/helper-nostart-v2/files'/name
    assert sha(path.read_bytes())==digest
    members[name]=path
assert len(members)==44
frozen={}
for name,path in members.items():
    assert not name.startswith(('/', '-')) and '..' not in Path(name).parts and '\\' not in name
    assert path.resolve().is_relative_to(ROOT.resolve())
    data=path.read_bytes()
    if name.endswith('.py'):
        tree=ast.parse(data.decode('utf-8'),filename=name)
        if name.startswith('tests/'):
            for n in ast.walk(tree):
                if isinstance(n,ast.Call) and isinstance(n.func,ast.Attribute) and n.func.attr=='parametrize' and n.args:
                    try:arg=ast.literal_eval(n.args[0])
                    except (ValueError,SyntaxError):continue
                    names=arg.split(',') if isinstance(arg,str) else arg
                    assert 'request' not in [x.strip() for x in names],name
    frozen[name]=(data,sha(data))
out=B/'integration-WIP-20261106';out.mkdir()
proof={'state':'DELIBERATE_SOURCE_INTEGRATION_WIP; NOT_READY; NATIVE_UNRUN_OR_PENDING; NO_MERGE_OR_DEPLOY',
       'parent_head':checked(WORK,'git','rev-parse','HEAD'),'base_code_head':base['head'],
       'source_basis':'Exact frozen43 union plus reviewed helperV2 separate2file delta +FILE-only MANIFEST refresh; wholeimagecontext deliberately unchanged pending actual old-fixture witness.',
       'path_count':44,'pins':{n:d for n,(_,d) in frozen.items()},
       'known_holds':['No actual corrected publisher causal/remedy result yet; queued only.',
                      'Root imagecontext original a31d has old19/25 count and homesb938 pin; expected stale fixture, native baseline4402 pending, no invented observedRED.',
                      'Helper51+2Root/E11Core89/UID138/p6Root51/Publisher15+7Root targets nativeUNRUN.',
                      'Full assembled static/nativearchitecture/currentgates/mutations/oneintegratedbatchreview/verifiedmerge/release/deploy/phase acceptance OPEN.',
                      'ActualRootfactory/CoreRW-RootRO context topology/captures/profileeligibility/retainedmetadata lookup remainOPEN.'],
       'why_publish_WIP':'Preserve this actual code on SAME existing PR48 and enable official tracked-source native qualification plus Claude disjoint stacked image-input repair. No unfinished auto-merge or acceptance inference.',
       'literal_AST_and_reserved_request_preflight':True,
       'release_classification':'PERMISSION_WIDENING at leastCORE/TW7 andSAFE_BOX/IMAGE as applicable, not approved release; no SIZE/LOCKED/approval waiver'}
(out/'SOURCE_PROOF_BEFORE_WRITE.json').write_text(json.dumps(proof,indent=2)+'\n',encoding='utf-8')
# Re-read both sources and destinations before serial adoption; no other owner edits these paths.
assert checked(WORK,'git','rev-parse','HEAD')==proof['parent_head'] and not checked(WORK,'git','status','--porcelain')
for name,(data,digest) in frozen.items():
    assert sha(members[name].read_bytes())==digest
    target=WORK/name
    assert target.resolve().is_relative_to(WORK.resolve())
    if name in base['files']:assert sha(target.read_bytes())==base['files'][name]
    else:assert not target.exists()
for name,(data,_) in frozen.items():
    target=WORK/name;target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(data)
assert all(sha((WORK/n).read_bytes())==d for n,(_,d) in frozen.items())
path=WORK/'docs/HANDOFF.md';old=path.read_bytes();lines=old.decode('utf-8').splitlines()
message=('**P6 genuine HUMAN account LOGOUT/REMOVE producer CLAIM (ROOT01a187fc / win-naji; SAME PR48):** '
 'DELIBERATE INTEGRATION WIP, NOT_READY: copy exact reviewed44path source from virtual43union6ebd +separate helperV2 into existingbranch3ea parent; code was cache-only untilthiscommit. '
 'CoreV2dfc/a443+e547 sourceIR, UIDV3058/9b134+0ebbe sourceIR, p6V3b37/cc91+ee608, Rootpublisher5a606+da548, Scopef531/1563+1a897, helperV273b6/900e+380e sourceIR; boundedsource0 is not integrated/nativeacceptance. '
 'HelperV1 STATUS-only archived; V2 additionally typed private exact CALL/LOGIN mismatch, sameownedtask+errorpre-send only, no genericHeld/OSError/partialsend/auth/protocol/cleanup waiver or clearingheld; per-providerbackenddebt/wholefindingintegrationOPEN. '
 'MANIFEST1b7775a7 now295FILEinventory rows vs291:6originalhashes+4newFILEmembers then2helperV2hashupdates; allPIN/INVAR/deps/kinds exact. '
 'WHOLEimagecontexta31d intentionallyunchanged pendingactualoldfixture native4402 (old19/25/homesb938); expectedstale, not yet observednativeRED. UIDchild remains its solecacheauthor AFTERactualbaseline. '
 'Target nativeRootpublisher correctedb185/c6 baseline32132/3684/63170, p6ordering18060/imagefixture4402 queued; originalfixture15/c6Root failedBEFOREtarget4e4f/4fa7 keptunqualified. Obsoleteinvalidb185queued63894 interrupted1, no nativeclaim. '
 'Core89/UID138/p6Root51/helper51+2Root/pub15+7Root UNRUN/PENDING; allindividualstatic evidence bounded, actualwhole integratedstatic/nativearchitecture/currentfullgates/mutations/ONEintegratedbatchreview/verifiedmerge/release/deploy/full5/6 OPEN. '
 'No actualRootfactory/Clock/topology/CoreRW-RootRO/category/capturedCLI/eligibleprofile/retainedlookup completion. Unsupported remainsHELD; retainedneverresendsRUN. '
 'Root keepsimage/MANIFEST/Docker/buildcontext/Scope serializedownership; Claude10exclusive repairpaths releasedf668 disjoint. ThisWIP enablesactualtrackedsource qualification andClaudestackedimageidentitywork; neverautoMerge/deployunfinished. '
 'PERMISSION_WIDENING at leastCORE/TW7/SafeBoxasapplicable, no LOCKED/SIZE/approval waiver. Exactproof .cache/p6-full-closure/p6-account-control-H2-20261105/logout-producer/integration-WIP-20261106/SOURCE_PROOF_BEFORE_WRITE.json. '
 'Next: run assembledstrictstatic/affectedarchitecture+officialnative new/affectedscope, correct actual imagefixture afterbaseline, retainallfailures and publish exacthead; wholephase stillOPEN.')
for prefix,new in [('- **P6 genuine HUMAN account LOGOUT/REMOVE producer CLAIM','- '+message),
                   ('| P6 genuine HUMAN LOGOUT/REMOVE producer |','| P6 genuine HUMAN LOGOUT/REMOVE producer | Root01a187fc / E11 Core / UID harness+imagefixture / p6 Root | '+message+' |')]:
    indices=[i for i,x in enumerate(lines) if x.startswith(prefix)];assert len(indices)==1
    lines[indices[0]]=new
i=lines.index('## ملخص للمستخدم (Arabic summary for the user)')
lines[i+2:i+2]=['- ROOT نشر دمج مصدر WIP للملفات44 على فرع PR48 القائم لحفظه وفحصه فعليًا وتمكين إصلاح كلاودي المنفصل للصورة. هذا ليس جاهزًا للدمج أو النشر: فحوصه الفعلية والمجمّعة ما زالت معلّقة، وfixture الصورة القديمة محفوظة حتى نتيجة فحصها. لم تُغلق٥/٦.','']
assert path.read_bytes()==old
path.write_text('\n'.join(lines)+'\n',encoding='utf-8',newline='\n')
changed=checked(WORK,'git','diff','--name-only').splitlines()
untracked=checked(WORK,'git','ls-files','--others','--exclude-standard').splitlines()
assert set(changed+untracked)<=set(frozen)|{'docs/HANDOFF.md'}
subprocess.run(['git','diff','--check'],cwd=WORK,check=True)
subprocess.run(['git','add','--',*sorted(frozen),'docs/HANDOFF.md'],cwd=WORK,check=True)
subprocess.run(['git','commit','-m','WIP: integrate account-operation source for native qualification'],cwd=WORK,check=True)
head=checked(WORK,'git','rev-parse','HEAD')
assert all(sha((WORK/n).read_bytes())==d for n,(_,d) in frozen.items())
subprocess.run(['git','push','origin','claude/p6-attestd-runkinds'],cwd=WORK,check=True)
assert checked(WORK,'git','ls-remote','origin','refs/heads/claude/p6-attestd-runkinds').split()[0]==head
proof.update(state='PUBLISHED_WIP_NOT_READY_NATIVE_PENDING_NO_PHASE_ACCEPTANCE',head=head,
             actual_source_paths_changed=len(changed+untracked)-1,branch_push_verified=True)
(out/'PUBLISHED_WIP.json').write_text(json.dumps(proof,indent=2)+'\n',encoding='utf-8')
print(json.dumps({k:v for k,v in proof.items() if k!='pins'}),flush=True)
