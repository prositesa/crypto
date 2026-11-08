from pathlib import Path
import ast
import datetime
import hashlib
import json
import re
import subprocess

R=Path('C:/Users/NSDAA/CRYPTO');W=R/'.claude/worktrees/p6-control-native-tail';Q=R/'.cache/p6-full-closure/control-fallback-tail-count-v1';Q.mkdir(parents=True,exist_ok=True)
def git(*args):return subprocess.check_output(['git',*args],cwd=W).decode('utf-8').strip()
base='e78c4fa7161f4ed17526f2ca57b8d4e2b2c42b9f';assert git('rev-parse','HEAD')==base
product='src/trader/sys/service/control_fallback_codec.py';test='tests/unit/service/test_control_fallback_codec.py'
old=ast.parse(git('show',base+':'+product));inverse=ast.parse((W/product).read_text(encoding='utf-8'))
guards=[n for n in ast.walk(inverse) if isinstance(n,ast.If) and ast.unparse(n.test)=='not 0 <= end <= len(data) == capacity or data.count(0, end) != len(data) - end'];assert len(guards)==1
guards[0].test.values[1]=ast.parse('any(data[end:])',mode='eval').body
assert ast.dump(inverse)==ast.dump(old),'unexpected product delta'
oldtests=ast.parse(git('show',base+':'+test));newtests=ast.parse((W/test).read_text(encoding='utf-8'))
newnames=['test_every_byte_of_default_capacity_padding_is_checked','test_an_exactly_full_chain_needs_no_padding_bytes']
for name in newnames:
    node=next(n for n in newtests.body if isinstance(n,ast.FunctionDef) and n.name==name);newtests.body.remove(node)
assert ast.dump(newtests)==ast.dump(oldtests),'unexpected original test change'
ag=(W/'AGENTS.md').read_text(encoding='utf-8');oldag=git('show',base+':AGENTS.md')
lesson=re.search(r'  \(63\).*?\n\n',ag,re.S);assert lesson
assert ag.replace(lesson.group(0),'',1).strip()==oldag.strip(),'unexpected rules delta'
p=W/'docs/HANDOFF.md';prior=p.read_bytes();s=prior.decode('utf-8').replace('\r\n','\n');stamp=datetime.datetime.now(datetime.UTC).strftime('%Y-%m-%d %H:%M UTC')
note=f'ANSWER {stamp} TO CLAUDE/ROOT: SAMEclaimedcontrol-tail branch SourcePREPARED, oneequivalentdecodepredicate any(data[end:]) -> fullnativezero-count. IndependentmechanicalWHOLEmoduleinverse exact/alloriginalcodec testAST exact; added9real16MiB first/middle/lastpaddingcorruptions plus1emptytailpositive, originalnative2048/500testbyteexact. Ruffcheck/format/mypy2 PASS, Rule63samechange. HostCPUbefore536a5fc only, no ARM/performanceacceptance. CurrentdefaultPG/actualLinux4controlmodules/nonauthorintegratedreview/currentARM original+candidate pending; no productdefault/deadline/custody/fsync/rowhash/cache change. Sourceproof .cache/p6-full-closure/control-fallback-tail-count-v1/SOURCE_PROOF.json.\n'
marker='## Now (current entries only)\n\n';assert s.count(marker)==1;s=s.replace(marker,marker+note+'\n',1)
lines=s.splitlines();key='| Control fallback native zero-tail scan performance |';ids=[i for i,x in enumerate(lines) if x.startswith(key)];assert len(ids)==1
lines[ids[0]]=key+' Root01a187fc win-naji / codex/p6-control-native-tail | Onepredicate equivalent fullzero-count sourceprepared, WHOLEmoduleinverse/alloldtests exact,9paddingcorruption+1emptytail tests. LocalRuff/format/mypy2PASS, Rule63samechange; no droppedbytes/guard/cache/fsync/deadline. ActualoldARM500RED retained/currentoriginalARMqueued, hostmeasure536a5fc diagnosticonly. CurrentPG/Linux4modules/nonauthorreview/actualARM/fullintegration pending. |'
s='\n'.join(lines)+'\n';assert p.read_bytes()==prior;p.write_text(s,encoding='utf-8',newline='\n')
allowed={product,test,'AGENTS.md','docs/HANDOFF.md'};assert set(git('diff','--name-only').splitlines())==allowed
record={'status':'SOURCE_PREPARATION_NATIVE_AFTER_UNRUN','base':base,'whole_product_module_single_predicate_inverse_exact':True,'whole_original_test_module_inverse_exact':True,'all_other_product_files_exact':True,'new_controls_static_cases':10,'static_checks':{'ruff':'PASS','format':'PASS','mypy_twofiles':'PASS'},'rule':63,'mathematical_invariant':'For actualbytes and0<=end<=len(data), all tailbytes arezero iff countzero in tail equals tail length. Originalbounds shortcircuit and allcanonicalrow/hash/owner/fsync logic remain exact.','performance':'OriginalactualARMdefault500 failure preserved; hostbenchmark before536a5fc notnativeacceptance. CurrentLinux/ARM/default500 after UNRUN.','paths':{path:hashlib.sha256((W/path).read_bytes()).hexdigest() for path in sorted(allowed)}}
for args in [('diff','--check'),('add','--',*sorted(allowed)),('commit','-m','perf: verify entire control journal padding with native byte count'),('push','origin','codex/p6-control-native-tail')]:subprocess.run(['git',*args],cwd=W,check=True)
record['source']=git('rev-parse','HEAD');assert not git('status','--porcelain')
out=Q/'SOURCE_PROOF.json';out.write_text(json.dumps(record,indent=2)+'\n',encoding='utf-8')
print(json.dumps({'source':record['source'],'proof_sha256':hashlib.sha256(out.read_bytes()).hexdigest(),'native':'UNRUN'}))
