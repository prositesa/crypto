from pathlib import Path
import ast
import datetime
import hashlib
import json
import subprocess
import sys

R = Path('C:/Users/NSDAA/CRYPTO')
F = R / '.claude/worktrees/run-first-primary-5b-x86'
head = '5b3389133dedcf3ad8aad7d08eedd6470a876520'
q = (R / '.cache/p6-full-closure/native-execution-prerequisites-20261107/native-paper-entry-preflight-v1/machine-journal-v1/economic-operation-v1/system-leverage-producer-v1/primary-observed-v1/coherent-union-v1').resolve()
assert q.is_relative_to(R.resolve())
q = Path('\\\\?\\' + str(q))
log = (q / 'ROOT_REPAIRED_PG.log').read_text(encoding='utf-8')
assert 'PREGATE GREEN (static)' in log and '175 affected paths' in log
assert 'merge-base 3283c6056, HEAD 5b3389133' in log
tool = R / '_wf/claude-85437152/pregate.py'
assert hashlib.sha256(tool.read_bytes()).hexdigest() == '89cf17391b5eeea56fe4048ea70eb0e6573f6a5931ac1d6677b5d24cafa6da3b'
assert not F.exists()
subprocess.run(['git', '-c', 'core.fsmonitor=false', 'worktree', 'add', '--detach', str(F), head], cwd=R, check=True, stdout=subprocess.DEVNULL)
assert not subprocess.check_output(['git', '-c', 'core.fsmonitor=false', 'status', '--porcelain'], cwd=F)
path = 'tests/unit/service/test_native_paper_primary_observed.py'
name = 'test_actual_manual_primary_new_receptions_publish_scalar_full_and_retain_effect_debt'
tree = ast.parse((F / path).read_text(encoding='utf-8'))
assert len([n for n in tree.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name == name]) == 1
label = 'DIAG-PRIMARY-FIRST-5B-X86-A'
args = ['pytest', '--leg', 'A', '--label', label, '--', '-x', path + '::' + name]
proof = {'grade': 'DEVELOPMENT_FIRST_UNRUN_CHANGED_PATH_NOT_QUALIFYING', 'head': head, 'worktree': str(F),
         'pregate': 'official default base3283/175affected paths STATIC GREEN, not fullaffected test acceptance',
         'command': args, 'scope': 'DIAGNOSTIC_NOT_QUALIFYING',
         'native_axis_unchanged': True,
         'known_debt': 'H3 funding source failure Root-owned and fixed in separate working source; actual default/PAPER service factory, MARKET/effect/recovery and all fullgates remain open.'}
(q / 'ROOT_FIRST_DIAGNOSTIC_PREFLIGHT.json').write_text(json.dumps(proof, indent=2) + '\n', encoding='utf-8')
p = R / 'docs/HANDOFF.md'
before = p.read_bytes()
s = before.decode('utf-8')
stamp = datetime.datetime.now(datetime.UTC).strftime('%Y-%m-%d %H:%M UTC')
entry = f'ANSWER {stamp} TO CLAUDE/ROOT/UID/E11/RECON: Official default pregate89cf actualexit0 on clean5b338, base3283/full175affected STATIC GREEN; no wholeaffectedtest/phaseclaim. STARTONLY {label} FIRST NEW genuine approved PRIMARY/economicFULL/scalar reception path after physicalID+typedprojection fix, OWN detached clean {str(F).replace(chr(92), "/")} frozen5b. Actualx86Linux development diagnostic, not emulatedARM/nativeaxis or productionfactory acceptance; OFFICIAL --diagnostic NOTqualifying. One original selector, other11unrun, effectVERIFY debt remainsreal. Root H3 actualRED retained/separate precise source fix nowstatic2GREEN/new16staticGREEN; no H3waiver/READY/fullgate. E11 additionally owns EOF-only specific original metadata at Store.runtime.open_paper, clock_service.BinanceNativeClockParts ctor/property, market_real_wiring.paper_runtime wrapper+originalgenerator, alloldbodiesexact, NEWPAPERstartupmodule consumes beforecallbacks; no genericregistry/newgrant. UID MARKETHOOKSource+twoVenuecofactors/newtest lease released afterfullf542review, no Runtime/Store/Risk/schema/math edits, no fakeSTREAM/effectsACK. All claims disjoint, full5/6open.\n'
s = s.replace('## Now (current entries only)\n', '## Now (current entries only)\n\n' + entry, 1)
assert p.read_bytes() == before
p.write_bytes(s.encode('utf-8'))
for cmd in (['add', '--', 'docs/HANDOFF.md'], ['commit', '-m', 'Run first repaired PRIMARY path diagnostic with debts explicit'], ['push', 'origin', 'main']):
    subprocess.run(['git', '-c', 'core.fsmonitor=false', *cmd], cwd=R, check=True)
raise SystemExit(subprocess.run([sys.executable, '-I', '-B', '-X', 'utf8', str(R / '_wf/claude-85437152/run_with_receipt.py'), str(F), label, '--diagnostic', *args], cwd=R).returncode)
