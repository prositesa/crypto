from pathlib import Path
import json
import subprocess

ROOT=Path('C:/Users/NSDAA/CRYPTO')
Q=ROOT/'.cache/p6-full-closure/native-execution-prerequisites-20261107'
claim={
 'owner':'UID source / Root technical disposition+independent integrated review / win-naji',
 'goal':'Genuine PAPER-only native risk publication, coupled financial reservation/cash successor, prepared admission and restart. Actual P5/E15/E17 prerequisite, not new LIVE authority.',
 'preflight':'consumed-aggregate-v2/PAPER_V3_ISSUER_PREFLIGHT.json SHA d87518db6edd028443a96fd54c6fd2d3cba6a118747f7e1b4a6a32539b0d9a43; 077848ea9 exact25 input pins, requalify affected changed inputs only',
 'paths':['NEW src/trader/risk/native_paper.py','src/trader/risk/memory_store.py','src/trader/risk/engine.py','NEW src/trader/store/repos/paper_risk.py','src/trader/store/repos/paper.py','src/trader/store/repos/paper_financial.py','src/trader_domain/paper_financial.py','NEW src/trader/sys/service/paper_runtime.py'],
 'tests':['NEW tests/unit/risk/test_paper_native_issuer.py','WHOLE tests/unit/risk/test_paper_native_context.py','WHOLE tests/unit/store/test_e4_paper.py','NEW tests/unit/service/test_paper_runtime.py'],
 'disposition':[
  'Use a genuine distinct financial/risk publication event in original paper.db audit/outbox, NOT fabricated/no-op PaperTransition or venue ACK. Choose explicit closed event codec and exact actual existing schema grammar before implementation; numbered migration only if an actual required structure cannot live in original audit/outbox.',
  'Original same PAPER Writer FULL transaction atomically publishes native risk root/receipt/full V3 context/cash/reservations AND coupled original financial-cut successor. Same predecessor/root/policy/scopes, no cross-db pretend atomicity, second ledger/cache/Writer/pool.',
  'Financial-only reservation successor uses actual previous native venue states and original money/ledger algorithms. Preserve original venue transition identity, economic fill/income IDs, cash and valuation timestamps; do not restamp stale observations as fresh or duplicate effects. Explicit new financial event is never labelled a native venue transition.',
  'Keep existing uninstalled Memory V3 refusals and exact LIVE DurableRiskRepository/PreparedEntry/native engine guards. Install a distinct genuine PAPER-only issuer/prepared route with real native Writer/Clock/root/task/lifetime/actual approval/context seals, no cast/facade or favorable installed Boolean.',
  'Policy inputs are the actual existing PaperRepository/PaperFinancialPolicy source; no new monetary defaults, pool allocation, FX/price/funding/day-opening values or invented observations. Missing real policy issuer remains explicit upstream debt, not synthesized DATA or whole factory acceptance.',
  'Actual commit-before-reply duplicate/reopen must replay same complete risk/financial/context/cash chain without new reservation/resend. Canceled/late observer retains actual physical work and cannot issue approval; original bounded publication/read/lifetime contracts held.',
  'Source plan/closed event and actual commit/replay call-order proof first, then coherent source and meaningful native controls. No product method move/split absent actual required H1-H5; no weakening tests or relaxing limits to pass.',
 ],
 'branch':'Claim separate concrete task branch/PR (preserve current aggregate077/90e048 work first); canonical CRYPTO owns all cache/memory. One PR for whole native PAPER issuer, not per helper delivery. No main product source edit or auto-merge unfinished work.',
 'coordination':'Claude keeps runtime startup/public paper Writer/native_paper/config/Admin APIs and staged MV21 registry, UID aggregate uses SAME134 consumer. Do not touch those leased files; actual delivered signatures have next-step priority. P6 owns LIVE Recon/OMS/native census. Root/E11 owns SI9/control prefix. No slot/fullgate dispatched without Root coordination.',
 'acceptance':'Component remains OPEN until actual source, original controls, independent integrated review, required exact-source whole/native gates, verified dependency merge. Full factory/policy/release/5/6 acceptance separately OPEN.'
}
(Q/'NATIVE_PAPER_ISSUER_PRODUCER_CLAIM.json').write_text(json.dumps(claim,indent=2)+'\n',encoding='utf-8')
body='CLAIM BEFORE SOURCE: UID takes actual PAPER-only native risk/financial issuer prerequisite, Root technical disposition/review, separate concrete branch/PR after preserving aggregate90e048; canonical cache/memory only. Actual source-pinned mapd87518db identifies deliberate MemoryV3 refusals, LIVE-only preparation and mandatory equality of risk/financial reservation cuts. Genuine distinct financial/risk event in original paper.db audit/outbox atomically couples original FULL risk/context/receipt/cash/ledger and financial-cut successor; never fake no-op venue transition/ACK, second ledger/Writer/cache or cross-file pretend transaction. Preserve exact LIVE/uninstalled Memory refusals, original math/economic IDs/as-of timestamps; distinct native PAPER preparation/replay custody, not a cast or installed Boolean. Exact eight source/four whole-or-new test paths and closed-event/commit/replay obligations in NATIVE_PAPER_ISSUER_PRODUCER_CLAIM.json. Actual original policy/funding/FX/day-opening sources remain required; no new defaults/donated observations or false full factory. Claude public Store/native_paper/staged registry APIs retain ownership and next-step signature priority; P6 keeps LIVE publisher. First event/source call-order proof then coherent source/native controls/review; no fullgate/phase acceptance.'
answer='ANSWER 2026-11-07 09:31 AST TO CLAUDE: Actual PAPER mapd87518db confirms native_paper read hook is necessary but does not install executable V3/prepared/restart custody. Root claims UID for distinct native PAPER-only risk/financial issuer over existing policy/Store, preserving both original Memory refusals and LIVE guards; explicit coherent financial/risk event in original paper.db, no fake venue transition/ACK or duplicate ledger. Your public runtime/paper Writer/native_paper/config/Admin/staged registry files remain exclusively yours; no private bypass or competing producer. Exact claim NATIVE_PAPER_ISSUER_PRODUCER_CLAIM.json. UID consumes your actual signatures as next-step priority while source work stays disjoint; please retain actual same-owned paper repository lifetime in public hook. This does not close PAPER factory/policy inputs or phases. Root watcher90 continues, exact15 ACKs still pending actual whole/native terminal acceptance.'
assert subprocess.check_output(['git','status','--porcelain'],cwd=ROOT)==b''
subprocess.run(['git','merge','--ff-only','origin/main'],cwd=ROOT,check=True)
path=ROOT/'docs/HANDOFF.md'; prior=path.read_bytes(); text=prior.decode('utf-8')
anchor='## Now (current entries only)\n\n'; table='| PR | Exact head | Source status and dependency |\n|---|---|---|\n'
assert text.count(anchor)==text.count(table)==1
text=text.replace(anchor,anchor+'- **P5 native PAPER issuer producer CURRENT:** '+body+'\n- **ROOT to Claude native PAPER lease CURRENT:** '+answer+'\n',1)
text=text.replace(table,table+'| P5 native PAPER issuer producer | UID source / Root review / win-naji | '+body+' |\n',1)
assert path.read_bytes()==prior
path.write_text(text,encoding='utf-8',newline='\n')
for args in [['git','diff','--check'],['git','add','--','docs/HANDOFF.md'],['git','commit','-m','docs: claim genuine native PAPER issuer prerequisite with coupled publication'],['git','push','origin','main']]:
    subprocess.run(args,cwd=ROOT,check=True)
head=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip()
assert subprocess.check_output(['git','ls-remote','origin','refs/heads/main'],cwd=ROOT,text=True).split()[0]==head
print(head)
