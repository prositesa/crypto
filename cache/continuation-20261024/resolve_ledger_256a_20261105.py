from pathlib import Path
import hashlib
import json
import subprocess

ROOT=Path('C:/Users/NSDAA/CRYPTO');WORK=ROOT/'.claude/worktrees/existing-ledger-startup'
HERE=ROOT/'.cache/p6-full-closure/p6-safebox-vault-production-binding-20261105/existing-ledger-guard/current-main-integration-20261105/merge-main-256a'
def git(*args):return subprocess.check_output(['git',*args],cwd=WORK,encoding='utf-8').strip()
def sha(data):return hashlib.sha256(data).hexdigest()
before=json.loads((HERE/'before.json').read_text(encoding='utf-8'))
assert git('rev-parse','HEAD')==before['before']
assert git('rev-parse','MERGE_HEAD')==before['target']
assert git('diff','--name-only','--diff-filter=U')=='docs/HANDOFF.md'
for n,d in before['owned_pins'].items():assert sha((WORK/n).read_bytes())==d,n
base=(HERE/'stages/3/docs/HANDOFF.md').read_text(encoding='utf-8').splitlines()
ours=(HERE/'stages/2/docs/HANDOFF.md').read_text(encoding='utf-8').splitlines()
suffix=(' ACTUAL main256a ordinary integration: only HANDOFF coordination conflicted; all3 stages preserved in merge-main-256a. '
 'Current main owners retained plus this ledger current Now/row. Guard ledger/sbx/MANIFEST and whole single_writer097a remain exact original pins; '
 'new pyproject/obs/outage/wizard/architecture inputs now genuinely present and qualified against target main bytes. '
 'Affected native/x86 architecture+whole single_writer+only oldfailedCP3 are FIRST after dependency change, original ff7 wholeRED retained. '
 'A CP3 pass remains nonreproduction/no cause explanation; only fresh full current authoritative GREEN can qualify whole source. '
 'No source policy/grant/budget/classifier relaxation or automatic main merge.')
for prefix in ('- **P6 existing ledger startup precondition CURRENT','| P6 existing ledger startup precondition |'):
    a=[i for i,x in enumerate(base) if x.startswith(prefix)];b=[x for x in ours if x.startswith(prefix)];assert len(a)==len(b)==1
    base[a[0]]=b[0]+suffix if prefix.startswith('-') else b[0][:-2]+suffix+' |'
i=base.index('## ملخص للمستخدم (Arabic summary for the user)')
base[i+2:i+2]=['- ROOT دُمجت مدخلات main الحالية في نفس فرع الخزنة دون تغيير كود الحارس أو ضوابطه. حُفظ تعارض التسليم وحُلّ بجمع الحالة الحالية؛ فحوص الاعتمادات المتأثرة هي التالية، ولا ترقية للبوابة الحمراء.','']
path=WORK/'docs/HANDOFF.md';path.write_bytes(('\n'.join(base)+'\n').encode('utf-8'))
subprocess.run(['git','add','docs/HANDOFF.md'],cwd=WORK,check=True)
assert not git('diff','--name-only','--diff-filter=U')
subprocess.run(['git','diff','--cached','--check'],cwd=WORK,check=True)
new_inputs=['pyproject.toml','src/trader/obs/__init__.py','src/trader/obs/sink_scanner.py','src/trader_domain/outage_model.py','src/trader_domain/wizard_model.py','tests/architecture/rules/contracts.py','tests/architecture/test_import_contracts.py','tests/architecture/test_import_contracts_sb.py','tests/architecture/test_tripwires.py']
pins={}
for n in new_inputs:
    expected=subprocess.check_output(['git','show',before['target']+':'+n],cwd=WORK)
    actual=(WORK/n).read_bytes()
    # Git checkout CRLF is a display/worktree conversion, not different logical source.
    staged=subprocess.check_output(['git','show',':'+n],cwd=WORK)
    assert staged==expected,n
    pins[n]=sha(staged)
subprocess.run(['git','commit','-m','Merge current main inputs into ledger startup guard with preserved evidence'],cwd=WORK,check=True)
head=git('rev-parse','HEAD')
assert git('show','-s','--format=%P','HEAD').split()==[before['before'],before['target']]
for n,d in before['owned_pins'].items():assert sha((WORK/n).read_bytes())==d,n
proof={'head':head,'parents':[before['before'],before['target']],'owned_pins_exact':before['owned_pins'],'actual_new_inputs_match_main':pins,'coordination_conflict_only':True,'all3stages_preserved':True,'gates':'Current affected UNRUN, original fullREDff7 remainsRED; no source-effect attribution for old CP3'}
(HERE/'INTEGRATION_QUALIFICATION.json').write_text(json.dumps(proof,indent=2)+'\n',encoding='utf-8')
subprocess.run(['git','push','origin','codex/p6-existing-ledger-startup'],cwd=WORK,check=True)
assert git('ls-remote','origin','refs/heads/codex/p6-existing-ledger-startup').split()[0]==head
print(json.dumps(proof),flush=True)
