from pathlib import Path
import ast
import datetime
import hashlib
import json
import os
import subprocess

R=Path('C:/Users/NSDAA/CRYPTO');W=R/'.claude/worktrees/p6-private-vault-migration-source';Q=R/'.cache/integration/train7-root-shell-prefix-20261107'
BASE='cc4451e7e879900a71b7a8cefab1e1e35c1c1189';F='tests/unit/deploy/test_brain_image.py';ENTRY='deploy/router/entrypoint.sh'
claim=json.loads((Q/'CLAIM_BEFORE_SOURCE.json').read_text(encoding='utf-8'))
assert subprocess.check_output(['git','rev-parse','HEAD'],cwd=W,text=True).strip()==claim['claim_commit']
assert not subprocess.check_output(['git','status','--porcelain'],cwd=W).strip()
git_bytes=lambda ref,path:subprocess.check_output(['git','show',f'{ref}:{path}'],cwd=W)
sha=lambda data:hashlib.sha256(data).hexdigest()
old=git_bytes(BASE,F).decode('utf-8');entry=git_bytes(BASE,ENTRY).decode('utf-8')
assert git_bytes('HEAD',F)==old.encode('utf-8') and git_bytes('HEAD',ENTRY)==entry.encode('utf-8')
for source in ['60be41a2c52dd2f870e8d8156704864404a3acb3','b5d8ab1fa']:
    assert git_bytes(source,F)==old.encode('utf-8') and git_bytes(source,ENTRY)==entry.encode('utf-8')
