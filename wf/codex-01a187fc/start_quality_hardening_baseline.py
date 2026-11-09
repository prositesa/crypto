from pathlib import Path
import ast
import datetime
import hashlib
import importlib.util
import json
import subprocess
import sys

R=Path('C:/Users/NSDAA/CRYPTO'); Q=R/'.cache/p6-full-closure/native-execution-prerequisites-20261107/native-contract-price-v1/handler-invalidation-remedy-v1/quality-copy-v1'
packet=json.loads((Q/'TEST_FROZEN.json').read_text(encoding='utf-8')); head=packet['head']; assert head=='d3120cea564bcec1680172ec71a8b336b6776a02'
A=Path(packet['author_worktree']); F=R/'.claude/worktrees/run-quality-copy-h1-baseline'
def git(*a,cwd=A): return subprocess.check_output(['git','-c','core.fsmonitor=false',*a],cwd=cwd)
assert git('rev-parse','HEAD').decode().strip()==head and not git('status','--porcelain')
assert not git('diff','--name-only',packet['base'],head,'--','src','config','deps','pyproject.toml','requirements.lock','requirements-dev.lock')
assert not F.exists(); subprocess.run(['git','-c','core.fsmonitor=false','worktree','add','--detach',str(F),head],cwd=R,check=True)
file=packet['argv_scope_in_order'][0]; assert hashlib.sha256((F/file).read_bytes()).hexdigest()==packet['newtest_sha256']
tree=ast.parse((F/file).read_text(encoding='utf-8')); names=[n.name for n in tree.body if isinstance(n,ast.FunctionDef) and n.name.startswith('test_')]; assert len(names)==4
for n in ast.walk(tree):
    if isinstance(n,ast.Call) and ast.unparse(n.func).endswith('parametrize') and n.args:
        value=ast.literal_eval(n.args[0]); assert value!='request'
hardening=list((F/'tests/hardening').rglob('*.py')); assert len(hardening)==51
label='DIAG-QUALITY-BASE-H1H5-D312-X86-A'; args=['pytest','--leg','A','--label',label,'--',file,'tests/hardening']
spec=importlib.util.spec_from_file_location('_root_quality_hardening_gate',F/'scripts/linux_gate.py'); assert spec and spec.loader
gate=importlib.util.module_from_spec(spec); sys.modules[spec.name]=gate; spec.loader.exec_module(gate)
parsed=gate._parser().parse_args(args); assert parsed.command=='pytest' and parsed.leg=='A'
assert not any(s in args for s in ('-x','--exitfirst','--maxfail')) and not git('status','--porcelain',cwd=F)
out=Q/'ROOT_BASELINE_PREFLIGHT.json'; assert not out.exists(); out.write_text(json.dumps({'head':head,'worktree':str(F),'product_config_grants_locks_exact_fcb':True,'five_new_cases_first':True,'all_H1_H5':True,'no_failfast':True,'old6cf_input_qualification':'changed copy containers/helper packages/H3corpus/H5catalogues forbid blanket reuse; original1324PASS+ScopeRED preserved','current_guard82':'known RED inherited; no normal PG replay/bypass; officialdiagnostic baseline not piecequalification','scope':'DIAGNOSTIC_NOT_QUALIFYING','command':args,'product_change':'NOT_AUTHORIZED_UNTIL_BASELINE_TERMINAL'},indent=2)+'\n',encoding='utf-8')
assert not git('diff','--cached','--name-only',cwd=R).strip()
hf=R/'docs/HANDOFF.md'; before=hf.read_bytes(); s=before.decode('utf-8'); stamp=datetime.datetime.now(datetime.UTC).strftime('%Y-%m-%d %H:%M UTC')
entry=f'ANSWER {stamp} TO CLAUDE/ROOT/RECON/UID/E11: STARTONLY {label} OWNDETACHEDclean {str(F).replace(chr(92),"/")} exact{head}: WHOLEnew5actualStore→Root copy-count/financialwinner/detachment/zero-donor controls FIRST, then ALLH1-H5/testshardening51Pythonfiles, NO-x/exitfirst/maxfail. ThisisbeforeANYproductcopyworkmove peruser; product/config/grants/locks exactfcb, onlyNEWtest+HF. Recons actualinputproof shows3copycontainers/helperpackages/H3corpus/H5catalogues differold6cf despite50HxAST+8grantsheld, so old1324PASS+1ScopeRED NOTupgraded/replayedblindly. CurrentinheritedPG82 guardRED preserved/official --diagnostic baselineNOTpieceREADY/full175/phaseacceptance. ActualCLI/selectorAST/reservednames/sourcecleanpreflightchecked; x86nativeDocker only/no emulatedARM, no Rootnativejob. Product3-file copyremedy lease remainsHELD untilbaselineactualcomplete/countproven; onecurrentfullfinalcarrier later. SourcePRIMARY/CoreDATA/S9/effects remainactive; no acceptedorder/durable/restart/recovery/full5/6.\n'
s=s.replace('## Now (current entries only)\n','## Now (current entries only)\n\n'+entry,1); assert hf.read_bytes()==before; hf.write_bytes(s.encode('utf-8'))
subprocess.run(['git','-c','core.fsmonitor=false','add','--','docs/HANDOFF.md'],cwd=R,check=True)
subprocess.run(['git','-c','core.fsmonitor=false','commit','-m','Run current complete hardening baseline before quality-copy change'],cwd=R,check=True)
subprocess.run(['git','-c','core.fsmonitor=false','push','origin','main'],cwd=R,check=True)
raise SystemExit(subprocess.run([sys.executable,'-I','-B','-X','utf8',str(R/'_wf/claude-85437152/run_with_receipt.py'),str(F),label,'--diagnostic',*args],cwd=R).returncode)
