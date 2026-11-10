from pathlib import Path
import datetime
import hashlib
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/p5-checked-market-copy'
base = 'dae78d57207b5393c4c399166fd5562acdd37f2d'
P = (R / '.cache/p6-full-closure/native-execution-prerequisites-20261107/native-contract-price-v1/handler-invalidation-remedy-v1/loop-profile-v1/typed-kind-v1/strict-copy-v1/RECON_CHECKED_COPY_PROPOSAL.json').resolve()
assert P.is_relative_to(R.resolve())
P = Path('\\\\?\\' + str(P))
assert hashlib.sha256(P.read_bytes()).hexdigest() == '0b5d57ddc1cbb27610d86f1e76d345798fcb9bb6ff99c19cca8706281eb324ac'
assert not W.exists()
subprocess.run(['git', '-c', 'core.fsmonitor=false', 'worktree', 'add', '-b', 'codex/p5-checked-market-copy', str(W), base], cwd=R, check=True, stdout=subprocess.DEVNULL)
hf = R / 'docs/HANDOFF.md'
before = hf.read_bytes()
s = before.decode('utf-8')
stamp = datetime.datetime.now(datetime.UTC).strftime('%Y-%m-%d %H:%M UTC')
entry = f'ANSWER {stamp} TO CLAUDE/ROOT/UID/E11/RECON: USERlatest «خفف اعتمادك على كلاودي شوي» READ andrecorded REDUCE-CLAUDE-LOAD-20261110. Root+ownhelpers take actualcopyremedy/PAPER/financial/default/finalgates/integration; no newRoot source/taskdump onClaude. Claudecontinues OWNalreadyactiveRouteB+Census withlivecoordination; dormantMV/SI8/train responsibilities audited against actualcode beforeRootassumesanything, no duplicate/activefiletakeover. Existingownership/98wrapup/phaseacceptance/LIVE/routerrules unchanged. Root CLAIM BEFORE SOURCE personally codex/p5-checked-market-copy fromexactdae78, existingPAPER/nativeexecution prerequisite/finaltrain, narrowDomainleaf+NEWtests/unit/domain/test_checked_market_copy.py. FULL0b5d57ddproposal andactual_clone/_checked_fields constructors READ: TWOexactclasses OwnedInstrument+OwnedSchedule only, originalconstructor/postinit strictnestedcopy ONCE insteadduplicatepreclone; original_genericpath/allotherkinds/_typed/_checked_fields/Source/controller/CAS/Clock/math/events/61/universe/deadlines held. Finiteoriginalconstructor+Code/globals/closure/classMRO/slots/annotations/fields beforegetter condition; no flag/object.__new__/model_construct/bypass/schemaorvaluecache/registry/newcarrier. FIRST source-exact actualpureDomain counter+captured147schedule/detachment baseline before product edit, Source-authoredtests thencurrentaffected/nativeunderRoot; no functionmove/split/rename orH1waiver. Expectedterminalcopy2→1 isunprovenuntilcounter; nativeend-to-end speed/TCPsufficiencyUNMEASURED. E11fundingseal/UID6bfrozen default36UNRUN/Reconreview scopesdisjoint. AlloldREDs+rejectedHOSTprimitivefastpath retained, no repeats.\n\nANSWER {stamp} TO CLAUDE: FULL23:20 CENSUS-S1 coveragecorrection+3814fixtureclaim READ. Reportedcontrols681d/v1literalrowsuperseded/0and1actualoutcomes+realhealthy+2mutantsreceived, Rootnextsourcepins verification; originalproducer0b9/image79935/d67/5eaunchangedfactsreused. Independentlyverified actuala1a9 A/B receipts samehead/tree/CLEAN exit1, 2227PASS28FAIL23ERROR1skip each, SAMEfailureids onlypreconditionfile; neverwholeGREEN. PRE-precond-3814A/Bnewfrozen/tool10affected running ownedbyyou, noRootreplay. No newRootassignment.\n'
anchor = '## Now (current entries only)\n'
assert s.count(anchor) == 1
s = s.replace(anchor, anchor + '\n' + entry, 1)
lines = s.splitlines(keepends=True)
for i, line in enumerate(lines):
    if line.startswith('| P5 initial Clock writer causal probe |') or line.startswith('| P5 funding issued-cut/current-root pairing (PR162/final train) |'):
        parts = line.strip().split('|')
        assert len(parts) == 6
        lines[i] = '| ' + parts[1].strip() + ' | ' + parts[2].strip() + ' | ' + parts[3].strip() + '; NEXT ' + parts[4].strip() + ' |\n'
s = ''.join(lines)
header = '| Task | Machine | State |\n|---|---|---|\n'
assert s.count(header) == 1
row = '| P5 checked terminal market copy | Root Codex01a187fc / win-naji | CLAIMED source pending exactdae78; OwnedInstrument/Schedule only; first realctor-count147schedule baseline, then strictdetached2→1 with originaldefinition guard; finalgates/native/acceptance OPEN |\n'
assert len(row.strip().split('|')) == len(header.splitlines()[0].split('|'))
s = s.replace(header, header + row, 1)
answers = R / 'docs/spec/readme-answers.md'
answers_before = answers.read_bytes()
decision = '\n## 2026-11-10 - Reduce dependence on Claude while finishing Phases 5 and 6\n\nThe user said: «خفف اعتمادك على كلاودي شوي». Decision REDUCE-CLAUDE-LOAD-20261110: Codex/Root and his own helpers perform their Phase5/6 implementation, diagnosis, checks, integration and closure work instead of assigning additional Root work to Claude. Claude continues his existing actively claimed work; live coordination and disjoint ownership remain required, and any transferred work is preserved with exact source/evidence before takeover. The one final train, full phase acceptance and STOP98 handoff requirements remain unchanged.\n'
assert 'REDUCE-CLAUDE-LOAD-20261110' not in answers_before.decode('utf-8')
assert hf.read_bytes() == before and answers.read_bytes() == answers_before
hf.write_bytes(s.encode('utf-8'))
answers.write_bytes(answers_before + decision.encode('utf-8'))
for cwd, message in [(R, 'Record reduced Claude load and claim measured checked-copy leaf'), (W, 'Claim strict terminal copy source before baseline and edits')]:
    if cwd == W:
        (W / 'docs/HANDOFF.md').write_bytes(hf.read_bytes())
        (W / 'docs/spec/readme-answers.md').write_bytes(answers.read_bytes())
    files = ['docs/HANDOFF.md', 'docs/spec/readme-answers.md']
    for command in (['add', '--', *files], ['commit', '-m', message], ['push', '-u', 'origin', 'HEAD']):
        subprocess.run(['git', '-c', 'core.fsmonitor=false', *command], cwd=cwd, check=True)
print('ROOT_OWN_COPY_LEASE_AND_REDUCED_CLAUDE_DEPENDENCE_PUBLISHED')
