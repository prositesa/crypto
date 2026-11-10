from pathlib import Path
from datetime import datetime, timezone
import os
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
env = dict(os.environ, GIT_OPTIONAL_LOCKS='0')
def git(*args):
    return subprocess.run(['git', '-c', 'core.fsmonitor=false', *args], cwd=R, env=env, check=True, capture_output=True).stdout.decode('utf-8')
assert git('branch', '--show-current').strip() == 'main' and not git('status', '--porcelain=v1', '-uno').strip()
head = git('rev-parse', 'HEAD').strip()
P = R / 'docs/HANDOFF.md'
before = P.read_text(encoding='utf-8')
text = before
stamp = datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')
entry = f'ANSWER {stamp} RELEASED UID P5 NESTED COPY: ACCEPT finitecausalproposal f47248ea afteractual3bd643/d720/126PASS: withinONE genericclone OwnedSession/OwnedSeries nestedSessionState/Candle areprecloned thenSAMEstrictCtor post_init clonesagain. This is sourceproven duplicatedcomputation, NOT dominanttime/sufficiency proof; independentStore/Root/qualitycopies stayexact. SAMEqualitybranch3bd/W sourcelease ONLY Domain_clone exact2selection plusADD separatefinite2checkedcopier originaloperation-authentication, existingqualitytest/newcausalcontrols/conditionalcompile-provenPAGEpins/AGENTS/HF. Existinginstrument/schedulecopier bodies+their isolatedmetadata dependencies held; newSession/Series metadata isolatedeachother, no genericregistry/schema/valuecache/newkind/Sourceissuer/nativeABI/parentbridge/worker. Reuseexistingstrictmetadata-beforegetter pattern: actualClass/MRO/namespace/slots/Field/annotations/virtualannotator +Ctor/post_init/checked_fields/typed/clone/fields/getHints Code/globals/closure/defaults verified BEFORE rawgetter/call; invoke SAMEoriginalstrictCtorONCE, every nestedfield validated/copied. No objectnew/modelconstruct/uncheckedcast/skiptyped. Preserve36allowlist/freshannotations/genericfallbackforallotherkinds/quality6/Store+terminalindependentcopies/RootClock/CAS/deadlines/61peers/OMSdebt. FIRSTreadactualfinalization+origin/callee contracts so newhelper cannot be replaced or old2inputs widened; STOPwithpreciseABIproposal ifleasecannotfit ratherthanbroadeningauthority. Original126literalAST held; addgenuineoriginalCode nested2→1 reference/control, nonemptyactualsession/Candlelength (not499hardcode), strictCtor1/deepdetachment/malformed/getter+alias+Code/Field donor0/refusal/restore/financialcontrol. ClaimBEFOREsource/rule/static/inverse/freezeONLY, no authoractualtests/PG/native/observer. RootcurrentPG/affectedcontrols+sameoriginalcostOFFPAPERafterreview, no unchanged126replaywithoutinputimpact. Root .3copy69950stillINFLIGHT/exclusive; no SSH/native byauthors.'
assert 'RELEASED UID P5 NESTED COPY:' not in text
text = text.replace('## Now (current entries only)\n\n', '## Now (current entries only)\n\n' + entry + '\n\n', 1)
rows = [line for line in text.splitlines() if line.startswith('| Phase 5 full closure |')]
assert len(rows) == 1
text = text.replace(rows[0], '| Phase 5 full closure | Root01a187fc runtime / UID nestedcopy source / win-naji | OPEN. Product3bd native126PASS7a9f/currentPG0/IR16298; originalfinancial1F1E6432/coverage0/4x499PUBLISHED no performance oracceptedorder. Newsourceleasef472 onlyOwnedSession+OwnedSeries within-one-copy double construction remedy, originalstrictCtor+independentcopies held; sourceauthoringthenRootchecks. HTTPe872 PG0/new2baselinequeuedafterP6copy69950. Durable result/recovery/default/additions/currentaffected/finaltrain/review/merge/deploy/acceptance OPEN. |', 1)
rows = [line for line in text.splitlines() if line.startswith('| P6 connection-worker parent death kernel controls |')]
assert len(rows) == 1
text = text.replace(rows[0], '| P6 connection-worker parent death kernel controls | E11 frozen source / Root current qualification / win-naji; PR172DRAFT | Currentd1b51a108/tree38218512/f6cd source600/RootSAMEIR2d0224dd, actualcurrentDEFAULTPG0/CLEAN/2488public/oneaffectedpath. FIRSTformalx86wholeaffected10 PRE-P6-PARENTD1B-A/run-p6-parentd1b-affected-a INFLIGHT. All10nativeUNRUN queuedafterRootcopy69950; old0b1a/PG17bRED retained, exactoneoutercallfix/no newrunner/waiver/oraclechange. Fullproc-loss/providers/outertimeout/roles/finaltrain/whole6 OPEN. |', 1)
assert git('rev-parse', 'HEAD').strip() == head and P.read_text(encoding='utf-8') == before
P.write_text(text, encoding='utf-8', newline='\n')
git('add', '--', 'docs/HANDOFF.md')
assert git('rev-parse', 'HEAD').strip() == head
print(git('commit', '-m', 'docs: claim nested copy repair while phase6 transfer and checks run'))
print(git('push', 'origin', 'main'))
print('MAIN', git('rev-parse', 'HEAD').strip())
