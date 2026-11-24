"""Compose exact ready CACHE patches; no product imports or tracked source writes."""
from pathlib import Path
from collections import Counter, defaultdict
import ast
import difflib
import hashlib
import json
import re
import subprocess

AREA = Path(__file__).resolve().parent
REPO = Path('C:/Users/NSDAA/CRYPTO')
HEAD = '10c663588a10c8424535e22e306e227dd985e49e'
CACHE = REPO/'.cache/integration'
HYG = CACHE/'p6-hyg-owner-repair-01a20b61/assembly-v1'
SUP = CACHE/'p6-hyg-owner-repair-01a20b61/receiver-lifetime-supplement-v1'
KEY = CACHE/'p6-protection-projection-dependency-01a20b61/v1'
EXIT = CACHE/'p6-exit-registration-01a20b61/v2-unicode-labels'
sha = lambda raw: hashlib.sha256(raw).hexdigest()
def write(name, value):
    p = AREA/name
    p.write_bytes((json.dumps(value, indent=2, sort_keys=True)+'\n').encode())
    return sha(p.read_bytes())
def git(*args):
    return subprocess.check_output(['git', *args], cwd=REPO)
def checked(path, digest):
    raw = path.read_bytes()
    assert sha(raw) == digest, (path, sha(raw), digest)
    return raw
def parse_patch(raw):
    lines = raw.decode('utf-8').splitlines(True)
    files = []
    i = 0
    while i < len(lines):
        if not lines[i].startswith('--- '):
            i += 1; continue
        old = lines[i][4:].strip(); i += 1
        assert lines[i].startswith('+++ ')
        new = lines[i][4:].strip(); i += 1
        path = (new if new != '/dev/null' else old)[2:]
        hunks = []
        while i < len(lines) and not lines[i].startswith(('diff --git ', '--- ')):
            line = lines[i]
            if not line.startswith('@@'):
                i += 1; continue
            match = re.match(r'@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@', line)
            assert match, line
            old_start, old_count, new_start, new_count = [int(value) if value is not None else 1 for value in match.groups()]
            i += 1
            left, right = [], []
            while i < len(lines) and not lines[i].startswith(('@@', 'diff --git ', '--- ')):
                token = lines[i]
                if token.startswith(' '): left.append(token[1:]); right.append(token[1:])
                elif token.startswith('-'): left.append(token[1:])
                elif token.startswith('+'): right.append(token[1:])
                elif token.startswith('\\ No newline at end of file'):
                    if left: left[-1] = left[-1].removesuffix('\n')
                    if right: right[-1] = right[-1].removesuffix('\n')
                else: raise AssertionError(('unexpected patch line', token))
                i += 1
            assert (len(left),len(right)) == (old_count,new_count), (path,len(left),old_count,len(right),new_count)
            hunks.append((old_start,new_start,left,right))
        files.append({'path':path, 'old_absent':old=='/dev/null', 'new_absent':new=='/dev/null', 'hunks':hunks})
    assert files
    return files
def apply_patch(state, raw, reverse=False):
    result = dict(state)
    moves = []
    for file in parse_patch(raw):
        path = file['path']
        absent_before = file['new_absent'] if reverse else file['old_absent']
        absent_after = file['old_absent'] if reverse else file['new_absent']
        before = result.get(path)
        assert (before is None) == absent_before, (path, reverse, absent_before)
        lines = [] if before is None else before.decode('utf-8').splitlines(True)
        offset = 0
        for old_start,new_start,left,right in file['hunks']:
            start, old_lines, new_lines = (new_start,right,left) if reverse else (old_start,left,right)
            expected = max(0,start-1)+offset
            if not old_lines:
                assert before is None and not lines and len(file['hunks']) == 1
                found = 0
            else:
                matches = [index for index in range(len(lines)-len(old_lines)+1) if lines[index:index+len(old_lines)] == old_lines]
                assert len(matches) == 1, (path, reverse, 'literal context matches',len(matches),start)
                found = matches[0]
            moves.append({'path':path,'reverse':reverse,'declared_start':start,'literal_context_start':found+1,'line_shift_from_declared':found-expected,'matching':'EXACT_UNIQUE_NO_FUZZ'})
            lines[found:found+len(old_lines)] = new_lines
            offset += len(new_lines)-len(old_lines)
        if absent_after:
            assert not lines, path
            result.pop(path, None)
        else:
            result[path] = ''.join(lines).encode('utf-8')
    return result, moves

