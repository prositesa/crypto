from pathlib import Path
import ast
import hashlib
import json
import subprocess

ROOT=Path('C:/Users/NSDAA/CRYPTO');WORK=ROOT/'.claude/worktrees/project-status-remaining-dd262f';HERE=Path(__file__).resolve().parent/'e17-read-service-composition-20261031/native-boundary-repair-v1'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
claim=json.loads((HERE/'CLAIM.json').read_text(encoding='utf-8'));names=claim['existing_only']
for name,pin in claim['before_CAS'].items():assert sha(HERE/'before'/name)==pin
def functions(tree):
    output={}
    def visit(nodes,parent=''):
        for n in nodes:
            if isinstance(n,(ast.ClassDef,ast.FunctionDef,ast.AsyncFunctionDef)):
                path=parent+n.name;output[path]=ast.dump(n);visit(n.body,path+'.')
    visit(tree.body);return output
changed={}
for name in names:
    before=ast.parse((HERE/'before'/name).read_text(encoding='utf-8'));after=ast.parse((WORK/name).read_text(encoding='utf-8'))
    old=functions(before);new=functions(after);changed[name]=[n for n,v in old.items() if new.get(n)!=v]
    for node in ast.walk(after):
        if isinstance(node,ast.Call) and isinstance(node.func,ast.Attribute) and node.func.attr=='parametrize':
            arg=node.args[0]
            if isinstance(arg,ast.Constant):assert 'request' not in [x.strip() for x in arg.value.split(',')]
            elif isinstance(arg,(ast.List,ast.Tuple)):assert 'request' not in [x.value for x in arg.elts if isinstance(x,ast.Constant)]
assert changed[names[0]]==['AdminReadRepository','AdminReadRepository.orders','AdminReadRepository.fills','AdminReadRepository.journal']
assert changed[names[1]]==['_risk','StoreAdminReads','StoreAdminReads.read']
assert changed[names[2]]==['test_peer_refusal_and_human_page_redirect_precede_missing_producers']
assert changed[names[3]]==[]
old=(HERE/'before'/names[2]).read_text(encoding='utf-8');new=(WORK/names[2]).read_text(encoding='utf-8');assert ast.dump(ast.parse(old))==ast.dump(ast.parse(new.replace('trip=TripKind.USER_STOP,','trip=TripKind.DRAWDOWN,')))
for index in range(3):
    log=(HERE/f'static-final5-{index}.log').read_text(encoding='utf-8');assert ('All checks passed!' in log if index==0 else '4 files already formatted' in log if index==1 else 'Success: no issues found in 4 source files' in log)
