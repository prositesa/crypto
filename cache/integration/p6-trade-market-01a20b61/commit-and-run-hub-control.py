from pathlib import Path
import subprocess,json,hashlib
canon=Path('C:/Users/NSDAA/CRYPTO');repo=canon/'.claude/worktrees/p6-trade-join-01a20b61';area=canon/'.cache/integration/p6-trade-market-01a20b61';paths=['docs/HANDOFF.md','docs/spec/mistakes-ledger.md','tests/unit/marketdata/test_trade_display_owner.py']
if any(not(repo/p).is_file() for p in paths): raise RuntimeError('Preflight all actual branch destinations')
p=repo/'tests/unit/marketdata/test_trade_display_owner.py';s=p.read_text(encoding='utf-8').replace('Typed public DATA reads; the real Hub owns all tasks/feeds and native receipts.','Typed public DATA reads; the real Hub owns tasks, feeds and capture clocks.',1);p.write_text(s,encoding='utf-8',newline='\n')
p=repo/'docs/HANDOFF.md';s=p.read_text(encoding='utf-8').replace('Test-only static/Linux result pending;','Ruff/format1 +strictMypy1 GREEN; new actualHub Linux control pending;',1)
proof=json.loads((canon/'.cache/integration/diagnostics/DIAG-P6-TRADE-DIRECT2-B/archive-proof.json').read_text(encoding='utf-8'))
if proof['archive_sha256'] not in s: raise RuntimeError('Actual archive SHA absent/mismatched in evidence line')
p.write_text(s,encoding='utf-8',newline='\n')
p=repo/'docs/spec/mistakes-ledger.md';s=p.read_text(encoding='utf-8');s+='''\nCanonical direct8 retry2dc77 now passes589; official full7-file diagnostic/Linux/proof archive197b12c8152889d32273e8bff1862898a5f07de8f4eddcceda22946008040e80 byte/CRC verified and exact owned freeze removed. This closes the stale expected-vocabulary failures while product15 stays unchanged. It does not exercise real MarketHub assembly: the unit store/job controls are separate. Add a bounded healthy integration through actual HubRig/HubParts and original start/stream/seed/broker/selected borrower/close contracts, using the documented merged UM+CM feed and original capture clocks; never infer that wiring from589 component passes. New actualHub control statics GREEN1; runtime remains unrun at this commit.\n''';p.write_text(s,encoding='utf-8',newline='\n')
subprocess.run(['C:/Python314/python.exe','-I',str(canon/'_wf/codex-01a20b61/checked_commit.py'),'--repo',str(repo),'--message','test(p6): exercise actual Hub display producer lifetime','--push','HEAD:codex/p6-trade-join-01a20b61',*paths],check=True,encoding='utf-8')
head=subprocess.run(['git','-C',str(repo),'rev-parse','HEAD'],check=True,capture_output=True,encoding='utf-8').stdout.strip();label='DIAG-P6-TRADE-HUB-B';frozen=canon/'.cache/integration/frozen'/label
if frozen.exists(): raise RuntimeError('Preserve existing frozen run')
subprocess.run(['git','-C',str(canon),'worktree','add','--detach',str(frozen),head],check=True,capture_output=True)
subprocess.run(['git','-C',str(canon),'worktree','lock','--reason',f'Codex01a20b61 owned {label}',str(frozen)],check=True,capture_output=True)
for args,want in [(['rev-parse','HEAD'],head),(['status','--porcelain'],''),(['rev-parse','--abbrev-ref','HEAD'],'HEAD')]:
 got=subprocess.run(['git','-C',str(frozen),*args],check=True,capture_output=True,encoding='utf-8').stdout.strip()
 if got!=want: raise RuntimeError('Exact clean detached frozen source not proved')
(area/'actual-producer-hub-source.json').write_text(json.dumps({'label':label,'head':head,'frozen':str(frozen),'remote_ref':'origin/codex/p6-trade-join-01a20b61','selector':'tests/unit/marketdata/test_trade_display_owner.py::test_actual_hub_seeds_merged_tickers_borrows_prints_and_joins_owned_tasks','product_source_changed':False},indent=2)+'\n',encoding='utf-8',newline='\n')
print(json.dumps({'head':head,'label':label}),flush=True)
subprocess.run(['C:/Python314/python.exe','-I',str(canon/'_wf/claude-85437152/qualify.py'),str(frozen),label,'--leg','B','--target','x86','--diagnostic','--','tests/unit/marketdata/test_trade_display_owner.py::test_actual_hub_seeds_merged_tickers_borrows_prints_and_joins_owned_tasks'],check=True,encoding='utf-8')
