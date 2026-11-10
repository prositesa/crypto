from pathlib import Path
import ast
import datetime
import hashlib
import json
import os
import subprocess

root=Path('C:/Users/NSDAA/CRYPTO')
work=root/'.claude/worktrees/p5-paper-operating-recovery'
out=root/'.cache/p6-full-closure/native-execution-prerequisites-20261107/native-paper-entry-preflight-v1/initial-s9-source-v1/nonempty-recovery-v1/current-bridge-source-v1/review-remedy-v1/capture-fixture-api-v1'
assert not out.exists()
env=dict(os.environ,GIT_OPTIONAL_LOCKS='0')
def git(*args):
    return subprocess.run(['git','-c','core.fsmonitor=false',*args],cwd=work,env=env,check=True,capture_output=True).stdout.decode('utf-8').strip()
assert git('rev-parse','HEAD')=='e5d30f2e4d85dae32899383c7943966c56c3c176'
assert not git('status','--porcelain=v1','--untracked-files=all')
hf=work/'docs/HANDOFF.md'
raw=hf.read_bytes()
s=raw.decode('utf-8').replace('\r\n','\n')
anchor='## Now (current entries only)\n'
assert s.count(anchor)==1
entry='ANSWER '+datetime.datetime.now(datetime.UTC).strftime('%Y-%m-%d %H:%M UTC')+' TO ROOT: Rootsuccessor CLAIMS SAMEe5W test-onlycapturefixture API repair. ActualFIRST38 local29PASS9FAIL2e2cb596/CLEAN preserved; ninecases use nonexistent issuer.check ininline restored healthy path, actual _NativePaperIssuer.canonical(current=...) is definition. No productchange; SourceIR59b/e5products/other29held. ClaimBEFOREedit, ONEidentifier thencompileASTABI/static1/freeze andonlyfailed9local; nativeFIRST38afterqualification.\n'
s=s.replace(anchor,anchor+'\n'+entry,1)
assert hf.read_bytes()==raw
hf.write_text(s,encoding='utf-8',newline='\n')
git('add','--','docs/HANDOFF.md')
print(git('commit','-m','Claim actual issuer API repair in recovery fixture'))
git('push','origin','codex/p5-paper-operating-recovery')

out.mkdir()
test=work/'tests/unit/service/test_native_paper_operating_recovery.py'
old=test.read_bytes()
(out/'ORIGINAL_FAILED_TEST.py').write_bytes(old)
node=next(n for n in ast.parse(old).body if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='_COLD_OPERATING_CAPTURE' for t in n.targets))
assert isinstance(node.value,ast.Constant) and isinstance(node.value.value,str)
inline=node.value.value
original_calls=[n for n in ast.walk(ast.parse(inline)) if isinstance(n,ast.Call) and isinstance(n.func,ast.Attribute) and isinstance(n.func.value,ast.Name) and n.func.value.id=='issuer']
assert len(original_calls)==1 and original_calls[0].func.attr=='check'
product=ast.parse((work/'src/trader/risk/native_paper.py').read_text(encoding='utf-8'))
kind=next(n for n in product.body if isinstance(n,ast.ClassDef) and n.name=='_NativePaperIssuer')
methods={n.name:n for n in kind.body if isinstance(n,ast.FunctionDef)}
assert 'check' not in methods and 'canonical' in methods
canonical=methods['canonical']
assert [a.arg for a in canonical.args.kwonlyargs]==['current']
assert ast.literal_eval(canonical.args.kw_defaults[0]) is True
factory=next(n for n in product.body if isinstance(n,ast.FunctionDef) and n.name=='_native_paper_issuer')
assert isinstance(factory.returns,ast.Name) and factory.returns.id=='_NativePaperIssuer'
before='    issuer.check(current=False)'
after='    issuer.canonical(current=False)'
text=old.decode('utf-8')
assert text.count(before)==1
new=text.replace(before,after,1)
assert new.replace(after,before,1).encode('utf-8')==old
new_tree=ast.parse(new)
fixed_node=next(n for n in new_tree.body if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='_COLD_OPERATING_CAPTURE' for t in n.targets))
compile(fixed_node.value.value,'<actual-capture-fixture>','exec')
calls=[n for n in ast.walk(ast.parse(fixed_node.value.value)) if isinstance(n,ast.Call) and isinstance(n.func,ast.Attribute) and isinstance(n.func.value,ast.Name) and n.func.value.id=='issuer']
assert len(calls)==1 and calls[0].func.attr=='canonical' and len(calls[0].keywords)==1
assert calls[0].keywords[0].arg=='current' and ast.literal_eval(calls[0].keywords[0].value) is False
test.write_text(new,encoding='utf-8',newline='\n')

commands=[
    [str(root/'.venv/Scripts/ruff.exe'),'check','tests/unit/service/test_native_paper_operating_recovery.py'],
    [str(root/'.venv/Scripts/ruff.exe'),'format','--check','tests/unit/service/test_native_paper_operating_recovery.py'],
    [str(root/'.venv/Scripts/python.exe'),'-I','-B','-X','utf8','-m','mypy','--config-file','pyproject.toml','tests/unit/service/test_native_paper_operating_recovery.py']
]
statics=[]
for i,cmd in enumerate(commands,1):
    run=subprocess.run(cmd,cwd=work,env=env,capture_output=True)
    (out/f'STATIC-{i}.stdout.log').write_bytes(run.stdout)
    (out/f'STATIC-{i}.stderr.log').write_bytes(run.stderr)
    statics.append({'argv':cmd,'exit':run.returncode})
    assert run.returncode==0,(i,run.stdout[-1800:],run.stderr[-1800:])
