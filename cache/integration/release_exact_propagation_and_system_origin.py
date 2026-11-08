from datetime import datetime,timezone
from pathlib import Path
import hashlib,json,subprocess
r=Path('C:/Users/NSDAA/CRYPTO')
q=r/'.cache/p6-full-closure/native-execution-prerequisites-20261107/native-close-supplier-v1/system-query-v1'
d={
 'utc':datetime.now(timezone.utc).isoformat(),'status':'PRECISE_SOURCE_EXTENSION_RELEASED_NOT_ACCEPTANCE','owner':'UID SAME134',
 'finding':'Registered Journal/Writer metadata plus direct public reserve(record) is DATA, not proof original Engine dispatched that particular record. Source context cannot donate dispatch actor provenance.',
 'lease':{
  'src/trader/execution/engine.py':'Additive closed original per-record SYSTEM issuance at actual _submit_system immediately after original _system_record produces its exact object and before reserve; minimal adjacent once-only native issuer binding/census. No original safety validation/send/retry/timeout/math move or replacement.',
  'src/trader_domain/exec_journal.py':'ONLY DispatchRecord dataclass decorator weakref_slot=True if required for the actual identity registry (currently frozen slots). No fields/body()/from_body()/wire/schema/default changes.',
  'current UID system_orders/Journal/runtime supplier nodes':'Consume exact actual issued record identity/body/request/actor/Task/Clock/boot/settle binding at original TX1; propagate original object through checked body copy. No stack/frame/reflection proof, current-writer Task comparison, generic callback or caller ready/native flag.'
 },
 'constraints':[
  'Closed defining-module issuer originals and genuine actual runtime/Engine/Journal binding before use. Actual coroutine Task is captured when Engine issues; Writer validates retained witness and same native owners/physical invocation, not asyncio.current_task on Writer.',
  'Copied/equal-content/reconstructed DispatchRecord cannot donate issuance. Weak identity witness must compare actual record object as well as body/hash; a dictionary equality hit is insufficient.',
  'Record/witness survives actual queued/running physical TX1 even after observer cancellation; retire only with actual work lifetime or weak record liveness. No observer-finally revocation before physical completion, no unbounded leaked registry/new worker.',
  'Original direct Journal DATA/legacy/recovery behavior remains legal, but receives no new native issuance merely by being reserved. Missing native producer origin remains explicitly HELD; do not silently retroqualify metadata-only snapshot v1 from921 as Engine proof.',
  'Store keeps layer law: no Sys/Engine import. Explicit concrete original issuer protocol/binding only; no callback-shaped public registration that grants native authority.',
  'Original normal ORDER+reduceOnly eligibility only; ALGO/closePosition/triggered-child stays existing separate chain.',
  'New genuine actual Engine submit_system->original TX1/TX2/O2 source controls plus direct DATA, copied record, foreign actor/Task/Clock, cancellation/late physical write/replay refusal controls. No fake row/Guard/task permission. Old11 remain primitive-only/historical, no native acceptance transferred.'
 ],'native':'HOLD Claude8Docker/7ARM; current921 metadata source/11primitive controls are bounded and ALLUNRUN, not source-ready.'
}
p=q/'ROOT_PER_RECORD_ENGINE_ORIGIN_LEASE.json'; assert not p.exists(); p.write_text(json.dumps(d,ensure_ascii=False,indent=2)+'\n',encoding='utf-8'); sha=hashlib.sha256(p.read_bytes()).hexdigest()
def git(*a): return subprocess.check_output(['git',*a],cwd=r,text=True,encoding='utf-8').strip()
assert git('status','--porcelain')==''
h=r/'docs/HANDOFF.md'; b=h.read_bytes(); s=b.decode('utf-8'); now=datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')
line=f'ANSWER {now} TO CLAUDE/UID/RECON/E11: RELEASE exactUID SYSTEMoriginalper-recordEngine issuance seam {sha} per ROOT_PER_RECORD_ENGINE_ORIGIN_LEASE.json: Engine._submit_system originalrecord object before reserve +closed once-native binding; DispatchRecord weakref_slot decoratorONLY ifneeded/no body-fields-wire changes. Actualrecord/Task/request/actor/Clock proof must survivephysicalTX1 observercancel; no reflection/flag/callbackauthority. DirectJournalDATA remainslegalbutnotnativeorigin; current921/469 primitive11 static159 are bounded/UNRUN, not source-ready. Recon nativequery holdsorigin gapuntilnewproducer. ALSO RELEASE E11 ONLY adapters/paper/state.py capture_engine+restore_engine metadata propagation/imports needed by taggednativeflat; oldwire/defaults/profile/Clock checks exact, no codec/matching rewrite. Both owners recordbefore-source and inverses; no newnativebeforeClaude release. Rootfunding5source WIP nowRuffGREEN, typedDATA/sharedquota/original publicpipeline; actualpairedissuer/tests pending, no currentness/rate invention.'
s=s.replace('## Now (current entries only)','## Now (current entries only)\n\n'+line,1)
assert h.read_bytes()==b and git('status','--porcelain')=='';h.write_bytes(s.encode('utf-8'))
subprocess.run(['git','diff','--check'],cwd=r,check=True);subprocess.run(['git','add','--','docs/HANDOFF.md'],cwd=r,check=True);subprocess.run(['git','commit','-m','Bind native SYSTEM snapshots to original per-record Engine issuance'],cwd=r,check=True);subprocess.run(['git','push','origin','main'],cwd=r,check=True)
print(json.dumps({'main':git('rev-parse','HEAD'),'origin_lease_sha256':sha}))
