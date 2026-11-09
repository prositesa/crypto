import ast
import hashlib
import json
import os
import subprocess
from pathlib import Path

R=Path('C:/Users/NSDAA/CRYPTO')
W=R/'.claude/worktrees/p5-native-paper-system-settings'
Q=Path(__file__).parent
BASE='903da964868a4babafedd6a433be1aca10e414d8'
FILES=['src/trader/risk/native_paper.py','src/trader/sys/service/paper_runtime.py','src/trader/sys/service/paper_order_records.py']
def run(*args,env=None):
    r=subprocess.run(args,cwd=W,env=env,capture_output=True)
    if r.returncode: raise RuntimeError(r.stdout.decode('utf-8','replace')+r.stderr.decode('utf-8','replace'))
    return r.stdout
def nodes(raw):
    source=raw.decode('utf-8'); lines=source.splitlines(keepends=True); values={}
    def walk(body,prefix=''):
        for node in body:
            if isinstance(node,(ast.ClassDef,ast.FunctionDef,ast.AsyncFunctionDef)):
                name=prefix+node.name
                if not isinstance(node,ast.ClassDef):
                    values[name]=(ast.dump(node,include_attributes=False),''.join(lines[node.lineno-1:node.end_lineno]))
                walk(node.body,name+'.')
    walk(ast.parse(source).body)
    return values
assert run('git','rev-parse','HEAD').decode().strip()==BASE
proof={'grade':'ACTUAL_ACTOR_RETAINED_SYSTEM_SOURCE_WIP_NOT_READY','base':BASE,'native':0,
       'open':['Source setting READ/economic issuance/physical outcome','coordinator.prepare with original SettingsWriter',
               'actual genuine approved P4/SYSTEM/setting FULL/outcome positive','new port lifetime/hostile controls',
               'currentpregate/integratedreview/focusednative/finaltrain'],'modules':[],'statics':[]}
allowed={'_complete_native_paper_journal_issuer','_finish_native_paper_system','NativePaperRuntime._observe',
         'NativePaperRuntime._publish','NativePaperOrderRecords.enter_system','NativePaperOrderRecords.claim_sent_async'}
for rel in FILES:
    before=run('git','show',f'{BASE}:{rel}'); current=(W/rel).read_bytes()
    old,new=nodes(before),nodes(current)
    changed=[name for name in old if old[name]!=new.get(name)]
    assert set(changed)<=allowed,(rel,changed)
    proof['modules'].append({'path':rel,'sha256':hashlib.sha256(current).hexdigest(),'changed_old_nodes':changed,
                             'old_function_byte_ast_exact':len(old)-len(changed),'new_functions':sorted(set(new)-set(old))})
env=dict(os.environ,MYPYPATH=str(W/'src'))
for label,args in [('ruff',[str(R/'.venv/Scripts/ruff.exe'),'check',*FILES]),
                    ('format',[str(R/'.venv/Scripts/ruff.exe'),'format','--check',*FILES]),
                    ('mypy',[str(R/'.venv/Scripts/mypy.exe'),*FILES,'--follow-imports=silent'])]:
    out=run(*args,env=env); path=Q/f'ACTOR_RETAINED_{label}.log'; path.write_bytes(out)
    proof['statics'].append({'argv':args,'exit':0,'path':str(path),'sha256':hashlib.sha256(out).hexdigest()})
hf=W/'docs/HANDOFF.md'; text=hf.read_text(encoding='utf-8')
line=next(x for x in text.splitlines() if x.startswith('E11 NATIVE PAPER SYSTEM SOURCE WIP:'))
text=text.replace(line,'E11 NATIVE PAPER SYSTEM SOURCE WIP: /root/e11_takeover / Root01a187fc / win-naji; ordinary UIDde8 union903 exact, H5 issuedcompletion9828 retained (new22nativeUNRUN). Actual new actor begin_settings now reads original Plans P4/H5 on genuineTask before Engine admission; distinct noOrder TX1/TX2/O2 capture+original Store4phase/reducer path, closed genuine actor-owned SystemLedger port solves syncSystem.never_sent vs asyncsettlement conflict without PRIMARYalias or Engine change. Actual commit_system_async/Runtime SYSTEM deadline/result now uses SAME retained publisher/job/physical receipt+reaper, no newpool/loop/reducer/math. All undeclared old functions byte/AST exact, focused Ruff/format/mypy3GREEN, no native/currentPG/operational/ready claim. Normal sync16135 terminalLOCK_HELD/no override/mirrorsUNCONFIRMED. NEXT actual Source SETTINGS_PREP_READ/setting economic issuer+real outcome/result/readback/audit, original coordinator.prepare/positive/port hostile controls; add actual policy.fast/hash to owned detached read DATA to avoid invented financial facts. UID stillowns2Store+wholeledger test; no edits there. ONE-FINAL-TRAIN remains, no READY FOR FINAL TRAIN. Q ACTOR_RETAINED_SOURCE_WIP.json.',1)
row=next(x for x in text.splitlines() if x.startswith('| P5 native PAPER SYSTEM setting producer |'))
text=text.replace(row,'| P5 native PAPER SYSTEM setting producer | E11 actor/Runtime/coordinator/Source/Risk; UID2Store+ledger test; Rootreview/native | Actual actor native noOrder TX1/TX2/O2 +closed SystemLedger port +same retained physical queue authored, focusedstatic3GREEN; UIDde8 Store4phases integrated903. Defining completion9828/source-only retained. Source setting READ/effect/outcome/coordinator/genuinepositive/default/PG/native remainOPEN, no ready/finaltrain claim. |',1)
line=next(x for x in text.splitlines() if x.startswith('- E11:'))
text=text.replace(line,'- E11: أوامر SYSTEM وصلت لمسار الحفظ الحقيقي غير المتزامن، بمنفذ أصلي مستقل عن تسوية الأوامر؛ فحوص الملفات الثلاثة ناجحة. بقي توصيل القراءة والإعداد ونتيجة الرافعة وتدقيق المسار الحقيقي على الراوتر؛ لا قبول تشغيلي أو جاهزية نهائية بعد.',1)
hf.write_text(text,encoding='utf-8',newline='\n')
agents=W/'AGENTS.md'; agents.write_text(agents.read_text(encoding='utf-8')+'\nWhen original settlement and SYSTEM protocols use incompatible same-name\nmethods, keep their original contracts and use one genuinely issued actor-owned\nSYSTEM port. Authenticate completed issuance before slots/delegation; synchronous\nlegacy methods refuse. Never disguise PRIMARY custody as a SYSTEM actor.\n',encoding='utf-8',newline='\n')
run('git','add',*FILES,'AGENTS.md','docs/HANDOFF.md')
run('git','diff','--cached','--check')
run('git','commit','-m','WIP connect genuine SYSTEM actor to retained native publication')
proof['head']=run('git','rev-parse','HEAD').decode().strip()
run('git','push','origin','codex/p5-native-paper-system-settings')
raw=(json.dumps(proof,indent=2)+'\n').encode('utf-8'); (Q/'ACTOR_RETAINED_SOURCE_WIP.json').write_bytes(raw)
assert not run('git','status','--porcelain')
print(json.dumps({'head':proof['head'],'proof_sha256':hashlib.sha256(raw).hexdigest(),
                  'old_exact':sum(x['old_function_byte_ast_exact'] for x in proof['modules'])}))