agents=work/'AGENTS.md'
agents.write_text(agents.read_text(encoding='utf-8').rstrip()+'\n\n- Inline Python subprocess fixture strings are not type-checked as executable code by Mypy. Before their first run, compile them and validate concrete method owners, method names and keyword arguments against the actual Source AST; a similarly named issuer from another boundary does not share its API.\n',encoding='utf-8',newline='\n')
ledger=work/'docs/spec/mistakes-ledger.md'
ledger.write_text(ledger.read_text(encoding='utf-8').rstrip()+'\n\n### 2026-11-10 Root: inline recovery fixture borrowed another issuer API\n\nFIRSTlocal38 on e5 was29PASS9FAIL, actual2e2cb596 preserved. The nine capture-origin cases correctly reached restoration but called nonexistent _NativePaperIssuer.check(current=False); the actual concrete API is canonical(current=False). Static Mypy treats that subprocess program as a string. Root replaced only this identifier, compiled its real inline AST and verified the method/keyword against actual Source class/factory. All payloads/assertions/donors and product bytes stay held; only failed9 local then FIRSTnative38 after qualification, no29 replay or product fix claim.\n',encoding='utf-8',newline='\n')
raw=hf.read_bytes()
s=raw.decode('utf-8').replace('\r\n','\n')
s=s.replace('ClaimBEFOREedit, ONEidentifier thencompileASTABI/static1/freeze andonlyfailed9local; nativeFIRST38afterqualification.', 'ClaimBEFOREeditcomplete; ONEidentifier check→canonical inversewholefile exact, actualclass/factory/kwFalse ABIcompiledASTverified, static3GREEN. Other29/e5productheld; ONLYfailed9local andFIRSTnative38aftercurrentqualification, allUNRUNonrepairedsource.',1)
lines=s.splitlines(keepends=True)
hits=[i for i,l in enumerate(lines) if l.startswith('| P5 nonempty S9 operating recovery facts |')]
assert len(hits)==1
lines[hits[0]]='| P5 nonempty S9 operating recovery facts | RootfixtureAPIrepair / win-naji; SAMEbranch | e5product+IR59b held; FIRSTlocal29PASS9fixtureFAIL2e2 preserved. TEST-only ONEinline check→canonical actualissuerAPI, wholeinverse/compiledASTABI/static3GREEN; old29held/notreplayed. Currentqualification thenfailed9only/FIRSTnative38. Actualeffectsclosedpositive/default/midnight/fullS9HOLD. |\n'
s=''.join(lines)
summary='- استعادة PAPER غير الفارغة:'
ls=s.splitlines(keepends=True)
hits=[i for i,l in enumerate(ls) if l.startswith(summary)]
assert len(hits)==1
ls[hits[0]]='- استعادة PAPER غير الفارغة: مراجعة الإصلاحين أقفلت على المصدر، والفحص الأول نجح في٢٩ حالة وفشل في٩ بسبب اسم استدعاء خاطئ داخل إعداد الاختبار. صُحح الاسم وفق الواجهة الفعلية ونجحت الفحوص الساكنة؛ التالي الحالات٩ الفاشلة فقط ثم أول فحص على الراوتر. الاستعادة الفعلية والتشغيل الكامل والقبول باقية.\n'
assert hf.read_bytes()==raw
hf.write_text(''.join(ls),encoding='utf-8',newline='\n')
git('diff','--check')
git('add','--','tests/unit/service/test_native_paper_operating_recovery.py','AGENTS.md','docs/HANDOFF.md','docs/spec/mistakes-ledger.md')
print(git('commit','-m','Use the actual native issuer API in recovery capture fixture'))
git('push','origin','codex/p5-paper-operating-recovery')
head=git('rev-parse','HEAD')
tree=git('rev-parse','HEAD^{tree}')
assert not git('status','--porcelain=v1','--untracked-files=all')
proof={'head':head,'tree':tree,'scope':'TEST_ONLY_ONE_INLINE_IDENTIFIER_NO_PRODUCT_CHANGE','base':'e5d30f2e4d85dae32899383c7943966c56c3c176','original_result_sha256':'2e2cb5969663719dd99a3938c60fb3d784d06b2fa854871c76990c002c6b7e3b','original29PASS_retained_not_replayed':True,'whole_test_inverse_only_check_to_canonical':True,'actual_issuer_method_keyword_factory_AST_preflight':True,'statics':statics,'next':'currentdefaultPG; failed9local only thenFIRSTnative38; no fullS9grant'}
(out/'FROZEN.json').write_text(json.dumps(proof,indent=2)+'\n',encoding='utf-8')
print(json.dumps({'head':head,'tree':tree,'packet_sha256':hashlib.sha256((out/'FROZEN.json').read_bytes()).hexdigest()}))
