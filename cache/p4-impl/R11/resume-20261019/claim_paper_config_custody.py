from pathlib import Path
from datetime import datetime,timezone
import hashlib,json,subprocess
root=Path(__file__).resolve().parents[4];here=Path(__file__).resolve().parent
sha=lambda raw:hashlib.sha256(raw).hexdigest()
for label,count in [('sync-boundary-risk-originals-publication',63),('sync-boundary-maintenance-publication-safe',58)]:
 proof=json.loads((here/(label+'.json')).read_bytes());assert proof['allExact'] and len(proof['objects'])==count
api_raw=(here/'paper-config-custody-implementation-api-v1.md').read_bytes();assert sha(api_raw)=='7aaecb738832cc1c589efe3529252ec447b67b9954108f8d0ffb3304d71d7645'
pins=json.loads((here/'paper-config-custody-implementation-api-v1-pins.json').read_bytes())
for name,meta in pins['sourcePins'].items():assert sha((root/name).read_bytes())==meta['sha256'],name
assert sha((root/'tests/unit/ctl/test_virtual_account_wiring.py').read_bytes())=='4883a6eb2ea5f0a7fc478370bde2e66a0ba071206467abb022e2bb663948a061'
newpaths=['src/trader_domain/paper_config.py','src/trader/risk/paper_config.py','tests/unit/risk/test_paper_config_source.py','tests/unit/ctl/test_paper_config_wiring.py']
for name in newpaths:assert not (root/name).exists(),name
run=lambda *args:subprocess.run(['git','-c','core.fsmonitor=false',*args],cwd=root,capture_output=True,check=True,timeout=30).stdout.decode().strip()
head=run('rev-parse','HEAD');assert head==run('rev-parse','origin/main')
assert not run('status','--porcelain'), 'existing tracked/untracked work must be reconciled before claim'
stamp=datetime.now(timezone.utc).isoformat();marker='ACTIVE SAME R11 paper-config custody claim'
note=f'''- {marker} {stamp}; win-naji/main/Codex01a15a21.
  Continuity prerequisite COMPLETE: source checkpoint {head[:8]}; authoritative
  SYNC-OPENAI-BOUNDARY/run-0002 GREEN23265PASS/leg, only exact existing ledger.
  NormalSYNC0 completed; exact originalrisk63/63 and maintenance58/58 selected
  files proven at immutable origin refs, INCLUDING6previouslyblockedcacheblobs
  and SAME2 Claude memory. Proofs sync-boundary-risk-originals-publication.json
  and sync-boundary-maintenance-publication-safe.json. Original Windows XML stays
  local/unchanged:7positive fixture names trigger actualscanner. Safe derivative
  changes ONLY those7name attribute spans; alloutcomes/anonymousinterruption stay
  exact. First failed53of54 proof+rawhash retained; no allowlist/filter relaxation.
  PriorRED/INFRA remain retained.
  Continue SAME existing R11 task; claim FIVE source paths BEFORE product edits:
  NEW src/trader_domain/paper_config.py +src/trader/risk/paper_config.py;
  existing src/trader/risk/memory_store.py +virtual_account.py and
  src/trader/admin/ctl/virtual_account.py. NEW tests unit/risk/test_paper_config_source.py
  and unit/ctl/test_paper_config_wiring.py. ALSO existing test_virtual_account_wiring.py
  for constructor/initialize OBSERVATION instrumentation only (originalsysprofile
  hooks replace class/methodmonkeypatch); preserve alloldassertions/testIDs.
  Total5source/3testpaths,4newfiles. No other active source owner found.
  API7aaecb73/pins477ade5f independently rootreview3dd80660;12actualsources exact.
  Neutral/domain, native/admin, risk owner and tests have CACHE-ONLY candidates;
  rootadopts/applies only reviewed bytes AFTER this claim commit+normalSYNC0.
  SameRoot7/Book5, required configchild onlyonOwnedVirtual; generic/pre-genesis
  lookupNone, actual native completed load+ownedgenesis registers localmodel.
  Actual distinct maker/taker defaults/rowhistory; no historicalJSON reinterpretation
  or authenticated actor/store/exchange proof. Old ManualClock genesis preserved;
  exact SystemClock nonpositive configactivation raises honestly. Real native
  source/function/primitive cutset, one terminal/attempt, offlock heavycopies,
  Native producer MUST own actualcopy/load/bundle/genesis, with one-time sealed
  exactclass/originalvalidate registration; no Settings/record/callback donation.
  Tinyfinalconstructor/slot guards mandatory; hierarchy/metaclass rewriting outside
  finite trustedcomposition scope. Actual same-loop postgenesis signing-negative
  integration remains coverageDEBT; withdrawn cross-loop fixture is not accepted.
  actual final M0/U/M1+compiled selectedbranch/signingns guard, bounded final
  shells+wholeRootCAS, historical duplicate-first, stickyclose/reloadunsupported.
  Historical ACTIVE survives later genuine clock/market/financial roots; capture
  carries unchangedactivation +same-root currentfinancialcoordinate, no newtime.
  NEXT normalSYNC this claim/rootadopt all941old +4new explicit paths; finish
  source/test candidate review/statics/preservation then actual bothOS focused
  finite checks with real native Linux factory/source controls and exact pins.
  No current FeeSource bridge, fee-age policy, ENTRY, routerdeploy or LIVE grant.
  FullR11 qualityUTC/effectiveconfig18P/guard/lifecycle/preludes/compiler/
  mandatoryENTRY/recheck/durability/fullgate+mutations remain INCOMPLETE.

'''
backup=here/('paper-config-claim-before-'+stamp.replace(':','').replace('.',''));backup.mkdir();records=[]
def write(p,data,expected):
 current=p.read_bytes();assert current==expected,'shared update before claim'
 (backup/(('memory-' if p.parent.name=='memory' else '')+p.name)).write_bytes(current)
 assert p.read_bytes()==expected,'shared update before final claim write'
 p.write_bytes(data);records.append({'path':str(p),'before':sha(expected),'after':sha(data)})