AREA.mkdir(parents=True,exist_ok=True)
inputs = [
    ('HYG8', HYG/'root/HYG_SEVEN_OWNER_REPAIR.patch','1baa6471aa180ec034a63eac3a81506032d2c63a5f83c4bb93fb10e593961168'),
    ('receiver_lifetime3', SUP/'RECEIVER_LIFETIME_SUPPLEMENT.patch','db3f104abf42e82076aa39bdb4b2dd6078e26389df91bc508a7d6ceaf74ceb24'),
    ('native_key_projection2', KEY/'NATIVE_KEY_SHALLOW_PROJECTION.patch','b08bca43441562cc446220e84b34e1be293e9c315cc06506e699933199e24291'),
    ('phase6_exit_registration', EXIT/'phase6-registration.full-index.patch','7cb1cbbc506266575464fda6c576a9c3d7e93dadc4bca9a846b6917d8d746aa0'),
]
checked(HYG/'MANIFEST.json','cb6c95aae99abfcba0e9d964627b41dbdd7f50fe0dea03377adaaeb783a39e11')
checked(SUP/'MANIFEST.json','8c3e035ef7fbff75cf702698750b205e87b51e87fb8ef6fddb13783b8a5c16ec')
checked(EXIT/'DELIVERY.json','af4fc8119e3cb15bfb15e35e99e066af17ff14064f87c83fd9fa26ef4fb9e0d2')
patches = [(name,path,checked(path,digest)) for name,path,digest in inputs]
paths = sorted({f['path'] for _,_,raw in patches for f in parse_patch(raw)})
assert len(paths) == 11, paths
assert sum(path.endswith('.py') for path in paths) == 10
tree = git('ls-tree','-r',HEAD,'--',*paths).decode().splitlines()
blobs = {line.split('\t',1)[1]:line.split()[2] for line in tree}
before = {path:git('show',f'{HEAD}:{path}') for path in paths if path in blobs}
assert len(before) == 10
hyg_meta = json.loads((HYG/'MANIFEST.json').read_text())
for path,entry in hyg_meta['variants']['root']['exact8_paths'].items():
    assert sha(before[path]) == entry['before_sha256'], ('actual current HYG context drift',path)
states = [dict(before)]
components = []
for name,path,raw in patches:
    prior = states[-1]
    after,moves = apply_patch(prior,raw)
    inverse,inverse_moves = apply_patch(after,raw,reverse=True)
    assert inverse == prior, name
    touched = [entry['path'] for entry in parse_patch(raw)]
    for source in set(prior)|set(after):
        if source not in touched:
            assert prior.get(source) == after.get(source), (name,source)
    components.append({'name':name,'frozen_patch_path':str(path),'frozen_patch_sha256':sha(raw),'touched_paths':touched,'exact_per_component_inverse':True,'other_paths_byte_held':True,'context_matching':moves,'reverse_context_matching':inverse_moves,'pins':{source:{'before_sha256':sha(prior[source]) if source in prior else None,'after_sha256':sha(after[source]) if source in after else None} for source in touched}})
    states.append(after)
    if name == 'HYG8':
        for source in touched:
            assert after[source] == (HYG/'root/tree'/source).read_bytes(), source
    if name == 'receiver_lifetime3':
        source='tests/unit/service/test_native_paper_receiver_reads.py'
        assert after[source] == (SUP/'tree'/source).read_bytes()
final = states[-1]
# Exact projection2 and HYG8 hunks commute on their overlapping source.
alternate,_ = apply_patch(before,patches[2][2])
alternate,_ = apply_patch(alternate,patches[0][2])
standard,_ = apply_patch(states[1],patches[2][2])
assert alternate == standard
restored = dict(final)
for name,path,raw in reversed(patches):
    restored,_ = apply_patch(restored,raw,reverse=True)
assert restored == before
rows = {}
def nodes(raw):
    module=ast.parse(raw)
    found={}
    counts=Counter()
    def visit(items,prefix=''):
        for node in items:
            if isinstance(node,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef)):
                basic=prefix+node.name
                counts[basic]+=1
                key=basic+'#'+str(counts[basic])
                found[key]=ast.dump(node,include_attributes=False)
                visit(node.body,key+'/')
    visit(module.body)
    return module,found
allowed=defaultdict(set)
for component,prior,after in zip(components,states,states[1:]):
    for source in component['touched_paths']:
        if source.endswith('.py'):
            _,old=nodes(prior[source]) if source in prior else (None,{})
            _,new=nodes(after[source])
            delta={key for key in set(old)|set(new) if old.get(key)!=new.get(key)}
            allowed[source].update(delta)
            component.setdefault('AST_definition_delta',{})[source]=sorted(delta)
