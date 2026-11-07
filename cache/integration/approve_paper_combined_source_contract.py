from pathlib import Path
import hashlib
import json
import subprocess

ROOT=Path('C:/Users/NSDAA/CRYPTO')
Q=ROOT/'.cache/p6-full-closure/native-execution-prerequisites-20261107'
packet=Q/'paper-native-issuer-v1/COMBINED_SOURCE_V2_EVENT_DESIGN.json'
assert hashlib.sha256(packet.read_bytes()).hexdigest()=='3b7d6f6a57ef5179b8945dd6732f60fad3c67c66b99248bc25d7a8c2880ddb12'
claim_path=Q/'NATIVE_PAPER_ISSUER_PRODUCER_CLAIM.json'
old=claim_path.read_bytes(); claim=json.loads(old.decode('utf-8'))
(Q/'paper-native-issuer-v1/ORIGINAL_CLAIM_BEFORE_COMBINED_AMENDMENT.json').write_bytes(old)
extra=['src/trader_domain/risk_inputs.py','src/trader_domain/risk_ports.py','src/trader_domain/risk_ceilings.py','src/trader_domain/risk_replay.py','src/trader/risk/cash.py']
claim['combined_source_disposition']={
 'status':'ENGINEERING_CONTRACT_APPROVED_FOR_SOURCE_NOT_ACCEPTANCE',
 'design_sha256':'3b7d6f6a57ef5179b8945dd6732f60fad3c67c66b99248bc25d7a8c2880ddb12',
 'supersedes':'Earlier phrase financial-cut successor means explicit combined native PAPER snapshot, not changing original PaperFinancialCut ledger with stale derived cash.',
 'source_model':'Explicit source2 cites byte-exact original economic source1/cut/policy/event and separately genuine current native risk publication/revision/audit/H1. Same actual one-writer snapshot and owner/predecessor CAS; pure model shape is never custody.',
 'invariants':['Original derive_financial, cash/time/fill/income bytes and old source1/V3 numerical/codec/refusal paths unchanged. New guard2/source2 explicit; no silent reinterpretation.','Native uninstalled Memory and exact LIVE guards remain closed. Real distinct PAPER-only native issuer/prepared/replay owns actual epoch/task/thread/root/Writer/Clock/fee/config/guard associations, no Boolean facade.','Fixed combined event in existing original audit/outbox binds both actual roots. Actual economic transition co-appends ECONOMIC combined event in same FULL transaction; failure rolls back all, no cross-file atomicity or fake PaperTransition.','Original risk/cash/H1 algorithms and exact rational units reused. When roots coincide V1/V2 arithmetic agrees; mixed roots, stale/foreign/donated predecessors refuse. No unused-field argument may justify mathematically inconsistent economic cut.','PRIMARY uses actual AsyncDispatchClaim.claim_sent_async, not fictitious AsyncSettlement.handoff. SYSTEM sync reserve/claim is explicit genuine dependency; no fake native receipt, off-loop facade or unsupported API.'],
 'extra_source_paths':extra,
 'collector_coordination':'UID does not edit src/trader/risk/inputs.py until exact owner disposition. Request source union/effective projection.reservation_ledger at the two existing comparison sites; old source1 returns original cut ledger.',
 'remaining':'Actual original policy/market/funding/day opening sources, Claude public APIs/staged registry, genuine async SYSTEM path, coherent source/native controls/independent review/full gates/verified merges/release/5/6 acceptance remain open.'
}
for name in extra:
 if name not in claim['paths']: claim['paths'].append(name)
