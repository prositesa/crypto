from pathlib import Path
import ast
import hashlib
import json
import subprocess

ROOT=Path('C:/Users/NSDAA/CRYPTO')
WORK=ROOT/'.claude/worktrees/existing-ledger-startup'
CACHE=ROOT/'.cache/p6-full-closure/p6-safebox-vault-production-binding-20261105/existing-ledger-guard/current-main-integration-20261105/opener-contract-remedy'
NAME='tests/unit/store/test_single_writer.py'
def sha(data):return hashlib.sha256(data).hexdigest()
def git(*args):return subprocess.check_output(['git',*args],cwd=WORK,encoding='utf-8').strip()
assert git('rev-parse','HEAD')=='a3220bb575147d92744ad769f69fa7dddd8ca43b'
assert not git('status','--porcelain')
for n,digest in json.loads((CACHE/'FREEZE.json').read_text(encoding='utf-8')).items():
    assert sha((CACHE/n).read_bytes())==digest,n
assert sha((CACHE/'INDEPENDENT_FIXTURE_REVIEW_E11.json').read_bytes())=='9b5c6768f22840bbee1e14514b7996f164faf90ea484e5afc706998e67c419ee'
old=(WORK/NAME).read_bytes();new=(CACHE/'files'/NAME).read_bytes()
assert sha(old)=='faff7d51661d8dd2577636df24418a54ba8b3135f31528e275da2bd25c44d5bb'
assert sha(new)=='097a4a0d5eb96cc290e2f318890c0b390c5b2615fc9c7bbd1f4b50ae3eea51bb'
old_ast=ast.parse(old.decode('utf-8'));new_ast=ast.parse(new.decode('utf-8'))
functions=lambda tree:{n.name:ast.dump(n,include_attributes=False) for n in tree.body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef))}
before,after=functions(old_ast),functions(new_ast)
assert [n for n in before if before[n]!=after[n]]==['test_the_safe_box_opens_exactly_its_pinned_own_databases']
for node in ast.walk(new_ast):
    if isinstance(node,ast.Call) and isinstance(node.func,ast.Attribute) and node.func.attr=='parametrize':
        names=node.args[0]
        if isinstance(names,ast.Constant) and isinstance(names.value,str):assert 'request' not in names.value.split(',')
doc=WORK/'docs/HANDOFF.md'
lines=doc.read_text(encoding='utf-8').splitlines()
suffix=(' AFTER exact actual full-gate failures and independent review9b5c6768 CLOSED bounded0, adopt ONLY whole test_single_writer097a4a0d / READYf7c8186a. '
    'Exact legitimate ledger opener count2; explicit closing/read-only observer AST and seven planted mutants, wrong1/third-extra/market/core/Store/package refusals retained; '
    '20 other original function/class ASTs exact, all original runtime cases preserved. Production ledger/entrypoint/TW1/scanner unchanged. '
    'FIRST affected WHOLE single_writer native ARM+x86 next on committed frozen source. CP3 unknown and original full REDff7 remain unresolved; '
    'no new whole gate or whole acceptance claimed. Evidence .cache/p6-full-closure/p6-safebox-vault-production-binding-20261105/existing-ledger-guard/current-main-integration-20261105/opener-contract-remedy.')
for prefix in ('- **P6 existing ledger startup precondition CURRENT','| P6 existing ledger startup precondition |'):
    ids=[i for i,x in enumerate(lines) if x.startswith(prefix)];assert len(ids)==1
    i=ids[0]
    lines[i]=lines[i]+suffix if prefix.startswith('-') else lines[i][:-2]+suffix+' |'
i=lines.index('## ملخص للمستخدم (Arabic summary for the user)')
lines[i+2:i+2]=['- ROOT إصلاح فحص ledger: اعتُمد ملف الاختبار الكامل وحده بعد مراجعة مستقلة، مع تثبيت اتصالين مشروعين ورفض المخالفات. فحصه المتأثر على الراوتر واللابتوب هو التالي؛ إخفاق إعادة التشغيل والبوابة الأصلية ما زالا مفتوحين.','']
# Refresh shared file before applying the exact bounded source adoption.
assert (WORK/NAME).read_bytes()==old
(WORK/NAME).write_bytes(new)
doc.write_bytes(('\n'.join(lines)+'\n').encode('utf-8'))
assert set(git('diff','--name-only').splitlines())=={NAME,'docs/HANDOFF.md'}
subprocess.run(['git','diff','--check'],cwd=WORK,check=True)
subprocess.run(['git','add',NAME,'docs/HANDOFF.md'],cwd=WORK,check=True)
subprocess.run(['git','commit','-m','test: qualify the ledger read-only observer without widening database ownership'],cwd=WORK,check=True)
subprocess.run(['git','push','origin','codex/p6-existing-ledger-startup'],cwd=WORK,check=True)
head=git('rev-parse','HEAD')
assert git('ls-remote','origin','refs/heads/codex/p6-existing-ledger-startup').split()[0]==head
(CACHE/'ROOT_ADOPTION.json').write_text(json.dumps({'head':head,'scope':NAME,'source_sha256':sha(new),'review_sha256':'9b5c6768f22840bbee1e14514b7996f164faf90ea484e5afc706998e67c419ee','native':'UNRUN','original_whole_gate':'RED unchanged; CP3 unknown'},indent=2)+'\n',encoding='utf-8')
print(json.dumps({'head':head,'push':'VERIFIED','native':'UNRUN'}),flush=True)
