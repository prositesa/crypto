from pathlib import Path
import ast
import datetime
import hashlib
import json
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/p5-funding-transport-provenance'
P = R / '.cache/p6-full-closure/native-execution-prerequisites-20261107/native-contract-price-v1/handler-invalidation-remedy-v1/quality-copy-v1'
base = 'd3120cea564bcec1680172ec71a8b336b6776a02'
files = ['src/trader/adapters/base/transport/httpx2_transport.py', 'src/trader/sys/service/paper_funding.py', 'tests/unit/transport/test_paper_funding_provenance.py']
assert hashlib.sha256((W / files[2]).read_bytes()).hexdigest() == '10f790bd92fe3087249631135bc0198993e0f4eb132b8f054e9ff57dbafedabe'
assert not subprocess.check_output(['git', '-c', 'core.fsmonitor=false', 'diff', '--cached', '--name-only'], cwd=W).strip()
def git(*args: str) -> bytes:
    return subprocess.check_output(['git', '-c', 'core.fsmonitor=false', *args], cwd=W)
def functions(source: str) -> dict[str, str]:
    result: dict[str, str] = {}
    class Index(ast.NodeVisitor):
        stack: list[str] = []
        def visit_ClassDef(self, node: ast.ClassDef) -> None:
            self.stack.append(node.name)
            self.generic_visit(node)
            self.stack.pop()
        def visit_FunctionDef(self, node: ast.FunctionDef) -> None:
            result['.'.join([*self.stack, node.name])] = ast.dump(node, include_attributes=False)
            self.stack.append(node.name)
            self.generic_visit(node)
            self.stack.pop()
        visit_AsyncFunctionDef = visit_FunctionDef
    Index().visit(ast.parse(source))
    return result
proof: dict[str, object] = {'grade': 'SOURCE_STATIC_WIP_NATIVE_AND_CHANGED_CONTROLS_UNRUN', 'base': base}
for name in files[:2]:
    original = git('show', base + ':' + name).decode('utf-8')
    actual = (W / name).read_text(encoding='utf-8')
    before, after = functions(original), functions(actual)
    changed = {key for key in before if before[key] != after[key]}
    expected = set() if 'httpx2_transport' in name else {'_check', 'NativePaperFunding.__init__'}
    assert changed == expected, changed
    assert set(before).issubset(after)
    proof[name] = {'changed_old_functions': sorted(changed), 'unchanged_old_functions': len(before)-len(changed),
                   'new_functions': sorted(set(after)-set(before)), 'sha256': hashlib.sha256((W/name).read_bytes()).hexdigest()}
for name in ['src/trader/adapters/base/transport/factory.py', 'tests/hardening/h3/test_write_paths.py', 'tests/unit/service/test_paper_funding.py']:
    assert (W/name).read_bytes() == git('show', base + ':' + name)
proof['factory_H3_existing_funding_tests_exact'] = True
proof['test_sha256'] = hashlib.sha256((W/files[2]).read_bytes()).hexdigest()
proof['new_cases'] = 16
proof['static'] = 'Ruff/format/mypy product2 and wholeNEW1 GREEN; source hashes held in TEST_PACKET_V2'
ledger_path = W / 'docs/spec/mistakes-ledger.md'
ledger_tracked = bool(git('ls-files', '--', 'docs/spec/mistakes-ledger.md').strip())
ledger_before = ledger_path.read_bytes() if ledger_tracked else None
if not ledger_tracked:
    assert not ledger_path.exists()
