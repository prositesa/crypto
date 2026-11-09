from pathlib import Path
import ast
import hashlib
import json
import subprocess
import io
import tarfile

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/p5-entry-cost-frontier'
Q = R / '.cache/p6-full-closure/native-execution-prerequisites-20261107/entry-cost-v1'
base = 'e89678e0f69cefa8fdddb0b8262c5192ce64c50d'
test = 'tests/unit/risk/test_native_paper_entry_annotation_cost.py'
src = W / test
source = src.read_bytes()
tree = ast.parse(source.decode('utf-8'))
selector = 'test_native_entry_annotation_cost_diagnostic_only'
assert sum(isinstance(n, ast.FunctionDef) and n.name == selector for n in tree.body) == 1
assert not any(isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr == 'parametrize' for n in ast.walk(tree))
held = []
archive = subprocess.check_output(['git', 'archive', '--format=tar', base], cwd=W)
with tarfile.open(fileobj=io.BytesIO(archive), mode='r:') as pack:
    for member in pack:
        if not member.isfile() or member.name == 'docs/HANDOFF.md':
            continue
        original = pack.extractfile(member)
        assert original is not None
        assert original.read() == (W / member.name).read_bytes(), member.name
        held.append(member.name)
product = [p for p in held if p.startswith('src/')]
tests = [p for p in held if p.startswith('tests/')]
proof = {
    'status': 'SOURCE_ONLY_DIAGNOSTIC_FROZEN_NATIVE_UNRUN_NEVERMERGE',
    'base': base,
    'claim': 'f2f91dc6777fbbfea5fd4ff76cad19148d0fe4c6',
    'test': test,
    'test_sha256': hashlib.sha256(source).hexdigest(),
    'selector': f'{test}::{selector}',
    'all_existing_tracked_except_hf_byte_exact_base': len(held),
    'all_existing_product_byte_exact_base': len(product),
    'all_existing_test_files_byte_exact_base': len(tests),
    'existing_diagnostic_exact_sha256': hashlib.sha256((W / 'tests/unit/risk/test_native_paper_entry_cost_frontier.py').read_bytes()).hexdigest(),
    'financial_source_sha256': hashlib.sha256((W / 'src/trader_domain/paper_financial.py').read_bytes()).hexdigest(),
    'control_contract': {
        'actual_original_case': 'test_native_paper_entry_kernel.test_retained_entry_reuses_original_dispatch_math_without_new_risk_records() once; unchanged function and helpers',
        'fixed_original_codes': ['original_case', 'paper_financial._codec_schema_adapter', 'paper_financial.encode_financial', 'paper_financial.decode_financial', 'NativePaperSource._original_bytes', 'NativePaperSourceV2._original_bytes'],
        'metadata': 'Only exact original schema Code frame annotation local, classified by identity against fixed defining60 census. First duplicate identity index; UNKNOWN is its own bucket. Only integers/timestamps/fixed Codes stored, no call annotation/value/frame/owner retained.',
        'limits': 'LOCAL START/RETURN only; 30s at next checkpoint, event100000/depth512; perthread code stack, return mismatch stops UNKNOWN rather than matching later events; only completed inclusive/exclusive aggregates; nested times overlap',
        'cleanup': 'Original tool inventory, no global events, all masks/callbacks removed and tool released unconditionally; exact original non-cut exception receives bounded note then bare raise; intentional diagnostic cut is always pytest.fail afterward',
        'native_boundary': 'HOST3.14.6 metadata timing does not qualify Native3.14.8, throughput, financial/ENTRY/ACTIVE or any original test pass'
    },
    'static_results': {
        'ruff_format': '1 file left unchanged',
        'ruff_check': 'All checks passed after removing one unused SLF001 noqa; original preparation RED retained here',
        'mypy_strict': 'Success: no issues found in1 sourcefile; explicit MYPYPATH points to this exact W/src',
        'selectors_and_reserved_param_ast': 'PASS; one literal test selector/no parametrization',
        'preparation_failure': 'Initial ruff unused-noqa at new line81 only; removed inactive suppression, no function AST, payload, timing or assertion change'
    },
    'next': 'Commit/push coherent source+HF, CURRENT defaultPG once on clean frozen head, parent ONE source review then Root-only official failed-original-case diagnostic; no product code lease or optimization implemented'
}
p = Q / 'ANNOTATION_SOURCE_PROOF_E11.json'
p.write_text(json.dumps(proof, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
sha = hashlib.sha256(p.read_bytes()).hexdigest()
hf = W / 'docs/HANDOFF.md'
before = hf.read_bytes()
lines = before.decode('utf-8').splitlines()
for i, line in enumerate(lines):
    if line.startswith('E11 / e11_takeover / win-naji CURRENT ANNOTATION_COST_DIAGNOSTIC '):
        lines[i] = ('E11 / e11_takeover / win-naji CURRENT ANNOTATION_COST_DIAGNOSTIC SOURCE_FROZEN/NATIVE_UNRUN. '
                    f'Claimf2f91 beforecode; NEWwhole test only/proof{sha[:8]}/test{proof["test_sha256"][:8]}. '
                    f'ALLoldtrackedexceptHF{len(held)} byteexacte896 inclproduct{len(product)}/oldtests{len(tests)}/originalcase+oldcostobserver unchanged. '
                    'SixfixedoriginalCodes LOCAL START/RETURN; onlyschema annotation local->first60censusordinal/UNKNOWN; aggregatecompleted counts/inclusive times/perthreadmatches, no value/frame/owner retention/typeadapter replacement/highfreqdefinition events. '
                    'Originalsubject calledONCE;30s checkpoint/100kcap/512depth/mismatchUNKNOWN/alwaysintentionalRED; tool masks+callbacks+inventory retiredunconditionally. '
                    'Ruff/format/strictmypy1+ASTselectorsGREEN; initialunused-noqaRED correctedwithoutlogicdelta; olde896actual100k boundedRED preserved. '
                    'Existing60observerrules reused/no newdefectclass. CurrentdefaultPG+RootONEreview/native diagnosticNEXT; no productperformance/ENTRY/ACTIVE/default/whole5-6 claim, NEVERMERGE.')
    elif line.startswith('| Native PAPER ENTRY bounded cost diagnostic |'):
        lines[i] = ('| Native PAPER ENTRY bounded cost diagnostic | Root coordination / E11 annotation observer / win-naji / NEVERMERGE | '
                    f'CURRENT SOURCE_FROZEN proof{sha[:8]}, newwhole annotation observer only; alloldproduct/testexacte896. '
                    '60ordinals+UNKNOWN/fixed6LOCALCodes/30scheckpoint/100kcap/no callDATA; staticsGREEN, currentPG/review/nativeUNRUN; olde896boundedRED retained. |')
text = '\n'.join(lines) + '\n'
assert hf.read_bytes() == before
hf.write_text(text, encoding='utf-8', newline='\n')
print(p)
print(sha)
print(proof['test_sha256'])
