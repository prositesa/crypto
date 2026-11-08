from pathlib import Path
import ast
import hashlib
import json
import subprocess

R=Path('C:/Users/NSDAA/CRYPTO');W=R/'.claude/worktrees/p5-native-paper-issuer'
A=Path(__file__).parent/'active-current155-v1'
OURS='1ea21c94c6bdadfd3539f5f94a4002632eb4a352'
THEIRS='1f21d4c807f6fdd2e19abe251db4ad1a7bd2e7d0'
def git(*args):return subprocess.check_output(['git',*args],cwd=W)
assert git('rev-parse','HEAD').decode().strip()==OURS
assert git('rev-parse','MERGE_HEAD').decode().strip()==THEIRS
assert git('diff','--name-only','--diff-filter=U').decode().splitlines()==['docs/HANDOFF.md']
p=W/'docs/HANDOFF.md';b=p.read_bytes();t=b.decode('utf-8')
assert t.count('<<<<<<< HEAD')==t.count('=======')==t.count('>>>>>>> '+THEIRS)==1
before,rest=t.split('<<<<<<< HEAD\n',1);ours,rest=rest.split('=======\n',1);theirs,after=rest.split('>>>>>>> '+THEIRS+'\n',1)
current='ROOT155 CURRENT bounded clock supplier integrated as ordinary DEVELOPMENT dependency into SAME149: source1f21/prod153/current379 fixture qualified through actual28+11+3=42distinctARM/CLEAN, result36c76b9e5e88bc5132341bd0a008d097fe9060fea8271a7ab3d033b7922278af. Existing Root/E11/UID integrated source reviews reused, not wholeunion/nativeACTIVE/default500 acceptance. E11 owns current149 ACTIVE fixture followup; initialfreshS9 actual7distinct+G1+25schema+18prepared retained separately. All historical pending/running claims below are retained chronology, superseded by current task rows/Now.'
historical=[]
for paragraph in (ours+'\n'+theirs).strip().split('\n\n'):
    if paragraph.strip():
        historical.append(paragraph if paragraph.startswith('HISTORICAL ') else 'HISTORICAL MERGE CHECKPOINT '+paragraph)
resolved=before+current+'\n\n'+'\n\n'.join(historical)+'\n\n'+after
assert not any(marker in resolved for marker in ('<<<<<<<','=======','>>>>>>>'))
assert 'E11 / e11_takeover / win-naji CURRENT SAME149 ACTIVE_CURRENT155 CLAIM' in resolved
assert 'ROOT_REMAIN3_RESULT42 SHA36c76b9e' in resolved
nl='\r\n' if b'\r\n' in b else '\n'
p.write_bytes(resolved.replace('\r\n','\n').replace('\n',nl).encode('utf-8'))
products=git('diff','--name-only',OURS,'--','src').decode().splitlines()
expected=[
 'src/trader/admin/ctl/market_real_wiring.py',
 'src/trader/admin/ctl/market_source.py',
 'src/trader/admin/ctl/paper_clock_binding.py',
 'src/trader/sys/service/paper_clock.py',
 'src/trader/sys/service/paper_funding.py',
]
assert products==expected,(products,expected)
for f in expected+['tests/unit/service/test_native_paper_market_clock.py']:
    assert (W/f).read_bytes()==git('show',THEIRS+':'+f),f
prior=json.loads((A/'BEFORE_SOURCE_CLAIM.json').read_text(encoding='utf-8'))
for f,digest in prior['files'].items():
    if f not in expected:
        assert hashlib.sha256((W/f).read_bytes()).hexdigest()==digest,f
funding='src/trader/sys/service/paper_funding.py'
old=ast.parse(git('show',OURS+':'+funding).decode('utf-8'));new=ast.parse((W/funding).read_text(encoding='utf-8'))
nonimports=lambda t:ast.dump(ast.Module(body=[n for n in t.body if not isinstance(n,(ast.Import,ast.ImportFrom))],type_ignores=[]))
assert nonimports(old)==nonimports(new),'funding original source/maths/guards must remain exact'
base=git('merge-base',OURS,THEIRS).decode().strip()
agent_old=git('show',OURS+':AGENTS.md').decode('utf-8')
agent_new=(W/'AGENTS.md').read_text(encoding='utf-8')
for phrase in ('_codec_typed','PaperFinancialRepository','_saved'):
    if phrase in agent_old:assert phrase in agent_new,phrase
proof={'grade':'ORDINARY_DEVELOPMENT_MERGE_SOURCE_QUALIFIED_NOT_NATIVE_UNION_ACCEPTANCE','parents':[OURS,THEIRS],'merge_base':base,'conflict':'ONLYHANDOFF/3stages saved; bothoriginalblocks preserved historical plus one currentRoot42 entry; ownACTIVE claim retained','product_delta_exact_incoming5':expected,'Rootclocktest':'BYTE_EXACT1f21','funding':'WHOLE module AST excludingimports EXACTours; ONLY2definingprivatealiases. PR162/fa9 sourcefieldguards/forecast/math/deadlines retainedexact, no oldSource overwrite. Existing16248boundednativeproofs reusedonlyexactunchangedinputs; newRootSourceclassguard dependency currentness needsnewfixture scope.','protected_current149_files_byte_exact':{f:d for f,d in prior['files'].items() if f not in expected},'AGENTS':'auto semanticunion/bothsource lessons retained; no manualoverwrite','next':'commit/push then genuinefreshGR1-S9-ACTIVEFULL-nativewiring test ownfile; source/statics/currentPG/Rootreview/nativeafter','native':'NONE; existing7/42/48 not wholemergeacceptance'}
(A/'ORDINARY_155_SOURCE_INPUT_QUALIFICATION.json').write_text(json.dumps(proof,indent=2)+'\n',encoding='utf-8')
subprocess.run(['git','add','docs/HANDOFF.md'],cwd=W,check=True)
subprocess.run(['git','commit','-m','merge: preserve current PAPER producers with reviewed clock ownership guards'],cwd=W,check=True)
subprocess.run(['git','push','origin','HEAD'],cwd=W,check=True)
assert not git('status','--porcelain').strip()
print(json.dumps({'head':git('rev-parse','HEAD').decode().strip(),'proof_sha256':hashlib.sha256((A/'ORDINARY_155_SOURCE_INPUT_QUALIFICATION.json').read_bytes()).hexdigest(),'changed_products':products}))
