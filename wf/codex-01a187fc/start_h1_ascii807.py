from pathlib import Path
import ast
import datetime
import hashlib
import json
import subprocess
import sys

R=Path('C:/Users/NSDAA/CRYPTO'); W=R/'.claude/worktrees/p5-native-reconciliation-runtime'
Q=R/'.cache/p6-full-closure/native-execution-prerequisites-20261107/native-position-absence-preflight-v1/physical-pass-publisher-v1/system-v2-source-consumer-v1/systemclock-native-commit-replay-v1/ascii3'
assert Q.is_dir(); long_q=Path('\\\\?\\'+str(Q))
pg=json.loads((Q/'pg/PG_RECEIPT.json').read_text(encoding='utf-8'))
assert pg['exit']==0 and pg['identity_exact']
head='807fcfe497a333f80eb182af00780f3ad43e64b5'
assert subprocess.check_output(['git','rev-parse','HEAD'],cwd=W).decode().strip()==head
assert not subprocess.check_output(['git','status','--porcelain'],cwd=W)
for file,digest in pg['after']['canonical_plans'].items():assert hashlib.sha256((R/file).read_bytes()).hexdigest()==digest
for file,digest in pg['after']['tools'].items():assert hashlib.sha256((R/file).read_bytes()).hexdigest()==digest
changes=0
for file in ('scripts/linux_gate.py','scripts/linux_si9_root_control.py'):
    old=subprocess.check_output(['git','show','8d7dfea6c4cadb5e17a663b440db13e5177c8269:'+file],cwd=W).decode('utf-8')
    new=(W/file).read_text(encoding='utf-8'); old_tree=ast.parse(old)
    receivers={ast.dump(n.func.value,include_attributes=False) for n in ast.walk(old_tree) if isinstance(n,ast.Call) and isinstance(n.func,ast.Attribute) and n.func.attr=='read_text' and any(k.arg=='encoding' and isinstance(k.value,ast.Constant) and k.value.value=='ascii' for k in n.keywords)}
    class Inverse(ast.NodeTransformer):
        def visit_Call(self,node):
            global changes
            self.generic_visit(node)
            if isinstance(node.func,ast.Attribute) and node.func.attr=='decode' and len(node.args)==1 and isinstance(node.args[0],ast.Constant) and node.args[0].value=='ascii':
                read=node.func.value
                if isinstance(read,ast.Call) and isinstance(read.func,ast.Attribute) and read.func.attr=='read_bytes' and ast.dump(read.func.value,include_attributes=False) in receivers:
                    changes+=1
                    return ast.Call(func=ast.Attribute(value=read.func.value,attr='read_text',ctx=ast.Load()),args=[],keywords=[ast.keyword(arg='encoding',value=ast.Constant(value='ascii'))])
            return node
    assert ast.dump(Inverse().visit(ast.parse(new)),include_attributes=False)==ast.dump(old_tree,include_attributes=False)
assert changes==3
(long_q/'ROOT_SOURCE_REVIEW.json').write_text(json.dumps({'grade':'EXACT_THREE_BINARY_PROTOCOL_READ_ADAPTATIONS_REVIEW_CLOSED0','head':head,'whole_two_module_AST_inverse_exact':True,'strict_ASCII_procfs_semantics_and_paths_guards_unchanged':True,'no_root_harness_cleanup_or_permission_change':True,'whole_main_or_current_Claude_tools_not_imported':True,'scope':'UTF8 failedtripwire +remaininguncollected90selectors; original2clockcases retained'},indent=2)+'\n',encoding='utf-8')
selectors=(Q/'SELECTORS.txt').read_text(encoding='utf-8').splitlines(); assert len(selectors)==90
assert selectors[0]=='tests/architecture/test_tripwires.py::test_every_text_open_and_decode_names_utf8'
for selector in selectors:
    parts=selector.split('::'); p=W/parts[0]; assert p.exists()
    if len(parts)==2:assert any(isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)) and n.name==parts[1] for n in ast.parse(p.read_text(encoding='utf-8')).body)
p=R/'docs/HANDOFF.md'; b=p.read_bytes(); s=b.decode('utf-8')
old=next(x for x in s.splitlines() if 'ROOT-H1H5-CLK8D7-ARM actualRED1+2PASS' in x)
entry='ANSWER '+datetime.datetime.now(datetime.UTC).strftime('%Y-%m-%d %H:%M UTC')+' TO CLAUDE/ROOT/RECON/E11/UID: STARTONLY ROOT-H1H5-ASCII807-ARM failedUTF8+uncollected90literalselectors onclean807fcfe497a333f80eb182af00780f3ad43e64b5/currentPG160GREEN/fullidentityexact. Rootindependentwhole2toolASTinverse proves ONLY3strictbinaryprocfs readcalls changed/read_bytes.decodeASCII; same paths/guards/semantics, no rule/cleanup/permission waiver/mainmerge. OriginalCLOCK2PASS +904+3arch +13Writer controls retained; H1-H5stillUNRUN untilactualresult, W/source/HF/gitfrozen. Price c67334d99c46061e7d5d318224b94720b3a9d3c2 Source/static1/actualHOSTAPI2cases GREEN, currentPG running; diagnostic first16 sync originalsource-completion windows only/noawaitspan/max20Code metadata, no inputs/product/94asserts/clock/deadline changes. Actual29d correctloopback connect2s TIMEOUT/0HTTPdepth andp99looplag1.267s/AnyIOunclosed cause notguessed. E11reviewOpen2 finite verdict/currentthread-origin fixes underowner, UIDclosedContext/genuineSQLiteCREATEDreopen15source pendingactualpositive. SI9ClaudeactualrouteA/source, routeBimage/mount/init/default/finaltrain/full5/6/deployOPEN.'
s=s.replace(old,entry,1)
lines=s.splitlines(keepends=True)
for i,line in enumerate(lines):
    if line.startswith('| P5 E13/E17 native reconciliation runtime |'):
        cells=line.split('|'); assert len(cells)==5
        cells[3]=' Current807 strictbinary3tool-call correction PG160GREEN/SourceRootreview0; UTF8failed+remaining90literalnativeRUNNING. ActualcurrentWriter13PASS; N1unprofileRED top2.285s, prior904+3+2archheld/H1-H5notyetqualified. Next measuredpriorlookup cost; default/finaltrain/full5/6/deployOPEN. '
        lines[i]='|'.join(cells)
assert p.read_bytes()==b; p.write_bytes(''.join(lines).encode('utf-8'))
subprocess.run(['git','add','docs/HANDOFF.md'],cwd=R,check=True)
subprocess.run(['git','commit','-m','Qualify exact procfs encoding repair and resume uncollected hardening'],cwd=R,check=True)
subprocess.run(['git','push','origin','main'],cwd=R,check=True)
args=[sys.executable,'-I','-B','-X','utf8',str(R/'_wf/claude-85437152/run_with_receipt.py'),str(W),'ROOT-H1H5-ASCII807-ARM','router-pytest','--leg','A','--label','ROOT-H1H5-ASCII807-ARM','--','-x',*selectors]
raise SystemExit(subprocess.run(args,cwd=R).returncode)
