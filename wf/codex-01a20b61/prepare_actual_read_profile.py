"""Bind one Clock composition delta, keeping all incident code and native program held."""
import argparse
import ast
import hashlib
import json
from pathlib import Path
import subprocess

C=Path('C:/Users/NSDAA/CRYPTO')
R=C/'.claude/worktrees/p6-version-01a20b61'
H='b9f4383aabb7d1e8dd11b2e149edb893a3632bf4'
O=C/'.cache/integration/p6-cli-disposition-adoption-01a20b61/readonly-development-profile-v1'
def git(*args):return subprocess.check_output(['git','-C',str(R),*args])
def proof():
    if git('rev-parse','HEAD').decode().strip()!=H:
        raise RuntimeError('Source moved')
    name='scripts/linux_gate.py'
    before=git('show',H+':'+name)
    after=(R/name).read_bytes().replace(b'\r\n',b'\n')
    def held(raw):
        tree=ast.parse(raw)
        tree.body=[n for n in tree.body if not (isinstance(n,ast.FunctionDef) and n.name=='source_clock') and not (isinstance(n,ast.Expr) and isinstance(n.value,ast.Constant) and isinstance(n.value.value,str))]
        return ast.dump(tree,include_attributes=False)
    if held(before)!=held(after):
        raise RuntimeError('Executable AST changed outside original source_clock composition')
    helper=(R/'scripts/linux_cli_incident_retire.py').read_bytes().replace(b'\r\n',b'\n')
    if hashlib.sha256(helper).hexdigest()!='72f14ef8d78515c004adccf66977c97ca4754ee09f553a6261d841564e9def5b':
        raise RuntimeError('Original helper changed')
    native=next(ast.literal_eval(n.value) for n in ast.parse(helper).body if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='_NATIVE' for t in n.targets))
    if hashlib.sha256(native.encode()).hexdigest()!='5053bb040b0557e1dd5036fa86471a6a1b1f3ef6938c069f9a3be2fb1164150d':
        raise RuntimeError('Original native program changed')
    allowed={'scripts/linux_gate.py','docs/HANDOFF.md','docs/spec/lessons.md','docs/spec/mistakes-ledger.md'}
    if not set(git('diff','--name-only','HEAD').decode().splitlines())<=allowed:
        raise RuntimeError('Changed paths outside source1 ownership')
    return {'base':H,'gate_before_sha256':hashlib.sha256(before).hexdigest(),'gate_after_sha256':hashlib.sha256(after).hexdigest(),'only_executable_delta':'source_clock existing central Clock dependency composition','helper_sha256':'72f14ef8d78515c004adccf66977c97ca4754ee09f553a6261d841564e9def5b','native_program_sha256':'5053bb040b0557e1dd5036fa86471a6a1b1f3ef6938c069f9a3be2fb1164150d','all_other_gate_AST_held':True,'new_clock_provider_or_raw_clock_calls':False,'policy_43acd_or_consumer_input_changed':False,'static_observation':'Ruff/format/normal strictMypy1 GREEN tool chunk94c2b0','Windows_product_tests_or_runtime':False,'qualification_or_native_acceptance':False}
def prepare():
    if O.exists():raise RuntimeError('Preserve existing delivery')
    result=proof()
    for rel,title,body in [
      ('docs/HANDOFF.md','P6-ACTUAL-READONLY-CLOCK-PROFILE-20261124','- **P6-ACTUAL-READONLY-CLOCK-PROFILE-20261124 / TO P7:** actual oneGate source_clock composition repair fromb9 keeps helper72f/native5053/47controls/tool43acd byte-identical. Windows with missingPydantic temporarily reads existing commonGitRoot/.venv/Lib/site-packages via ordinary sys.path lookup (no .pth processing), prevents bytecode writes and restores owned profile. Original selectedsource SystemClock remains sole clock; selected C314 transport identity unchanged. Publicdevdeps compatibility GREEN, source1 Ruff/format/strictMypy1GREEN; sourceguard at readonly-development-profile-v1. Sameprivilegedactualreview/soleP7officialaffectedB/requiredA/freshcensus stillrequired; noRootBduplicate/SSH/ACK/retire/test2release. RawNativeUTCproposal staysCACHE OPEN clockrule, globalinstallrefusal preserved.\n\n'),
      ('docs/spec/lessons.md','Read-only dependency composition for Windows metadata','\n- Read-only dependency composition for Windows metadata (2026-11-24): when the existing transport interpreter has required agent access, compose the original central Clock from already existing public development dependencies using ordinary temporary path lookup, with .pth and bytecode writes disabled. Resolve the shared repository from original Git metadata even for frozen linked worktrees, restore the owned profile, and keep original native control/monotonic deadlines unchanged. Do not relocate a raw clock call into embedded code to evade the one-clock boundary.\n'),
      ('docs/spec/mistakes-ledger.md','## 2026-11-24: compose existing Clock dependencies read-only','\n\n## 2026-11-24: compose existing Clock dependencies read-only\n\nP7 measured venv Low-integrity SSH-agent pipe failure and plain C314 missingPydantic. Root hash-pinned global dependency route was refused at first protected directory; no retry/ACL/integrity change. Actual C314 -I -B ordinary read of the existing five public venv packages succeeds (Pydantic2.13.5/core2.46.5), without .pth processing or product imports. The bounded Gate source_clock repair composes that original Clock through temporary read-only public dependency lookup, preserves helper72f/native5053/47controls and all other Gate AST. Raw native time_ns proposal was independently OPEN for clock-boundary mismatch, not adopted. Sourceguard readonly-development-profile-v1 records static1 GREEN; actualsource review/official affected Linux and real metadata transport remain required before acceptance.\n'),
    ]:
        path=R/rel;raw=path.read_bytes();text=raw.decode('utf-8')
        if title in text:raise RuntimeError('Preserve existing coordination')
        if rel=='docs/HANDOFF.md':
            anchor='# HANDOFF: current work'
            if text.count(anchor)!=1:raise RuntimeError('Unexpected HANDOFF anchor')
            text=text.replace(anchor,body+anchor,1)
        else:text+=body
        if path.read_bytes()!=raw:raise RuntimeError('Concurrent document writer')
        path.write_bytes(text.encode('utf-8'))
    O.mkdir(parents=True)
    (O/'SOURCE-GUARD.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(result))
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--repo');p.add_argument('--head');a=p.parse_args()
    if a.repo:
        if Path(a.repo).resolve()!=R.resolve() or a.head!=H:raise RuntimeError('Wrong preflight source')
        current=proof();saved=json.loads((O/'SOURCE-GUARD.json').read_bytes())
        if current!=saved:raise RuntimeError('Actual source/proof changed')
        print('Exact source1 preflight GREEN')
    else:prepare()
