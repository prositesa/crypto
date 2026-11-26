from __future__ import annotations
import ast, base64, copy, hashlib, io, json, lzma, shlex, tokenize
from pathlib import Path
from typing import Any

def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()

def dump(tree: ast.AST) -> str:
    return ast.dump(tree, include_attributes=False)

def render(tree: ast.Module) -> bytes:
    raw = ast.unparse(ast.fix_missing_locations(tree))
    offsets = [0]
    for line in raw.splitlines(keepends=True):
        offsets.append(offsets[-1] + len(line))
    edits = []
    for token in tokenize.generate_tokens(io.StringIO(raw).readline):
        if token.type == tokenize.STRING:
            value = ast.literal_eval(token.string)
            if isinstance(value, str) and len(value) > 512:
                delim = chr(39) * 3
                literal = delim + value.replace('\\', '\\\\').replace(delim, "\\'\\'\\'") + delim
                assert ast.literal_eval(literal) == value
                edits.append((offsets[token.start[0] - 1] + token.start[1], offsets[token.end[0] - 1] + token.end[1], literal))
    encoded = raw
    for left, right, literal in reversed(edits):
        encoded = encoded[:left] + literal + encoded[right:]
    assert dump(ast.parse(encoded)) == dump(ast.parse(raw))
    compile(encoded, '<STATIC-ONLY-NOT-EXECUTED>', 'exec')
    return encoded.encode('utf-8')

def measure(program: bytes) -> dict[str, object]:
    compressed = lzma.compress(program, format=lzma.FORMAT_XZ, preset=6)
    encoded = base64.b85encode(compressed).decode('ascii')
    assert lzma.decompress(base64.b85decode(encoded)) == program
    wrapper = 'import base64,lzma;exec(lzma.decompress(base64.b85decode(' + repr(encoded) + ')))'
    argv = ('exec', '/usr/local/bin/python3.14', '-I', '-S', '-B', '-c', wrapper)
    command = shlex.join(argv)
    assert shlex.split(command) == list(argv)
    return {'program_bytes': len(program), 'program_sha256': sha(program), 'xz_bytes': len(compressed), 'command_chars': len(command), 'fits_strict_lt32000': len(command) < 32000}

def compose(tree: ast.Module, sources: dict[str, str], witness: object) -> bytes:
    working = copy.deepcopy(tree)
    assign(working, 'SOURCES').value = ast.parse(repr(sources), mode='eval').body
    assign(working, 'witness').value = ast.parse('json.loads(' + repr(json.dumps(witness, sort_keys=True, separators=(',', ':'))) + ')', mode='eval').body
    return render(working)

def assign(tree: ast.Module, name: str) -> ast.Assign:
    return next((n for n in tree.body if isinstance(n, ast.Assign) and any((isinstance(t, ast.Name) and t.id == name for t in n.targets))))

def expected_projection(facts: dict[str, Any]) -> dict[str, Any]:
    expected = copy.deepcopy(facts)
    context = expected['same_call_target_verifier']
    assert context['before'] == context['after']
    assert expected['observer_ancestry_before'] == expected['observer_ancestry_after']
    rows = [r['process'] for r in context['after'] if r['state'] == 'OBSERVED']
    for item in expected['observer_ancestry_before']['processes']:
        row = {key: item[key] for key in ('pid', 'ppid', 'pgid', 'session', 'start_ticks')}
        row.update(uid=item['credentials']['Uid'], gid=item['credentials']['Gid'])
        rows.append(row)
    rows = list({json.dumps(row, sort_keys=True): row for row in rows if row['start_ticks'] >= 38003325}.values())
    expected['verified_owned_readonly_invocation'] = {'purpose': expected['purpose'], 'effects': False, 'source_head': expected['source_head'], 'tool_head': '53273bd3d0af12ccabe84f97cc61ba5d7d422948', 'boot_id': expected['native_boot_id'], 'namespaces': expected['native_namespaces'], 'ancestry': rows}
    return expected

def birth_records(expected: dict[str, Any]) -> dict[str, Any]:
    return {record['public']['path']: record['public']['identity'] for name, record in expected['public_records'].items() if name.startswith(('native-default-prefix-', 'trade-portal-prefix-'))}

BASE = Path('C:/Users/NSDAA/CRYPTO/.cache/integration/p6-critical-executor-01a20b61/v1')
NEW = Path(__file__).resolve().parent
OLD_HOST = BASE / 'bbf8-partial-public-static-r2/cleanup_bbf8_partial_public_r2_candidate.py'
OLD_PROGRAM = BASE / 'bbf8-partial-public-static-r2/prospective-r2-output/native-program.py.txt'
OLD_FACTS = BASE / 'bbf8-after-prefix-deadline-read-r1/observation/public-facts.json'
FACTS = BASE / 'bbf8-after-prefix-deadline-read-r2/observation/public-facts.json'
W = FACTS.parent / 'same-call-target-witness.json'
NEW_FACTS_SHA = 'fe9646483aebc755a2e86cdae1025a4d8cf40a5fd001bc4123e066c59e15b390'


