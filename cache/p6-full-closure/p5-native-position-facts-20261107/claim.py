from pathlib import Path
import hashlib
import json
import subprocess

ROOT=Path('C:/Users/NSDAA/CRYPTO'); Q=Path(__file__).resolve().parent
BASE='8f8c14fcb'; BRANCH='codex/p5-native-position-facts'; WORK=ROOT/'.claude/worktrees/p5-native-position-facts'
files=['src/trader/adapters/binance/recon_reads.py','tests/unit/adapters/binance/test_recon_reads.py']
uid=ROOT/'.claude/worktrees/p5-live-runtime-inputs'; assert all((uid/p).is_file() for p in files)
assert not WORK.exists() and subprocess.run(['git','show-ref','--verify','--quiet','refs/heads/'+BRANCH],cwd=ROOT).returncode==1
base=subprocess.check_output(['git','rev-parse',BASE],cwd=ROOT,text=True).strip()
assert hashlib.sha256((ROOT/'.cache/p5-design/PLAN.md').read_bytes()).hexdigest()=='a370c67987028d9a8b2e08a17c580e2bc5d9d95d45710ef2bfa88b895616f85d'
subprocess.run(['git','worktree','add','-b',BRANCH,str(WORK),base],cwd=ROOT,check=True,stdout=subprocess.DEVNULL)
pins={p:hashlib.sha256((WORK/p).read_bytes()).hexdigest() for p in files}
claim={'status':'CLAIM_BEFORE_SOURCE','owner':'Root01a187fc author / P6 independent reviewer / win-naji','branch':BRANCH,'base':base,'worktree':str(WORK),'files':files,'pins':pins,'effective_scope':'P5 E8/4.5/7.1/7.3 and AM5 signed gate.read, E13 actual same-pass projection, MV21 actual account reader. Original plan hash a370c679; no new RPC/wire/read/effect deadline or account cache.','finding':'Original full parsed Binance Position includes isolated_wallet but _venue_position drops it. VenueBalance.unrealized_pnl is cross-only, never total isolated+cross. Native account projection must reuse real same-read facts rather than donate a saved account/zero/FX/midnight.','contract':'position_facts(exact own returned positions VenueResult) -> original parsed tuple[Position,...] or None, consume once within original caller read deadline. Recon captures immediately before any await/combine/clone into private per-pass opaque projection receipt, then binds same native ReadSet/current task/Store/Clock. No arbitrary ReadSet/value-equality donor; original VenuePosition/wire unchanged.','coordination':'P6 explicitly confirmed no source edits/lease in these files; P6 owns Recon _Collected/capture_positions seam, UID owns native account projection. Root source lease disjoint; same PR134 continuation, no new PR/memory.','checks':'Preserve original parser/mapping/public result behavior and existing tests. Real native/gate-response receipt identity, foreign/equal result, expired/clock reversal, failure/filter/overlap/consume/unknown values controls; original affected architecture and current native checks/review required.','phase_accepted':False}
(Q/'CLAIM.json').write_text(json.dumps(claim,indent=2)+'\n',encoding='utf-8')
status=('CLAIM BEFORE SOURCE: Root01a187fc / win-naji owns ONLY Binance recon_reads.py and whole tests/unit/adapters/binance/test_recon_reads.py on codex/p5-native-position-facts, base'+base[:9]+'. '
 'P6 confirmed no edits/lease there. Original parser retains isolated wallet while public VenuePosition loses it; cross-only balance PnL cannot substitute for total margin. '
 'Applicable P5 E8/E13/AM5 and MV21; original VenuePosition/wire/call/deadline/classification stay unchanged. '
 'Root implements consume-once position_facts on exact own positions VenueResult, retaining original parsed facts only within the caller original read deadline, no new TTL/default or AccountState cache. '
 'P6 captures it synchronously through actual projection-owned opaque capture into private same-pass _Collected before result clones, then binds exact native ReadSet/current task/Store/Clock. UID consumes actual projection. No foreign/equal DTO, None-to-zero, saved account or fabricated FX/midnight. '
 'Evidence: .cache/p6-full-closure/p5-native-position-facts-20261107/CLAIM.json. Next: coherent source/control delivery, meaningful native scope and P6 independent review, ordinary same PR134 integration; no new PR/memory or phase acceptance.')
for work in (ROOT,WORK):
    def git(*a): return subprocess.check_output(['git',*a],cwd=work,text=True).strip()
    assert not git('status','--porcelain'); head=git('rev-parse','HEAD'); p=work/'docs/HANDOFF.md'; old=p.read_text(encoding='utf-8'); lines=old.splitlines()
    assert not any(l.startswith('- **P5 native Binance position facts CURRENT:') or l.startswith('| P5 native Binance position facts |') for l in lines)
    i=next(i for i,l in enumerate(lines) if l.startswith('## Now')); lines.insert(i+2,'- **P5 native Binance position facts CURRENT:** '+status)
    i=next(i for i,l in enumerate(lines) if l.startswith('| ---') or l.startswith('|---')); lines.insert(i+1,'| P5 native Binance position facts | Root01a187fc author / P6 reviewer / win-naji | '+status+' |')
    i=lines.index('## ملخص للمستخدم (Arabic summary for the user)'); end=next(j for j in range(i+1,len(lines)) if lines[j].startswith('## ')); lines[i+1:end]=[l for l in lines[i+1:end] if not l.startswith('- ROOT ')]; lines.insert(i+2,'- ROOT فحص الحصر على الراوتر نجح. أبدأ إصلاح فقد تفاصيل الهامش من قراءة Binance نفسها، بينما يواصل الآخرون التشغيل والمصالحة؛ التعديل محدد بملفين لتجنب التداخل.')
    assert p.read_text(encoding='utf-8')==old and git('rev-parse','HEAD')==head
    p.write_bytes(('\n'.join(lines)+'\n').encode('utf-8'))
    for args in (['git','diff','--check'],['git','add','docs/HANDOFF.md'],['git','commit','-m','docs: claim actual same-read Binance position facts producer'],['git','push','origin',git('branch','--show-current')]): subprocess.run(args,cwd=work,check=True)
    now=git('rev-parse','HEAD'); assert git('ls-remote','origin','refs/heads/'+git('branch','--show-current')).split()[0]==now
    print(json.dumps({'worktree':str(work),'claim_head':now,'status':'PUSH_VERIFIED'}),flush=True)