receipt_path=R/'.cache/integration/receipts/train7-arm.json';receipt=json.loads(receipt_path.read_text(encoding='utf-8'))
assert receipt['identity']=='PROVEN_CLEAN_AND_UNCHANGED' and receipt['before']['head'].startswith('b5d8ab1fa') and receipt['after']['head']==receipt['before']['head']
failures=json.loads((R/'.cache/claude-85437152/train7-20261107/train7-arm-failures.json').read_text(encoding='utf-8'))['failures']
failed=[f for f in failures if 'test_pid1_builtin_gate_refuses_before_copy_or_external_command[' in f['id']]
assert len(failed)==28
needle='unset _trader_current _trader_next'
rejected='\nunset _trader_current _trader_next\n'
(Q/'PREPARATION_BOUNDARY_REFUSAL.json').write_text(json.dumps({'status':'STOPPED_BEFORE_ANY_PROJECT_EDIT_OR_RUNTIME','candidate':'unique top-level unset line','actual_count':entry.count(rejected),'actual_lines':[i for i,line in enumerate(entry.splitlines(),1) if line=='unset _trader_current _trader_next'],'cause':'Two top-level unsets at73/723; candidate uniqueness precondition refused. Original uncommitted source unchanged. Use exact brain guard terminator+closingfi instead.'},indent=2)+'\n',encoding='utf-8')
marker='\n    unset brain_export brain_name brain_old_ifs\nfi\n'
assert entry.count(marker)==1
old_prefix=entry[:entry.index(needle)];new_prefix=entry[:entry.index(marker)+len(marker)]
assert old_prefix.count('if [ "$ROLE" = sbox ]; then')==1 and 'if [ "$ROLE" = brain ]; then' not in old_prefix
assert new_prefix.endswith('\nfi\n') and 'if [ "$ROLE" = brain ]; then' in new_prefix
(Q/'ORIGINAL_TRUNCATED_PREFIX.sh').write_text(old_prefix+'\nexit 0\n',encoding='utf-8',newline='\n')
(Q/'CORRECTED_COMPLETE_PREFIX.sh').write_text(new_prefix+'\nexit 0\n',encoding='utf-8',newline='\n')
cause={'grade':'ACTUAL_NATIVE_FAILURE_PLUS_EXACT_FROZEN_GIT_SOURCE_TRACE; NO_NEW_RUNTIME_RUN',
'utc':datetime.datetime.now(datetime.UTC).isoformat(),'original_pr142':BASE,'test_sha256':sha(old.encode()),'entrypoint_sha256':sha(entry.encode()),
'same_input_sources':['PR142cc445','PR13660be','TRAIN7b5d8'],
'actual_native_receipt_sha256':sha(receipt_path.read_bytes()),'actual_native_ids':[f['id'] for f in failed],
'original_failure':'Actual dash exit2 unexpected end-of-file expectingfi, expected78. First substring unset is indented inside sbox if atline16; truncated prefix never contains original brain guard.',
'corrected_selector':'Unique exact brain guard final variable cleanup AND closingfi boundary, included in prefix; repeated indented sbox and later top-level unsets excluded. Initial duplicate top-level unset candidate refused before any project edit and preserved separately.',
'native_after':'UNRUN; static complete-boundary source proof is not dash/runtime acceptance','all_original_failure_evidence_preserved':True}
(Q/'MEASURED_ORIGINAL_CAUSE.json').write_text(json.dumps(cause,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')

before='    prefix = text[: text.index("unset _trader_current _trader_next")]\n'
after='    boundary = "\\n    unset brain_export brain_name brain_old_ifs\\nfi\\n"\n    assert text.count(boundary) == 1\n    prefix = text[: text.index(boundary) + len(boundary)]\n'
assert old.count(before)==1
new=old.replace(before,after,1)
assert ast.dump(ast.parse(new.replace(after,before,1)),include_attributes=False)==ast.dump(ast.parse(old),include_attributes=False)
(W/F).write_text(new,encoding='utf-8',newline='\n')
lesson='  (44) Shell fixture slices end at a unique complete top-level command boundary, not the first repeated\n  substring inside a new branch or heredoc. Preserve the original full guard and validate syntax separately\n  before interpreting its refusal exit code; changing a prefix selector never changes product or refusal oracles.\n'
ap=W/'AGENTS.md';original=ap.read_bytes();agents=original.decode('utf-8');assert '(44)' not in agents
pos=agents.index('- Live coordination between assistants',agents.index('- Lessons of 2026-11-07'))
agents=agents[:pos]+lesson+agents[pos:];assert ap.read_bytes()==original;ap.write_text(agents,encoding='utf-8',newline='\n')
statics=[]
env=dict(os.environ);env['MYPYPATH']=str(W/'src')
for label,args in [('ruff',['C:/Users/NSDAA/CRYPTO/.venv/Scripts/ruff.exe','check',F]),('format',['C:/Users/NSDAA/CRYPTO/.venv/Scripts/ruff.exe','format','--check',F]),('mypy',['C:/Users/NSDAA/CRYPTO/.venv/Scripts/mypy.exe','--strict',F])]:
    run=subprocess.run(args,cwd=W,env=env,capture_output=True,encoding='utf-8')
    (Q/f'{label.upper()}_SOURCE.log').write_text(run.stdout+run.stderr,encoding='utf-8')
    statics.append({'tool':label,'exit':run.returncode,'log_sha256':sha((Q/f'{label.upper()}_SOURCE.log').read_bytes())})
    if run.returncode:
        (Q/'STATIC_PREPARATION_FAILURE.json').write_text(json.dumps({'statics':statics,'source':'WIP uncommitted, no gate/native/acceptance','measured_cause':cause},ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
        raise SystemExit(f'{label} failed; stop dependent sequence, preserve WIP')
assert git_bytes('HEAD',ENTRY)==entry.encode('utf-8')
proof={'utc':datetime.datetime.now(datetime.UTC).isoformat(),'claim':claim,'original_cause_sha256':sha((Q/'MEASURED_ORIGINAL_CAUSE.json').read_bytes()),'test_sha256':sha((W/F).read_bytes()),'entrypoint_git_sha256':sha(entry.encode()),'only_delta':'Three test selector lines replace one old substring selector; unique top-level boundary. Original whole module AST exact after selector inverse; all28 parameter names, /bin/dash argv/env/synthetic value and expected78/empty stdout+stderr unchanged. Product entrypoint and every other source unchanged.','statics':statics,'native_after':'UNRUN, no Docker/native started while TRAIN7/attribution active','default_pregate':'PENDING after clean fix checkpoint; original Source142 inherited stale input pins may still need independently measured cleanup','phase5_6':'OPEN','lesson44':lesson}
(Q/'SOURCE_REMEDY_PROOF.json').write_text(json.dumps(proof,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
p=W/'docs/HANDOFF.md';oldhf=p.read_bytes();text=oldhf.decode('utf-8');stamp=datetime.datetime.now(datetime.UTC).strftime('%Y-%m-%d %H:%M UTC')
marker_hf='## Now (current entries only)\n\n';assert text.count(marker_hf)==1
text=text.replace(marker_hf,marker_hf+f'ANSWER {stamp} TO CLAUDE/ROOT: PR142 Root-owned measured shell-prefix fixture repair SOURCE_DONE/staticsRuff+format+mypy1GREEN. Original actual ARM28 syntax2 preserved; unique complete top-level unset selector now includes whole sbox and brain role blocks. ALL28original params/dash/env/refusal78/emptyoutput assertions exact viawholemodule selectorinverse; entrypoint/product unchanged. Rule44 samefix; evidence .cache/integration/train7-root-shell-prefix-20261107/SOURCE_REMEDY_PROOF.json. Native afterUNRUN, default cleanpregate/allaffected/currenttrain acceptancepending, no freshGREEN/mergeclaim. KeepRootslots0 untilreleased.\n',1)
lines=text.splitlines()
for i,line in enumerate(lines):
    if line.startswith('| TRAIN7 original PR142 shell-prefix fixture remedy |'):
        lines[i]='| TRAIN7 original PR142 shell-prefix fixture remedy | Root01a187fc / win-naji / SAME142 | Measured ARM28syntax2 source cause retained; original top-level complete boundary selector fixed ONLY3lines/old1, wholemodule inverseAST exact/all28params+argv/env+asserts held, entrypoint/product unchanged. Current Ruff/format/mypy1GREEN, Rule44samefix. Native afterUNRUN/defaultpregate+allaffected/currenttrainreview/gates pending; source proof canonical train7-root-shell-prefix-20261107. Root0Docker/native, no extraClaude task. |'
text='\n'.join(lines)+'\n'
start=text.index('## ملخص للمستخدم (Arabic summary for the user)\n\n')+len('## ملخص للمستخدم (Arabic summary for the user)\n\n')
text=text[:start]+'- Root صحّح موضع قص اختبار بدء التشغيل بعد فشل٢٨ حالة على المصدر الأصلي؛ ملف المنتج وكل شروط الرفض بقيت كما هي، والفحوص الساكنة ناجحة. الفحص التنفيذي بعد التصحيح وبقية قبول الدفعة باقيان.\n\n'+text[start:]
assert p.read_bytes()==oldhf;p.write_text(text,encoding='utf-8',newline='\n')
changed=set(subprocess.check_output(['git','diff','--name-only'],cwd=W,text=True).splitlines());assert changed=={F,'AGENTS.md','docs/HANDOFF.md'},changed
for args in [['git','diff','--check'],['git','add','--',F,'AGENTS.md','docs/HANDOFF.md'],['git','commit','-m','test: select the complete top-level PID1 refusal prefix'],['git','push','origin','codex/p6-private-vault-migration-source']]:subprocess.run(args,cwd=W,check=True)
print(json.dumps({'source_commit':subprocess.check_output(['git','rev-parse','HEAD'],cwd=W,text=True).strip(),'proof_sha256':sha((Q/'SOURCE_REMEDY_PROOF.json').read_bytes()),'native_after':'UNRUN','statics':statics}))