def main() -> None:
    assert sha(OLD_HOST.read_bytes())=='7cf85f9da8b7b1da1e284f1c0659610bbf87ff5c4ff335a4942513bf15c27119'
    assert sha(OLD_FACTS.read_bytes())=='7505e1c3aa69342c8fd05d89dbcf68e8be7b193e10c929a1a4204f403727380d'
    assert sha(FACTS.read_bytes())==NEW_FACTS_SHA
    runner=NEW/'native_run_partial.py'
    assert sha(runner.read_bytes())=='86da7dad96e66171f443b806cf6b502c055c509b1da45daae8552837e0d108cd'
    replacements={'bbf8-after-prefix-deadline-read-r1/observation/public-facts.json':'bbf8-after-prefix-deadline-read-r2/observation/public-facts.json','7505e1c3aa69342c8fd05d89dbcf68e8be7b193e10c929a1a4204f403727380d':NEW_FACTS_SHA,'prospective-r2-output':'prospective-r3-output','DISPOSE-P6-CORE-PORTAL-02C0-BBF8-PUBLIC-R2-20261126':'DISPOSE-P6-CORE-PORTAL-02C0-BBF8-PUBLIC-R3-20261126'}
    old=OLD_HOST.read_text(encoding='utf-8');text=old
    for before,after in replacements.items():
        assert before in text
        text=text.replace(before,after)
    inverse=text
    for before,after in reversed(list(replacements.items())):inverse=inverse.replace(after,before)
    assert inverse==old
    assert dump(ast.parse(inverse))==dump(ast.parse(old))
    candidate=NEW/'cleanup_bbf8_partial_public_r3_candidate.py'
    candidate.write_text(text,encoding='utf-8',newline='\n');compile(text,str(candidate),'exec')
    old_facts=json.loads(OLD_FACTS.read_bytes());facts=json.loads(FACTS.read_bytes())
    for field in ('source_head','run','dev','ino','native_boot_id','native_namespaces','original_pid_at_read','unobserved_processes_at_read'):
        assert facts[field]==old_facts[field],field
    assert birth_records(facts)==birth_records(old_facts) and len(birth_records(facts))==15
    assert facts['public_records']['data_before']['public']==old_facts['public_records']['data_before']['public']
    assert facts['public_records']['owner']['public']==old_facts['public_records']['owner']['public']
    assert {p:r['state'] for p,r in facts['fixed_prefix_metadata_only'].items()}=={p:r['state'] for p,r in old_facts['fixed_prefix_metadata_only'].items()}
    assert sum(r['state']=='ABSENT' for r in facts['fixed_prefix_metadata_only'].values())==13
    tree=ast.parse(OLD_PROGRAM.read_bytes());sources=ast.literal_eval(assign(tree,'SOURCES').value)
    previous_expected=assign(tree,'expected').value
    assert isinstance(previous_expected,ast.Call)
    previous=json.loads(ast.literal_eval(previous_expected.args[0]));assert previous['source_head']==facts['source_head'] and birth_records(previous)==birth_records(facts)
    expected=expected_projection(facts)
    assign(tree,'expected').value=ast.parse('json.loads('+repr(json.dumps(expected,sort_keys=True,separators=(',',':')))+')',mode='eval').body
    witness=json.loads(W.read_bytes())
    metrics={name:measure(compose(tree,sources,value)) for name,value in [('template',None),('historical_W',witness)]}
    assert all(row['fits_strict_lt32000'] for row in metrics.values())
    proof={'status':'FROZEN_SAFE_LOCAL_R3_CONTEXT_ONLY_NO_EXECUTION_AUTHORITY','candidate':str(candidate),'candidate_sha256':sha(candidate.read_bytes()),'old_host_sha256':sha(OLD_HOST.read_bytes()),'old_program_path':str(OLD_PROGRAM),'old_program_sha256':sha(OLD_PROGRAM.read_bytes()),'facts_path':str(FACTS),'facts_sha256':NEW_FACTS_SHA,'historical_W_sha256':sha(W.read_bytes()),'runner_sha256':sha(runner.read_bytes()),'resource_sha256':'091f873b04db47be02f0ba252a4f4bc3bb6f674f6ac777f3d3a5d255fce4de73','whole_host_byte_and_AST_inverse_exact':True,'allowed_changes_only':replacements,'all7_SOURCE_modules_byteexact_to_previous_executed_R2':{key:sha(value.encode()) for key,value in sources.items()},'same_case_boot_namespace_original15births_owner_legacy4_verified':True,'only13observedABSENT_plus2PRESENT_no_subtraction':True,'metrics':metrics,'SOURCE':'C:/Users/NSDAA/CRYPTO/.cache/integration/frozen/DIAG-P6-CORE-PORTAL-02C0-TEST-20261126','Tool':'53273bd3d0af12ccabe84f97cc61ba5d7d422948','original_resource30_namespace2_codec_docminifier_and_lt32000_guards_unchanged':True,'actual_fresh_runtime_W_must_still_pass':True,'old_host_or_generated_program_executed':False,'target_network_sync_tests_or_resource_actions':False,'writer_stopped':True}
    (NEW/'FINAL.json').write_text(json.dumps(proof,indent=2)+'\n',encoding='utf-8')
    print(json.dumps({'candidate':str(candidate),'host_sha256':proof['candidate_sha256'],'metrics':metrics,'FINAL_sha256':sha((NEW/'FINAL.json').read_bytes()),'historical_W_sha256':proof['historical_W_sha256']}))


if __name__=='__main__':
    main()