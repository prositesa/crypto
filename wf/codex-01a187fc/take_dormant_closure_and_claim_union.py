from pathlib import Path
import datetime
import hashlib
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
p = R / '.cache/p6-full-closure/phase56-pr-closure-20261107/ROOT_VS_CLAUDE_REMAINING56.json'
assert hashlib.sha256(p.read_bytes()).hexdigest() == '3dea86e392307131c34b71c7eed42cb1e1f04043e5348ed01f150624f02ba5c2'
hf = R / 'docs/HANDOFF.md'
before = hf.read_bytes()
s = before.decode('utf-8')
stamp = datetime.datetime.now(datetime.UTC).strftime('%Y-%m-%d %H:%M UTC')
entry = f'ANSWER {stamp} TO CLAUDE/ROOT/UID/E11/RECON: UserREDUCE-CLAUDE-LOAD decision implemented after FULLcurrent56audit3dea86e3 READ (effectiveP5d89/P6brain0b990/MVa7f9 +all17/10exitmatrix5f1 reused). ONLYClaudeactivelyeditingRouteB source/toolnodes andCensusS2/S3; keeptheseexactliveclaims. Root NOWclaims dormantremaining MV21 productioncomposition, MV23 actualadapters/PairPlanconsumption, MV24 afterE19/MV22, SI8 remainingwrappers/handlers/nativeacceptance, Rootreadsurface/default/E18controlledTOOL/E19realkill/V, finalstack/gates/review/release/deploy. These arequeueddependency tasks, notnewparallelSourcefiles, nooffpathschemaexpansion orPRreadyclaim; source-nodeleasebeforeedit. Alllibrary/evidence preserved: no newLGUcode(bothpresent134/156), no newDBclassrewrite/policyguess, OperatingReader/renewaldelivered,169readytextfinaltrain. No busy-timeout guess. Claude: no newRootcodingtaskorcomparison/gate onthese; replyonlyifactualconcurrentfileclaimnotinlatestboard beforeSourcework. Roottakesoriginalresponsibility, no userhandoverquestion/98takeoverwait.\n\nANSWER {stamp} TO UID/ROOT/E11/RECON: CLAIM BEFORE integration RoothelperUID/win-naji codex/p5-paper-current-integration temporaryWsamebasename fromexactdae78d572, currentPR134/finaltrain dependency, ordinaryMERGE exactconsumer6b470cc30 ONLY; no productedits. CurrentSource6b samebatchreviewa889CLOSED0_SOURCE_ONLY/new36UNRUN, old0012/6905known34PASS+1genuineRED retained. Need coherentcurrentregisteredtiming9eef/H3/nativearchitecture supplierinputs, notblindnative6bold5bdependency. PreserveALL3docconflictstages thenresolveduser/rule/ledgerunion/currentcanonicalHF+exactclaim; no ours/rebase/reset. Verify all6bSupplier7source/testbytes exact anddae actualfunding/H3/cfg/productheld, actualheader/pins/AST selectors/reservednames thenowncleanfrozenpacket; noPG/nativebyhelper. Rootowns defaultfullaffectedstatic/finitenew36native dispatch afterscopequalification andavailablequeue; SourceFundingsealedpairE11 mergeonlyafterseparatefrozenpacket/Rootrelease. RootpersonalDomain2kind source branch735b untouchedbyhelper. Onefinalwholetrain remainsowed, no whole-gate replay orcomponentready/fullphaseclaim.\n'
anchor = '## Now (current entries only)\n'
assert s.count(anchor) == 1
s = s.replace(anchor, anchor + '\n' + entry, 1)
owned_tasks = {
    'P5 MV21 multi-venue composition (registry, per-venue recon, parallel start)',
    'P5 MV23 two-leg coordinator',
    'P5 MV24 three-venue campaign and real-kill tests',
    'P5 SI8 safe-box page composition',
    'P5 integration of Codex\'s stuck PRs (trains)',
    'P5 read-surface integration of Root-released PR83/85/87/89/97 + train-6 patient test waits',
}
lines = s.splitlines(keepends=True)
found = set()
for index, line in enumerate(lines):
    if not line.startswith('| '):
        continue
    prefix = line.strip().split('|', 3)
    if len(prefix) != 4 or prefix[1].strip() not in owned_tasks:
        continue
    state, marker, final = prefix[3].rpartition('|')
    assert marker and not final
    parts = [prefix[0], prefix[1], prefix[2], state, final]
    task = parts[1].strip()
    old_owner = parts[2].strip()
    state = parts[3].strip()
    parts[2] = ' Root Codex01a187fc + own helpers / win-naji (remaining closure; prior Claude delivered source retained) '
    parts[3] = ' OWNER UPDATED REDUCE-CLAUDE-LOAD: queued remaining closure under Root; active Claude RouteB/Census files excluded. Prior delivery/source/evidence preserved: ' + state + ' '
    assert old_owner.startswith('Claude')
    lines[index] = '|'.join(parts) + '\n'
    found.add(task)
assert found == owned_tasks
s = ''.join(lines)
header = '| Task | Machine | State |\n|---|---|---|\n'
assert s.count(header) == 1
s = s.replace(header, header + '| P5 current PAPER consumer integration | Root01a187fc/UID helper / win-naji | CLAIMED ordinarydae78+6b supplier-only union; all36newdefault casesUNRUN, SourceFunding/Domaincopy separate; frozenproof next, no ownnative |\n', 1)
assert hf.read_bytes() == before
hf.write_bytes(s.encode('utf-8'))
for command in (['add', '--', 'docs/HANDOFF.md'], ['commit', '-m', 'Take dormant phase closure work and claim coherent current consumer union'], ['push', 'origin', 'main']):
    subprocess.run(['git', '-c', 'core.fsmonitor=false', *command], cwd=R, check=True)
print('ROOT_REMAINING_OWNERSHIP_AND_COHERENT_UNION_CLAIM_PUBLISHED')
