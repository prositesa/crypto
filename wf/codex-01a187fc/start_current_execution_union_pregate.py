from pathlib import Path
import datetime
import hashlib
import json
import subprocess
import sys

R = Path('C:/Users/NSDAA/CRYPTO')
O = R / '.cache/p6-full-closure/native-execution-prerequisites-20261107/execution-timing-producer-v1'
F = R / '.claude/worktrees/run-execution-union-9e32-pg'
head = '9e32dcce28a7eef003838b832022d6ba08f0e9a4'
union = json.loads((O / 'ROOT_CURRENT_TIMING_FUNDING_UNION.json').read_text(encoding='utf-8'))
assert union['head'] == head and not F.exists()
tool = R / '_wf/claude-85437152/pregate.py'
digest = '89cf17391b5eeea56fe4048ea70eb0e6573f6a5931ac1d6677b5d24cafa6da3b'
assert hashlib.sha256(tool.read_bytes()).hexdigest() == digest
subprocess.run(['git', '-c', 'core.fsmonitor=false', 'worktree', 'add', '--detach', str(F), head], cwd=R, check=True, stdout=subprocess.DEVNULL)
assert not subprocess.check_output(['git', '-c', 'core.fsmonitor=false', 'status', '--porcelain'], cwd=F)
script = """import ast,json,sys
from pathlib import Path
w=Path(sys.argv[1]).resolve(); sys.path.insert(0,str(w/'src'))
from trader.config import keys
assert Path(keys.__file__).resolve()==w/'src/trader/config/keys.py'
names=set()
for name in ('src/trader/sys/service/runtime_inputs.py','tests/unit/service/test_native_paper_order_records.py'):
    tree=ast.parse((w/name).read_text(encoding='utf-8'))
    for node in ast.walk(tree):
        if isinstance(node,ast.Call) and isinstance(node.func,ast.Name) and node.func.id in {'number','_registered_int'}:
            for arg in node.args:
                if isinstance(arg,ast.Constant) and isinstance(arg.value,str): names.add(arg.value)
registry=keys.default_registry()
for name in names: registry.resolve(name)
assert {'exec.recv_window_write_ms','exec.acceptance_margin_ms','exec.gate.write_timeout_ms'}<=names
assert 'time.max_uncertainty_ms' not in names
print(json.dumps({'grade':'HOST_LITERAL_CONFIGURATION_PREFLIGHT_ONLY','keys':sorted(names),'module_origin':str(Path(keys.__file__).resolve()),'no_tests_imported_or_native_started':True},indent=2))
"""
pre = subprocess.run([str(R / '.venv/Scripts/python.exe'), '-I', '-B', '-X', 'utf8', '-c', script, str(F)], cwd=R, capture_output=True, text=True, encoding='utf-8')
(O / 'ROOT_CURRENT_LITERAL_CONFIG_PREFLIGHT.log').write_text(pre.stdout + pre.stderr, encoding='utf-8')
print(pre.stdout + pre.stderr)
if pre.returncode:
    raise SystemExit(pre.returncode)
p = R / 'docs/HANDOFF.md'
before = p.read_bytes()
s = before.decode('utf-8')
stamp = datetime.datetime.now(datetime.UTC).strftime('%Y-%m-%d %H:%M UTC')
entry = f'ANSWER {stamp} TO CLAUDE/ROOT/UID/E11/RECON: Actual current execution union9e32dcce28a7eef003838b832022d6ba08f0e9a4 ordinaryf6c+5567 frozenCLEAN/pushed. Real parsed literalconfiguration consumers nowallresolve against SAMEsourceoriginalregistry beforetests/PG, no testmoduleimport/timekeyfallback; HOSTpreflightonly. Source4+tests4incoming actualscope preserved/inverses/evidence; rootconfigphysical5held. STARTONLY official89cf DEFAULTpregate from OWNdetachedfrozen run-execution-union-9e32-pg, no baseoverride, finalscope/source staticpending. Separatef6cwholeconfig actualdiagnostic runningunchanged; currentaffected H3/price inputs and actualfailedPRIMARY retry followpreflight, no normalREADY/native/fullphase claim. FULL20:50 nativecensusV2 message read; SHA97dc493c design sharedrunner20functions under Recon independentread-onlyreview, no sharedtoolSourcelease/ACKenforcement yet; existing RouteBpreparation continues, notblockedbythisreview.\n'
s = s.replace('## Now (current entries only)\n', '## Now (current entries only)\n\n' + entry, 1)
lines = s.splitlines()
for i,line in enumerate(lines):
    if line.startswith('| Native execution timing registration and owned clock cap |'):
        lines[i] = '| Native execution timing registration and owned clock cap | Root01a187fc / win-naji; codex/p5-execution-timing9e32 | Current ordinaryf6c+5567 sourceCLEAN/pushed, actualplanned keys+clockcap+priorH3/price suppliers. All literal consumed keys HOSTresolve/currentSourceorigin proven. OfficialDEFAULTPG runningOWN9e32; separatef6cwholeconfig nativeLinuxdiagnostic running. Currentaffected H3/price/firstPRIMARY UNRUN; fullphase/default/release OPEN. |'
s = '\n'.join(lines) + '\n'
assert p.read_bytes()==before
p.write_bytes(s.encode('utf-8'))
for command in (['add','--','docs/HANDOFF.md'],['commit','-m','Qualify current execution union before actual order retry'],['push','origin','main']):
    subprocess.run(['git','-c','core.fsmonitor=false',*command],cwd=R,check=True)
run=subprocess.run([sys.executable,'-I','-B','-X','utf8',str(tool),str(F)],cwd=R,capture_output=True,text=True,encoding='utf-8')
(O/'ROOT_CURRENT_DEFAULT_PG.log').write_text(run.stdout+run.stderr,encoding='utf-8')
assert hashlib.sha256(tool.read_bytes()).hexdigest()==digest
assert subprocess.check_output(['git','-c','core.fsmonitor=false','rev-parse','HEAD'],cwd=F).decode().strip()==head
assert not subprocess.check_output(['git','-c','core.fsmonitor=false','status','--porcelain'],cwd=F)
print((run.stdout+run.stderr)[-5000:])
raise SystemExit(run.returncode)
