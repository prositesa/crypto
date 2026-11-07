from pathlib import Path
import ast
import hashlib
import json
import subprocess

ROOT=Path('C:/Users/NSDAA/CRYPTO'); WORK=ROOT/'.claude/worktrees/p5-native-channel-scope'
Q=Path(__file__).resolve().parent/'scope-companion'; Q.mkdir(exist_ok=True)
def git(*a): return subprocess.check_output(['git',*a],cwd=WORK,encoding='utf-8').strip()
claim=json.loads((Q.parent/'SCOPE_COMPANION_CLAIM.json').read_text(encoding='utf-8'))
assert git('rev-parse','HEAD')==claim['claim_head']
paths=['tests/architecture/rules/scope.py','tests/architecture/test_tripwires.py']
assert git('diff','--name-only').splitlines()==paths
def nodes(text): return {n.name:ast.dump(n,include_attributes=False) for n in ast.parse(text).body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef))}
a=nodes(git('show','HEAD:'+paths[0])); b=nodes((WORK/paths[0]).read_text(encoding='utf-8')); assert a==b
a=nodes(git('show','HEAD:'+paths[1])); b=nodes((WORK/paths[1]).read_text(encoding='utf-8'))
assert [n for n in a if a[n]!=b.get(n)]==['test_linux_runtime_has_exact_local_network_grants_and_no_other_capability']
assert set(b)-set(a)=={'test_e17_native_channel_grant_names_exact_read_only_unix_context'}
pins={p:hashlib.sha256((WORK/p).read_bytes()).hexdigest() for p in paths}
consumer=hashlib.sha256((WORK/'src/trader/sys/service/sbox_channel.py').read_bytes()).hexdigest()
assert consumer=='896bce80e1234007ab2e56577e02574d8019af338c6d52cb652423085004adcc'
selectors=['tests/architecture/test_tripwires.py::'+n for n in ('test_step_1b_scope_law_holds_in_src','test_every_phase_2_grant_is_used_so_that_none_can_hide_a_later_breach','test_linux_runtime_has_exact_local_network_grants_and_no_other_capability','test_e17_native_channel_grant_names_exact_read_only_unix_context')]
for selector in selectors:
    name=selector.split('::')[1]
    t=ast.parse((WORK/paths[1]).read_text(encoding='utf-8'))
    funcs=[n for n in t.body if isinstance(n,ast.FunctionDef) and n.name==name]; assert len(funcs)==1
    assert not funcs[0].decorator_list
r={'status':'EXACT_TWO_FINDING_COMPANION_SOURCE_IMPLEMENTED_STATIC_GREEN_NATIVE_UNRUN','owner':'Root01a187fc / win-naji','claim':claim,'source_pins':pins,'consumer_sha256':consumer,'scope':'Only socket peer metadata + fixed AF_UNIX gate.read/stream.attach grant; original scanner/class/function ASTs all exact','test_delta':'Original three server rows/document assertions retained; exact five-row closure + actual one socket import/two metadata attributes/one fixed opener/one fixed endpoint binding. All other old test ASTs exact.','static_checks':[{'command':'ruff check two actual paths','exit':0},{'command':'ruff format --check two actual paths','exit':0},{'command':'mypy --strict two actual paths','exit':0}],'literal_selectors':selectors,'expected_cases':4,'native_unrun':True,'integrated_review':'OPEN_ONE_BATCH','phase_accepted':False}
(Q/'SOURCE_READY.json').write_text(json.dumps(r,indent=2)+'\n',encoding='utf-8')
(Q/'SELECTORS.txt').write_text('\n'.join(selectors)+'\n',encoding='utf-8')
status=('Exact two E17 SCOPE-NET findings are now granted for sbox_channel socket metadata and fixed AF_UNIX read/stream opener, source pins '+pins[paths[0]][:12]+'/'+pins[paths[1]][:12]+'. '
 'Original scanner functions/classes and all other original grant tables are unchanged; only RUNTIME_GRANTS gains the two exact rows. '
 'The existing runtime closure test retains original server rows/documents and closes all five rows. New actual-source tripwire requires exactly one socket import, SOL_SOCKET/SO_PEERCRED only, one original fixed opener and one immutable fixed endpoint binding. '
 'No runtime source/MANIFEST/dependency/remote/write/secret/process/slot/consent/GO-LIVE change. Actual consumer remains896bce80. '
 'Ruff/check/format/strict mypy two paths GREEN. Four literal affected scope/unused-grant/runtime/new-context cases preflight as real undecorated functions without test import; native UNRUN, independent integrated review OPEN. '
 'Evidence: .cache/p6-full-closure/native-image-channel-profile-20261107/scope-companion/SOURCE_READY.json. '
 'Next: original native focused architecture4, ONE nonauthor integrated source/evidence review, then ordinary integration into UID same PR134 continuation and current full gates. Full E17/5/6 not accepted.')
p=WORK/'docs/HANDOFF.md'; old=p.read_text(encoding='utf-8'); lines=old.splitlines()
for prefix,text in [('- **P5 native channel scope companion CURRENT:','- **P5 native channel scope companion CURRENT:** '+status),('| P5 native channel scope companion |','| P5 native channel scope companion | Root01a187fc / win-naji | '+status+' |')]:
    ids=[i for i,l in enumerate(lines) if l.startswith(prefix)]; assert len(ids)==1
    lines[ids[0]]=text
i=lines.index('## ملخص للمستخدم (Arabic summary for the user)'); end=next((j for j in range(i+1,len(lines)) if lines[j].startswith('## ')),len(lines)); lines[i+1:end]=[l for l in lines[i+1:end] if not l.startswith('- ROOT ')]; lines.insert(i+2,'- ROOT أُضيف التصريح المحدد لاتصال الخزنة المحلي مع فحص يمنع توسيعه؛ الفحوص الساكنة نجحت، وفحص Linux والمراجعة المستقلة هما التاليان.')
assert p.read_text(encoding='utf-8')==old and git('rev-parse','HEAD')==claim['claim_head']
p.write_bytes(('\n'.join(lines)+'\n').encode('utf-8'))
assert set(git('diff','--name-only').splitlines())==set(paths+['docs/HANDOFF.md'])
subprocess.run(['git','diff','--check'],cwd=WORK,check=True)
subprocess.run(['git','add',*paths,'docs/HANDOFF.md'],cwd=WORK,check=True)
subprocess.run(['git','commit','-m','Qualify only the native safe-box read channel scope findings'],cwd=WORK,check=True)
branch=git('branch','--show-current'); subprocess.run(['git','push','origin',branch],cwd=WORK,check=True)
head=git('rev-parse','HEAD'); assert git('ls-remote','origin','refs/heads/'+branch).split()[0]==head
(Q/'SOURCE_COMMIT.json').write_text(json.dumps({'head':head,'branch':branch,'pins':pins},indent=2)+'\n',encoding='utf-8')
print(json.dumps({'source_head':head,'pins':pins,'status':'SOURCE_PUSH_VERIFIED_NATIVE_UNRUN'}),flush=True)
