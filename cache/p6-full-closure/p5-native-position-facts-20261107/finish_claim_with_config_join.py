from pathlib import Path
import hashlib
import json
import subprocess

ROOT=Path('C:/Users/NSDAA/CRYPTO'); Q=Path(__file__).resolve().parent; WORK=ROOT/'.claude/worktrees/p5-native-position-facts'
claim=json.loads((Q/'CLAIM.json').read_text(encoding='utf-8'))
assert subprocess.check_output(['git','rev-parse','HEAD'],cwd=WORK,text=True).strip()==claim['base']
assert not subprocess.check_output(['git','status','--porcelain'],cwd=WORK)
for p,pin in claim['pins'].items(): assert hashlib.sha256((WORK/p).read_bytes()).hexdigest()==pin
extra=['src/trader_domain/recon_model.py','tests/unit/recon/test_account_reader.py']; assert all((WORK/p).is_file() for p in extra)
record={'status':'SUPPLEMENTAL_CLAIM_BEFORE_ANY_SOURCE_EDIT','initial_main_claim':'be2520b0a','initial_branch_claim_failure':'Summary heading differs on older dependency branch. Original branch source stayed untouched; fixed by explicit known English heading, not an invented missing section.','owner':'Root01a187fc / P6 independent review / win-naji','files':claim['files']+extra,'additional_pins':{p:hashlib.sha256((WORK/p).read_bytes()).hexdigest() for p in extra},'concrete_additional_frontier':'Original USD-M V3 positions omit margin_type/leverage. Preserve VenuePosition.UNKNOWN; pure build_account_state currently compares known HeldPosition to UNKNOWN unconditionally. Native same-pass accepted SYMBOL_CONFIG already exists in ReadSet.configs and may qualify this input, not a default/template.','bounded_domain_rule':'Only proven Binance USD_M UNKNOWN margin joins exactly one accepted complete same-ReadSet SYMBOL_CONFIG with exact scope/key and known native margin/leverage. Absent/foreign/duplicate/incomplete/conflicting input refuses. Known position mismatches and all other venues remain strict. Original models/wire/fields/Store/financial/adoption/Guard authority unchanged.','method':'No old function move/rename/split; minimal original condition-input qualification plus new helper. Preserve all old test ASTs and rejection controls; new native/delta evidence and integrated review required.','coordination':'UID confirmed exact model/test path and no edits; P6 retains Recon actual capture/readset/source ownership. Root supplement alone is NOT a complete projection. Same existing PR134 continuation, no extra PR/memory.','phase_accepted':False}
(Q/'SUPPLEMENTAL_CONFIG_JOIN_CLAIM.json').write_text(json.dumps(record,indent=2)+'\n',encoding='utf-8')
(Q/'CLAIM_HEADER_FAILURE.json').write_text(json.dumps({'status':'HOST_CLAIM_FAILED_BEFORE_SOURCE','initial_main_pushed':'be2520b0a','branch_source_untouched':True,'cause':'Expected Arabic summary heading absent; actual branch heading is Summary for the user.','correction':'Explicitly recognize actual heading and preserve every other owner entry.'},indent=2)+'\n',encoding='utf-8')
status=('CLAIM BEFORE SOURCE: Root01a187fc / win-naji owns four exact paths on codex/p5-native-position-facts: Binance recon_reads.py, whole adapters/binance/test_recon_reads.py, Domain recon_model.py and whole recon/test_account_reader.py. '
 'Base'+claim['base'][:9]+' preserves UID source; P6/UID confirmed no concurrent edits in these paths. P5 E8/E13/AM5 and MV21 own actual same-read account inputs. '
 'Retain original parsed isolated-wallet/unknown-PnL facts in consume-once position_facts(exact own positions VenueResult) only through its original caller read deadline, no new TTL or account cache. '
 'P6 synchronously captures via actual projection-owned opaque per-pass receipt before result clones and binds native ReadSet/task/Store/Clock. '
 'Additional proven V3 frontier: USD_M margin/leverage are absent, not a default. Preserve public VenuePosition UNKNOWN; pure projection may join only exact accepted complete same-ReadSet SYMBOL_CONFIG, exact scope/key, known native margin/leverage. Missing/foreign/duplicate/incomplete/conflicting data remains refused; known mismatches/other venues remain strict. '
 'Original model/wire fields, one signed read per positions call, classification and financial/Guard/source authority stay unchanged; no old method moves/splits. '
 'Evidence: .cache/p6-full-closure/p5-native-position-facts-20261107/CLAIM.json and SUPPLEMENTAL_CONFIG_JOIN_CLAIM.json. Next: actual adapter+pure-input source/causal controls, meaningful native scope and P6 independent integrated review, ordinary same PR134 handback. Not complete projection/runtime/phase acceptance.')
for work in (WORK,ROOT):
    def git(*a): return subprocess.check_output(['git',*a],cwd=work,text=True).strip()
    assert not git('status','--porcelain'); head=git('rev-parse','HEAD'); p=work/'docs/HANDOFF.md'; old=p.read_text(encoding='utf-8'); lines=old.splitlines()
    for prefix,text in [('- **P5 native Binance position facts CURRENT:','- **P5 native Binance position facts CURRENT:** '+status),('| P5 native Binance position facts |','| P5 native Binance position facts | Root01a187fc author / P6 reviewer / win-naji | '+status+' |')]:
        ids=[i for i,l in enumerate(lines) if l.startswith(prefix)]; assert len(ids)<=1
        if ids: lines[ids[0]]=text
        else:
            pos=next(i for i,l in enumerate(lines) if l.startswith('## Now'))+2 if prefix.startswith('-') else next(i for i,l in enumerate(lines) if l.startswith('| ---') or l.startswith('|---'))+1
            lines.insert(pos,text)
    marks=[i for i,l in enumerate(lines) if l in {'## ملخص للمستخدم (Arabic summary for the user)','## Summary for the user'}]; assert len(marks)==1
    i=marks[0]; end=next(j for j in range(i+1,len(lines)) if lines[j].startswith('## ')); lines[i+1:end]=[l for l in lines[i+1:end] if not l.startswith('- ROOT ')]; lines.insert(i+2,'- ROOT فحص الحصر على الراوتر نجح. إصلاح معطيات الحساب محصور بأربعة ملفات: الاحتفاظ بتفاصيل القراءة وربط إعداد الرمز الحقيقي من الجولة نفسها؛ لا قيم مفترضة أو تغيير لشروط الحماية.')
    assert p.read_text(encoding='utf-8')==old and git('rev-parse','HEAD')==head
    p.write_bytes(('\n'.join(lines)+'\n').encode('utf-8'))
    for args in (['git','diff','--check'],['git','add','docs/HANDOFF.md'],['git','commit','-m','docs: claim same-read Binance facts and exact native configuration join'],['git','push','origin',git('branch','--show-current')]): subprocess.run(args,cwd=work,check=True)
    result=git('rev-parse','HEAD'); assert git('ls-remote','origin','refs/heads/'+git('branch','--show-current')).split()[0]==result
    print(json.dumps({'worktree':str(work),'claim_head':result,'result':'PUSH_VERIFIED'}),flush=True)