p=root/'docs/HANDOFF.md';old=p.read_bytes();assert marker.encode() not in old
anchor=b'- SYNC BOUNDARY AND R11 GATE HYGIENE ACCEPTED ';assert old.count(anchor)==1
pos=old.index(anchor);raw=old[:pos]+note.encode()+old[pos:];lines=raw.splitlines(keepends=True)
assert sum(line.startswith(b'| three-way sync, handoff docs, merge check |') for line in lines)==1
assert sum(line.startswith(b'| P4 chunk B ') for line in lines)==1
for i,line in enumerate(lines):
 if line.startswith(b'| three-way sync, handoff docs, merge check |'):
  assert b'exact63+54 selected publication proof NEXT.' in line
  lines[i]=line.replace(b'exact63+54 selected publication proof NEXT.',b'exact63/63 originalrisk +58/58 maintenanceSAFE selected publication COMPLETE incl6cache+SAME2; rawWindowsXML localblocked positivefixture names, exactoutcome derivativepublished; same-task continuity maintenance DONE.',1)
 if line.startswith(b'| P4 chunk B '):
  phrase=b'continuity repair GREEN; exact publication NEXT then same R11 config custody;';assert line.count(phrase)==1
  lines[i]=line.replace(phrase,b'continuity repair+selected publication COMPLETE; ACTIVE SAME R11 five-source/two-new+one-existing-test native paper-config custody claim, API7aaecb73; claim/sync/rootadopt before edits;',1)
write(p,b''.join(lines),old)
m=Path('C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory')
for name in ('MEMORY.md','project_ai-trader-desktop.md'):
 p=m/name;old=p.read_bytes();assert marker.encode() not in old
 anchor=b'CURRENT ';pos=old.index(anchor)
 write(p,old[:pos]+f'CURRENT {stamp} SAME native paper-config custody claim BEFORE edits.\n'.encode()+note.encode()+old[pos:],old)
(here/'paper-config-claim.json').write_text(json.dumps({'at':stamp,'baselineMain':head,'api_sha256':sha(api_raw),'newPaths':newpaths,'files':records},indent=2)+'\n',encoding='utf8')
print(json.dumps({'claimed':True,'beforeMain':head,'files':len(records),'newPaths':newpaths}))
