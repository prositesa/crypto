from pathlib import Path
from datetime import datetime, timezone
import os
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
env = dict(os.environ, GIT_OPTIONAL_LOCKS='0')
def git(*args):
    return subprocess.run(['git', '-c', 'core.fsmonitor=false', *args], cwd=R, env=env, check=True, capture_output=True).stdout.decode('utf-8')
assert git('branch', '--show-current').strip() == 'main'
assert not git('status', '--porcelain=v1', '-uno').strip()
p = R / 'docs/HANDOFF.md'
before = p.read_text(encoding='utf-8')
text = before
stamp = datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')
entry = f'ANSWER {stamp} ROOT NESTED ORIGIN FINDING AND AMENDMENT: Source942f836c/new50/old126/staticGREEN/currentDEFAULTPG0/207paths remains RUNTIME_UNRUN, independentONEreview8d61516e OPEN1 NESTED-COPY-ORIGIN-1: mutableglobal operation+role can be jointly replaced and self-attest. Preserve942+allfailure/evidence, no originalfinancial run untilfixed. Root read actual direct MarketSourceFrame→OwnedSeries path, parent11fieldorigin/four-cellrequire, preexisting _CONTRACT_VALUE_ROLES and sole candle_store consumer. RELEASE SAME p5_nested_resume branch exact finite source amendment: restore original3bd _clone body literally, add ONE fixed lexical entry factory with INLINE selected Session/Series metadata checks/raw reads/SAMEstrictctor, delegate allotherkinds to captured original3bd body after its authentic Function/Code/globals/closure/default role. NO globallydispatched copier+role, secondmutableanchor, newauthority/cache or late two-phase completion. Bind fixed entry BEFORE old2/row/quality captures; resolve earlier _CONTRACT_VALUE_ROLES declaration ordering explicitly (metadata table may be completed after binding), retaining five named members and extending full closure/default witnesses to actualoriginals. Exact extra product lease src/trader/marketdata/candle_store.py ONLY corresponding contract-value-role metadata validation BEFORE getters/operations; restwholebody held. Preserve parent4cellABI/old2copybodies and selected group isolation, allpre3bdoldfunctions literally held except necessary existingcandle current witness validation; no oldfunction moved/renamed/split, no hardening waiver. Conditional actualPAGE compile pin moves withsource. Tests samequality module + tests/unit/service/test_native_paper_contract_prices.py onlyactualnewclosurecontract controls; old126andoldcontracttests literalheld. Replace/add UNRUN942new controls onlytoexercise actualnewboundary, notweakenoracles: cold direct MarketSourceFrame copy/globaljointdonor/alias/Code/closure/default/Field zero-donor refusal+restoredgenuinepositive; existingactualcandle consumer must rejectnewclosure/default donation before action. Use actual captured session/Candle counts, no money/clock/deadline change. ClaimBEFOREedit, static/inverse/freeze thenSAME8dreview/currentPG/fullaffectedincludinghardening/requirednative; no author runtime or source scope expansion beyondthislease. Root owns qualification and unchanged financial target after acceptance.'
other = f'ANSWER {stamp} ROOT P6 ELAPSED WAIT QUALIFICATION: Current3a8771be7/tree93a63/sourcepacketd10e/RootnonauthorIRf1980773 CLOSED0_SOURCE; canonicalDEFAULTPG0/all2487publicheld/fouractualaffectedpaths. FIRSTfullaffectedformalA PRE-P6-LOCK3A8-A/run-p6-lock3a8-affected-a exec81220 INFLIGHT. FIRSTnew20native DIAG-P6-LOCK3A8-ARM-A terminal20PASS/3.5s/CLEAN/complete+removed, archivepending. Original1894/30 notrelabeledcurrent; actuallock/transfer stillUNRUN, no PID/lockcontrol. AftercurrentformalGREEN Rootprepares reviewedexactCLI/ACK originalsamehold ONElongelapsedwait; no automaticretry/FIFO/Role/RSC/start. HumanAnyIOmaintenancequestionstillPENDING; otherworkcontinues.'
text = text.replace('## Now (current entries only)\n\n', '## Now (current entries only)\n\n' + entry + '\n\n' + other + '\n\n', 1)
rows = [line for line in text.splitlines() if line.startswith('| P5 current PAPER consumer integration |')]
assert len(rows) == 1
text = text.replace(rows[0], '| P5 current PAPER consumer integration | p5_nested_resume source / same independent reviewer / Root qualification / win-naji | Current942/PG0/207paths/new50UNRUN; independent8d61516e OPEN1 mutableglobal copier+witness joint replacement. Root bounded amendment: fixed lexical clone entry inline new2 branch, original3bd body/old2copiers/old126 held; actual candle contract closure/default metadata carried, parentABI4 held. Source/static/freeze then SAMEreview/currentactualaffected/native. Prior3bd126PASS/financial1F1E6432 retained, no readiness/performance/phase claim. |', 1)
rows = [line for line in text.splitlines() if line.startswith('| P6 sync/deploy mutex lifecycle |')]
assert len(rows) == 1
text = text.replace(rows[0], '| P6 sync/deploy mutex lifecycle | Root qualification and operation / p6_sync_mutex frozen source / win-naji | Current3a8/sourcepacketd10e/IRf198 SOURCE_CLOSED0/defaultPG0/fouraffectedpaths; formalA81220 INFLIGHT, new20nativePASS/CLEAN/removed archivepending. Three consumed original attempts/no effects retained; currentowner neverstale-by-age. New Timer/Event elapsed budget+5s probe preserves original protocol, no FIFO/processcontrol. OperationalCLI/newACK/ONElongwait/freshNoOp/post-IDjoin stillowed; no Role/RSC/start/full6. |', 1)
assert p.read_text(encoding='utf-8') == before
p.write_text(text, encoding='utf-8')
git('add', '--', 'docs/HANDOFF.md')
git('commit', '-m', 'docs: scope nested clone origin repair and current sync qualification')
git('push', 'origin', 'main')
print(git('rev-parse', 'HEAD').strip())