receipt=dict(format='p5.e17-read-boundary-source-ready.v1',claim_sha256=sha(HERE/'CLAIM.json'),source_pins={n:sha(WORK/n) for n in names},old_functions_changed=changed,all_other_old_function_AST_exact=True,HUMAN_only_literal_correction=True,new_controls='3 actual missing-SELECT cases +9 unsafe selected-native-field cases +7 missing-native-field cases',statics='Ruff4/format4/strictmypy4 GREEN; initial lint2/mypy3/format/shell-quoting stops preserved. Last one-line shell parse failed before writes; subsequent old-source statics were not accepted as missing-field proof; final5 follows actual patch.',native='UNRUN. Retry failed12 +new19 +old affected risk1 and actual read success3/cancellation2; original unrelated1422 not broadly replayed.',phase_closed=False)
(HERE/'READY.json').write_text(json.dumps(receipt,indent=2)+'\n',encoding='utf-8')
p=WORK/'docs/HANDOFF.md';before=p.read_bytes();lines=before.decode('utf-8').splitlines()
for i,l in enumerate(lines):
    if l.startswith('- **Phase5 CURRENT FULL CLOSURE'):
        lines[i]='- **Phase5 CURRENT FULL CLOSURE (ROOT Codex01a187fc / win-naji; latest user takeover/parallel5+6):** ACTIVE. PR76 audit dependency00e458/source445d actual1502x86+116router PASS; whole x86 gate still RUNNING. Independent codex/p5-e17-admin-reads has real Store reads and deferred same-writer AdminServerFactory/AdminApi composition. Original Reads dac0/2027=37PASS1FAIL preserved, only order fixture revision+1 repair d114/ZIPe200 nowPASS1/raw ead6d2c3; no fresh38 claim. FIRST composition+affected 4188/2029/ZIP683f=1422PASS12FAIL/raw1a3964f7: sqlite3 import outside Store and RiskState reconstruction outside R8 plus one false HUMAN fixture. Same reviewer reopened earlier CLOSED0; failures retained. Source4 now repaired without grants/guard waivers: SQL errors translated only in Store, native selected risk facts validated/read directly without reconstructing any RiskState/working limits, USER_STOP fixture; all other old function AST/assertions exact. Ruff4/format4/strictmypy4 GREEN; new SQLite3/unsafe9/missing7 controls and failed/affected native NEXT. Actual1001↔1002/ARM/SIZE/integrated review/full gates/verified merge remain OPEN, followed by actual controls/engine/risk/recon/account/subscription/portal, SI9/E18/MV/SI8/E19/H1-H5/V/release/deploy/user acceptance. Existing SI5 auth echo finding parent cache remedy claimed separately on canonicalmainc2c780. P6 Root causal witness and isolated P0 kit source READY/native UNRUN; user RouterOS act not performed. Full5/6 OPEN; sync mirror completion INCOMPLETE/no LIVE/paid/secrets.'
    if l.startswith('| P5 E17 Store-backed admin reads |'):lines[i]='| P5 E17 Store-backed admin reads | ROOT01a187fc / win-naji; codex/p5-e17-admin-reads | Original37PASS1FAIL +failed-order-only1PASS separately retained. Actual combined source4188 exposed Store import/R8 reconstruction boundary failures. Repaired4 source/test files: actual Store SQLite error translation, direct native-risk fact projection/no reconstruction, true USER_STOP fixture; statics4 GREEN/old other AST exact. New19+failed12+affected6 native NEXT, same independent review reopened. No E17/phase acceptance. |'
    if l.startswith('| P5 E17 actual read-service composition |'):lines[i]='| P5 E17 actual read-service composition | ROOT01a187fc / win-naji; codeauthor completed; SAME integrated reviewer | Actual first22+affected/architecture on4188/2029/ZIP683f=1422PASS12FAIL(raw1a3964f7), exact source/ZIP/image held. Two actual source boundary failures now repaired without rule exceptions; one wrong HUMAN fixture corrected only its TripKind. Source4 statics GREEN, failed/new/affected native NEXT; independent review OPEN. Same writer/deferred real CoreServer/absent producers UNAVAILABLE held. Actual authenticated peers/controls/engine/account/portal/full E17 OPEN. |'
    if l.startswith('- 2026-10-30 (ROOT '):lines[i]='- 2026-10-30 (ROOT current2026-10-31): P5+P6 active parallel. Audit1502x86/116router PASS, whole gate running. Reads37+failed-order1 qualified on separate sources. First real read-service composition/architecture1422PASS12FAIL preserved; actual Store/R8 boundary repairs source4 statics GREEN, failed/new/affected native and same review NEXT. P6 cancellation24PASS/source Runtime02cd held; Root witness/P0 kit source READY but native/hardware UNRUN. Full5/6 OPEN; complete gates/review/mutations/merges/release/deploy required; saved7/8 wait.'
assert p.read_bytes()==before;p.write_text('\n'.join(lines)+'\n',encoding='utf-8',newline='\n')
for args in [['git','add',*names,'docs/HANDOFF.md'],['git','commit','-m','fix(p5): keep admin projections inside Store and R8 ownership boundaries'],['git','push','origin','codex/p5-e17-admin-reads']]:subprocess.run(args,cwd=WORK,check=True)
print(json.dumps(dict(head=subprocess.check_output(['git','rev-parse','HEAD'],cwd=WORK,encoding='utf-8').strip(),ready_sha256=sha(HERE/'READY.json'))),flush=True)