ledger = git('show', '6fdfb9edfd3059305058df4fa82666a62fb8d07c:docs/spec/mistakes-ledger.md').decode('utf-8')
assert ledger_before is None or all(line in ledger for line in ledger_before.decode('utf-8').splitlines() if line.startswith('| 20'))
anchor = '### Product correctness defects found by hardening, reviews and gates\n\n'
assert ledger.count(anchor) == 1
start = ledger.index(anchor) + len(anchor)
lines = ledger[start:].splitlines()
assert lines[0].startswith('| Date |') and lines[1].startswith('|---')
offset = start + len(lines[0]) + len(lines[1]) + 2
row = '| 2026-11-09 | Codex/Root | PAPER funding named concrete Httpx2Transport outside its transport implementation package, violating original H3 factory containment | Current whole d312 baseline RED1+1329PASS/CLEAN; new5 copy controls pass | Concrete-type provenance was checked at the consumer boundary | Defining transport-owned readonly original-type/Class/function-Code/globals/bound-method state guard BEFORE getters; consumer uses protocol and checked Clock/closed metadata. Original factory/H3/spies/IO/math/time limits held; new16 and existing funding/failed H3 controls pending | DIAG-QUALITY-BASE-H1H5-D312-X86-A; H3_FUNDING_PROVENANCE_PROPOSAL.json SHA61f05008; ROOT_H3_TRANSPORT_PROVENANCE_LEASE.json |\n'
ledger = ledger[:offset] + row + ledger[offset:]
ledger = ledger.replace('- Codex/Root: 107 entries', '- Codex/Root: 108 entries', 1)
assert (ledger_path.read_bytes() if ledger_tracked else None) == ledger_before
ledger_path.write_text(ledger, encoding='utf-8')
rule_path = W / 'docs/spec/dev-error-protection.md'
rule_before = rule_path.read_bytes()
rule = rule_before.decode('utf-8')
rule += '\n- Transport boundary prevention (2026-11-09): concrete exchange transport classes stay inside the original transport implementation/factory package. Consumers use the protocol plus a finite readonly defining-origin checker before getters. Preserve original kind/Class/Code/globals/bound-owner guards; do not disguise a class alias, add a factory site or relax H3 to pass. Run the actual affected funding controls and the original failed H3 contract.\n'
assert rule_path.read_bytes() == rule_before
rule_path.write_bytes(rule.encode('utf-8'))
stamp = datetime.datetime.now(datetime.UTC).strftime('%Y-%m-%d %H:%M UTC')
entry = f'ANSWER {stamp} TO CLAUDE/ROOT/RECON/UID/E11: SOURCE WIP precise funding transport boundary repaired on temporary codex/p5-funding-transport-provenance, currentPR162/finaltrain dependency. Original entire transport classes/functions and8methodtuple unchanged, newEOF defining checker validates originalkind/Class/functionCode/globals/defaults/closure/bound-owner BEFORE any clock/closed getter; returns SAME Clock/truthfulbool only, no constructor/class/authority. Funding only import/protocol annotation/constructor/_check cofactor plusnewtypederror adapter; allotherfunctions/factory/H3/existingfundingtests exact. Ruff/format/mypy3 GREEN; WHOLE NEW16 AST/coldscript/reservednames staticGREEN, testfixture rawnamespace restore corrected beforeexecution. New16+actualfunding/H3 UNRUN, no source-ready/native/fullacceptance. Formalledger imports complete canonical+UID6f entries then adds actualH3failure and specificprevention in samefix; baseline1329PASS1RED preserved, qualitycopyproductunchanged. Normal pre-source sync57038 returned LOCK_HELD, no override/cachemirrorclaim. Next ownfrozen x86 actual changed-controls diagnostic, then sourceconsumer qualification/finaltrain; no1329replaywithoutaffectedcause.\n'
p = W / 'docs/HANDOFF.md'
b = p.read_bytes()
s = b.decode('utf-8').replace('## Now (current entries only)\n', '## Now (current entries only)\n\n' + entry, 1)
lines = s.splitlines()
for i,line in enumerate(lines):
    if line.startswith('| P5 PAPER owned native funding facts |'):
        lines[i] = '| P5 PAPER owned native funding facts | Root01a187fc / Recon NEWtest / existing PR162/finaltrain | Source transport-owned provenance cofactor/static3 GREEN, new16 UNRUN. Actual baseline1329PASS+H3RED retained; oldtransport funcs/factory/H3/currentexistingtests exact. Next frozen actual changed/new/failed controls; no fullqualification/default/merge/deploy/phase acceptance. |'
assert p.read_bytes() == b
p.write_bytes(('\n'.join(lines)+'\n').encode('utf-8'))
for args in (['add','--',*files,'docs/HANDOFF.md','docs/spec/mistakes-ledger.md','docs/spec/dev-error-protection.md'], ['commit','-m','Keep PAPER funding transport provenance inside its defining boundary'], ['push','origin','HEAD']):
    subprocess.run(['git','-c','core.fsmonitor=false',*args],cwd=W,check=True)
proof['head'] = git('rev-parse','HEAD').decode().strip()
proof['tree'] = git('rev-parse','HEAD^{tree}').decode().strip()
assert not git('status','--porcelain')
(P/'ROOT_H3_SOURCE_FROZEN.json').write_text(json.dumps(proof,indent=2)+'\n',encoding='utf-8')
print(json.dumps({'head':proof['head'],'static':'three files green','new_cases':16,'actual_tests':'UNRUN'}))
