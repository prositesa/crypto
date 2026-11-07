from pathlib import Path
import hashlib
import json
import subprocess

ROOT=Path('C:/Users/NSDAA/CRYPTO');Q=Path(__file__).resolve().parent
MEMORY=Path('C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory/project_pr-workflow.md')
def git(*args):return subprocess.check_output(['git',*args],cwd=ROOT,encoding='utf-8').strip()
assert not git('status','--porcelain');head=git('rev-parse','HEAD')
paths=[ROOT/'AGENTS.md',ROOT/'docs/spec/readme-answers.md',ROOT/'docs/HANDOFF.md',MEMORY]
originals={p:p.read_bytes() for p in paths}
text={p:data.decode('utf-8') for p,data in originals.items()}
heading='- Execution contract preflight (user 2026-11-07, «من الان وطالع ماعاد نبي اخطاء تسوون الشي صح من البدايه»):'
assert heading not in text[paths[0]]
rule=(heading+'\n'
 '  before changing a capability, trace its actual consumed path from construction and startup through\n'
 '  routing, original commit and retirement. Confirm the current concrete input/output types, model\n'
 '  constructors, table grammar, scope, identities and dependency contracts from the real source.\n'
 '  Qualify test fixtures against those same contracts before running them; a disconnected helper or\n'
 '  an always-refusing default factory is not an implemented path. Do this for the affected scope,\n'
 '  reuse the preflight while its inputs are unchanged, and keep all existing checks and acceptance\n'
 '  gates. This applies to Claude, Codex, Kimi and every helper.\n\n')
anchor='- Test authoring, three mistakes not to repeat (user 2026-11-06,'
assert text[paths[0]].count(anchor)==1
index=text[paths[0]].index(anchor)
text[paths[0]]=text[paths[0]][:index]+rule+text[paths[0]][index:]
decision='## 2026-11-07 — Prevent avoidable execution errors before implementation and tests'
assert decision not in text[paths[1]]
text[paths[1]]=text[paths[1]].rstrip()+'\n\n'+decision+'\n\n'+(
 'The user said: «من الان وطالع ماعاد نبي اخطاء تسوون الشي صح من البدايه», then «ثبتها» and «ثبت القرار ووين صرتو». '
 'Decision: this is a shared working rule for all assistants. Before changing the affected capability, inspect the actual consumed construction/startup, routing, original commit and retirement path, and verify its real types, native model inputs, table grammar, scopes, identities and dependency contracts. Test fixtures must match those actual contracts before execution. Disconnected classes and a default factory that always refuses do not count as implemented integration. Reuse valid preflight and passed evidence while inputs stay unchanged; required tests, strict failures, source identity, ownership and full phase acceptance remain in force. The permanent rule is in AGENTS.md under Execution contract preflight. Continue the existing Phase5/6 closure work with the current disjoint owners.\n')
lines=text[paths[2]].splitlines()
now=next(i for i,l in enumerate(lines) if l.startswith('## Now'))
current=('- **User execution rule CURRENT (2026-11-07):** The user requires the work to be correct from the start and explicitly asked to save this decision. AGENTS.md now requires checking the real consumed construction, startup, routing, original commit and retirement path, concrete types, model inputs, table grammar and scope before implementation and tests. All assistants follow it. Reuse valid evidence; no gate or acceptance condition is waived. Root is reviewing the complete default execution contract with UID and P6 before further aggregation changes. The decision is recorded in readme-answers.md; the existing shared memory points to the same rule.')
ids=[i for i,l in enumerate(lines) if l.startswith('- **User execution rule CURRENT')]
assert not ids
lines.insert(now+2,current)
board=next(i for i,l in enumerate(lines) if l.startswith('| ---') or l.startswith('|---'))
lines.insert(board+1,'| Execution contract preflight | All assistants; Root coordinates | Permanent user rule saved in AGENTS.md and readme-answers.md. Check the real consumed path and concrete input contracts before implementation/tests. Root, UID and P6 are reviewing actual default startup/routing/retirement; existing phase gates remain required. |')
i=lines.index('## ملخص للمستخدم (Arabic summary for the user)');end=next(j for j in range(i+1,len(lines)) if lines[j].startswith('## '))
lines[i+1:end]=[l for l in lines[i+1:end] if not l.startswith('- ROOT ')]
lines.insert(i+2,'- ROOT ثُبّت قرارك كقاعدة دائمة للجميع: مراجعة عقود المدخلات ومسار التشغيل الفعلي قبل التعديل والفحص. معطيات المراكز سُلّمت، وسجل الصلاحيات اجتاز فحوصه ومراجعته. فحص الدفعة الخامسة الكامل مستمر؛ ربط التشغيل وتهيئة الخزنة وقبولهما ما زالا مفتوحين.')
text[paths[2]]='\n'.join(lines)+'\n'
memory_anchor='- PR rules: AGENTS.md section 4'
assert text[MEMORY].count(memory_anchor)==1
memory_rule='- Actual contract preflight: AGENTS.md section 4, "Execution contract preflight" (user 2026-11-07). Before implementation and tests, inspect the real consumed path and concrete inputs; reuse valid preflight. This rule applies to every assistant and does not waive any gate.\n'
assert memory_rule not in text[MEMORY]
pos=text[MEMORY].index(memory_anchor)
text[MEMORY]=text[MEMORY][:pos]+memory_rule+text[MEMORY][pos:]
assert git('rev-parse','HEAD')==head
for p,prior in originals.items():assert p.read_bytes()==prior,'Shared file changed: '+str(p)
for p in paths:p.write_bytes(text[p].encode('utf-8'))
assert set(git('diff','--name-only').splitlines())=={'AGENTS.md','docs/HANDOFF.md','docs/spec/readme-answers.md'}
for args in [['git','diff','--check'],['git','add','AGENTS.md','docs/HANDOFF.md','docs/spec/readme-answers.md'],['git','commit','-m','docs: persist user rule to verify actual contracts before implementation'],['git','push','origin','main']]:subprocess.run(args,cwd=ROOT,check=True)
result=git('rev-parse','HEAD');assert git('ls-remote','origin','refs/heads/main').split()[0]==result
record={'status':'USER_DECISION_PERSISTED_AND_GITHUB_VERIFIED','main_commit':result,'files':{str(p):hashlib.sha256(p.read_bytes()).hexdigest() for p in paths},'shared_memory':'Existing Claude project_pr-workflow.md updated in place; no provider-specific memory.','cache_memory_mirror':'NOT_CLAIMED; original sync attempt pending after earlier lock-held result.','phase_accepted':False}
(Q/'USER_EXECUTION_RULE_PERSISTENCE.json').write_text(json.dumps(record,indent=2)+'\n',encoding='utf-8')
print(json.dumps({'head':result,'status':record['status'],'shared_memory_updated':True}),flush=True)