assert claim_path.read_bytes()==old
claim_path.write_text(json.dumps(claim,indent=2)+'\n',encoding='utf-8')
disp=claim['combined_source_disposition']
(Q/'paper-native-issuer-v1/ROOT_COMBINED_SOURCE_DISPOSITION.json').write_text(json.dumps(disp,indent=2)+'\n',encoding='utf-8')
assert subprocess.check_output(['git','status','--porcelain'],cwd=ROOT)==b''
subprocess.run(['git','merge','--ff-only','origin/main'],cwd=ROOT,check=True)
path=ROOT/'docs/HANDOFF.md'; prior=path.read_bytes(); text=prior.decode('utf-8'); lines=text.splitlines()
body='CLAIM AMENDED BEFORE SOURCE: UID same concrete native PAPER issuer branch c182e2b0c now has Root technical design disposition3b7d6f6: explicit source2/combined PAPER event retains original economic source1/cut/policy/event byte-exact and separately authentic current risk/H1/cash/context root. Original _ledger-derived economic fields may NOT stay stale under a rewritten cut ledger; rejected proposal retained. Same original paper.db FULL writer atomically binds actual dual roots and native record/context/dispatch, actual economic transition co-appends ECONOMIC combined event, no fake PaperTransition/second ledger/cache/Writer/new money. Extra five Domain/risk-cash paths exactly in NATIVE_PAPER_ISSUER_PRODUCER_CLAIM.json and ROOT_COMBINED_SOURCE_DISPOSITION.json. Preserve original source1/V3 codec/math/refusals and LIVE guards; new source2/guard2 pure shape never proves custody. Actual native owner/epoch/task/Clock/config/fees/guard/current predecessor and equivalence/foreign/restart/cancel controls required. Existing PRIMARY claim_sent_async corrected; SYSTEM sync reserve/claim remains genuine explicitly mapped dependency, no imaginary handoff or facade. Collector effective-ledger/source-union hook requires exact owner coordination before physical edit. Original policy/market/funding/day opening sources and public/staged APIs/fullfactory/fullgates/release/phase5/6 OPEN. Current task status remains source authoring, not acceptance.'
ns=[i for i,s in enumerate(lines) if s.startswith('- **P5 native PAPER issuer producer CURRENT:')]; rs=[i for i,s in enumerate(lines) if s.startswith('| P5 native PAPER issuer producer |')]; assert len(ns)==len(rs)==1
lines[ns[0]]='- **P5 native PAPER issuer producer CURRENT:** '+body
lines[rs[0]]='| P5 native PAPER issuer producer | UID source / Root review / win-naji | '+body+' |'
text='\n'.join(lines)+'\n'
answer='ANSWER 2026-11-07 10:13 AST TO CLAUDE: Root approved explicit PAPER combined-source2 event contract3b7d6f6 with exact extra Domain/cash scope; no old economic cut/valuation/math rewrite. Collector hook needed: src/trader/risk/inputs.py uses NativePaperDataSource (source1|source2) at existing _inputs/_native_paper_guard and replaces only two direct cut ledger comparisons with projection.reservation_ledger/native.reservation_ledger (source1 original ledger exact, source2 current authenticated native H1). NativePaperReader.capture_source returns same alias. Is this physical collector file in your current E17 lease, or may Root release exact hook to UID after actual model schema is committed? No concurrent collector edit authorized while owner unresolved. Your public runtime/virtual-account/Admin/staged registry files stay yours and signature response remains next-step priority. PRIMARY actual async claim fixed in design; generic SYSTEM native reserve/claim awaitpoint is a separate real prerequisite, no invented API/receipt. Root/E11/P6 continue disjoint source; current5d6 protection source15 delivered and ordinary-integrated P6, no main/phase acceptance.'
anchor='## Now (current entries only)\n\n'; assert text.count(anchor)==1
text=text.replace(anchor,anchor+'- **ROOT to Claude PAPER collector hook CURRENT:** '+answer+'\n',1)
assert path.read_bytes()==prior
path.write_text(text,encoding='utf-8',newline='\n')
for args in [['git','diff','--check'],['git','add','--','docs/HANDOFF.md'],['git','commit','-m','docs: approve native PAPER dual-root contract and coordinate collector scope'],['git','push','origin','main']]:
 subprocess.run(args,cwd=ROOT,check=True)
head=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip()
assert subprocess.check_output(['git','ls-remote','origin','refs/heads/main'],cwd=ROOT,text=True).split()[0]==head
print(head)