for source in paths:
    raw=final[source]
    dest=AREA/'tree'/source
    dest.parent.mkdir(parents=True,exist_ok=True);dest.write_bytes(raw)
    old=before.get(source)
    if old is not None:
        original=AREA/'before'/source
        original.parent.mkdir(parents=True,exist_ok=True);original.write_bytes(old)
    row={'before_blob':blobs.get(source),'before_sha256':sha(old) if old is not None else None,'after_sha256':sha(raw),'new_file':old is None}
    if source.endswith('.py'):
        old_mod,old_nodes=nodes(old)
        new_mod,new_nodes=nodes(raw)
        outside=set(old_nodes)|set(new_nodes)-allowed[source]
        outside=(set(old_nodes)|set(new_nodes))-allowed[source]
        assert all(old_nodes.get(key)==new_nodes.get(key) for key in outside), source
        old_asserts=Counter(ast.dump(node,include_attributes=False) for node in ast.walk(old_mod) if isinstance(node,ast.Assert))
        new_asserts=Counter(ast.dump(node,include_attributes=False) for node in ast.walk(new_mod) if isinstance(node,ast.Assert))
        row.update({'AST':'GREEN','original_assertions':sum(old_asserts.values()),'combined_assertions':sum(new_asserts.values()),'original_assertion_ASTs_not_present':sum((old_asserts-new_asserts).values()),'unrelated_function_class_ASTs_held':len(outside),'planned_definition_delta':sorted(allowed[source])})
    else:
        raw.decode('utf-8',errors='strict')
        assert source == 'docs/evidence/phase-6/exit-checks-proposed.md'
        assert sha(raw) == '0a64285fe25bfb6d44455ccf912b84f48ae2a2716d28f85c0aeb523c2b3e92c8'
        row['UTF8_and_exact_frozen_unicode_document']='GREEN'
    rows[source]=row
combined = b''.join(''.join(difflib.unified_diff((before.get(path) or b'').decode().splitlines(True),final[path].decode().splitlines(True),fromfile='a/'+path if path in before else '/dev/null',tofile='b/'+path)).encode() for path in paths)
(AREA/'CURRENT_ELEVEN_CONTEXTUAL.patch').write_bytes(combined)
applied,moves = apply_patch(before,combined)
assert applied == final
inverted,_ = apply_patch(final,combined,reverse=True)
assert inverted == before
projection = json.loads((KEY/'PROOF.json').read_text())
assert projection['entire_source_inverse_byte_equal'] is True
review=HYG/'CACHE-PROPOSAL-REVIEW.json'
guards = {'status':'CACHE_ONLY_COMPOSED11_NOT_ADOPTED_RUNTIME_UNRUN','base_head':HEAD,'base_code':'7391ad9a64004bd9ccd32001914b911dc517417b','unique_paths':len(paths),'Python_paths':10,'Markdown_paths':1,'files':rows,'components':components,'combined_patch_sha256':sha(combined),'combined_apply_and_whole_inverse_exact':True,'per_component_inverse_exact':True,'projection_and_HYG_overlap_commute_exact':True,'receiver_supplement_final_byte_exact':True,'all_unrelated_function_class_ASTs_held':True,'no_tracked_source_branch_or_index_write':True,'original_frozen_inputs_unchanged':True,'original_review_refs':{'HYG_CACHE':{'path':str(review),'sha256':sha(review.read_bytes()),'not_actual_source_grant':True},'HYG8_guard':{'path':str(HYG/'SOURCE-GUARD.json'),'sha256':sha((HYG/'SOURCE-GUARD.json').read_bytes())},'receiver_supplement_guard':{'path':str(SUP/'SOURCE-GUARD.json'),'sha256':sha((SUP/'SOURCE-GUARD.json').read_bytes())},'projection_proof':{'path':str(KEY/'PROOF.json'),'sha256':sha((KEY/'PROOF.json').read_bytes())},'exit_delivery':{'path':str(EXIT/'DELIVERY.json'),'sha256':sha((EXIT/'DELIVERY.json').read_bytes())}},'runtime':'UNRUN'}
guard_sha=write('SOURCE-GUARD.json',guards)
write('PREPARATION.json',{'status':'CACHE_COMPOSED11_AST_AND_INVERSIONS_GREEN_STATIC_PENDING','base_head':HEAD,'paths':paths,'source_guard_sha256':guard_sha,'patch_sha256':sha(combined),'runtime':'UNRUN'})
print(json.dumps({'paths':len(paths),'Python':10,'Markdown':1,'patch_sha256':sha(combined),'guard_sha256':guard_sha,'assertions':{path:(entry.get('original_assertions'),entry.get('combined_assertions'),entry.get('original_assertion_ASTs_not_present')) for path,entry in rows.items() if path.startswith('tests/')}}))
