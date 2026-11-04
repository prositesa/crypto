from pathlib import Path
import ast,copy,difflib,hashlib,json
root=Path('C:/Users/NSDAA/CRYPTO');out=root/'.cache/p6-full-closure/p5-e11-config-controls-20261104'
def sha(raw):return hashlib.sha256(raw).hexdigest()
def save(name,value):
    p=out/name;assert not p.exists(),p;p.write_bytes((json.dumps(value,ensure_ascii=False,indent=2)+'\n').encode('utf-8'))
for name in ['ruff-second.json','fixture-ruff.json']:assert all(x['exit']==0 for x in json.loads((out/name).read_text(encoding='utf-8')))
for name in ['mypy-second.json','fixture-mypy.json']:assert json.loads((out/name).read_text(encoding='utf-8'))['exit']==0
proof=json.loads((out/'PROOF-before-fixture-disposition.json').read_text(encoding='utf-8'))
name='tests/unit/config/test_protection_keys.py';before=ast.parse((out/'originals'/name).read_text(encoding='utf-8'));after=ast.parse((out/'files'/name).read_text(encoding='utf-8'));selector='test_desk_keys_are_built_from_the_settings_snapshot'
old_nodes={n.name:n for n in before.body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef))};new_nodes={n.name:n for n in after.body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef))}
def dump(n):return ast.dump(n,include_attributes=False)
for fn,node in old_nodes.items():
    if fn!=selector:assert dump(node)==dump(new_nodes[fn])
old=old_nodes[selector];new=new_nodes[selector];held_asserts=[dump(x) for x in ast.walk(old)if isinstance(x,ast.Assert)];assert held_asserts==[dump(x)for x in ast.walk(new)if isinstance(x,ast.Assert)]
reverted=copy.deepcopy(new);removed=0;changed=0
for node in reverted.body:
    if not isinstance(node,ast.Assign):continue
    target=node.targets[0]
    if isinstance(target,ast.Name)and target.id=='settings':
        rows=node.value.args[1];assert isinstance(rows,ast.List)
        trimmed=[]
        for row in rows.elts:
            if 'exec.settle_window_ms' in ast.unparse(row):removed+=1
            else:trimmed.append(row)
        rows.elts=trimmed
    if isinstance(target,ast.Name)and target.id=='keys':
        for kw in node.value.keywords:
            if kw.arg=='settle_window_ms':assert isinstance(kw.value,ast.Constant)and kw.value.value==4000;kw.value.value=5000;changed+=1
assert removed==changed==1;assert dump(old)==dump(reverted)
proof['known_affected_old_fixture']={'path':name,'selector':selector,'status':'EXACT authorized fixture DATA adaptation made under ROOT claim7f3227f2d','changes':'One HUMAN settle4000 row added; first configured from_settings settle argument5000→4000. Every original assertion and all default5000 control calls held.','other_function_class_AST_held':len(old_nodes)-1,'target_assert_AST_held':len(held_asserts),'whole_target_AST_exact_when_two_DATA_edits_reverted':True,'static':'Ruff2 + strictmypy1 GREEN, no pytest/native'}
proof['source_leases']='ROOT e0dd41f05 then97c9d0518 exact registry/GL/consistency/property DATA, then7f3227f2d exact protection fixture DATA. All claimed before respective edits; child wrote cache only.'
save('PROOF.json',proof)
files={};patch=[]
for p in sorted((out/'files').rglob('*')):
    if not p.is_file():continue
    name=p.relative_to(out/'files').as_posix();original=out/'originals'/name
    if not original.exists():original=out/'readonly-inputs'/name
    raw=p.read_bytes();oldraw=original.read_bytes() if original.exists() else b''
    diff=list(difflib.unified_diff(oldraw.decode('utf-8').splitlines(keepends=True),raw.decode('utf-8').splitlines(keepends=True),fromfile='a/'+name,tofile='b/'+name));patch+=diff
    added=sum(x.startswith('+')and not x.startswith('+++')for x in diff);removed=sum(x.startswith('-')and not x.startswith('---')for x in diff)
    files[name]={'sha256':sha(raw),'before_sha256':sha(oldraw)if original.exists()else'ABSENT','added':added,'removed':removed,'diff_lines':added+removed}
assert sum(x['diff_lines']for x in files.values())==267
p=out/'candidate.patch';assert not p.exists();p.write_bytes(''.join(patch).encode('utf-8'))
ready={'status':'SOURCE_READY_STATIC_ONLY; FINAL_PR_SIZE_AND_EXPORT_NOT_YET_ACCEPTED','scope':'P5a370 E11 registration of ten original/documented H NEVER controls, default ownership only; no actual consumer/dispatch/permissions/gate/LIVE/runtime readiness claim','claim':'ROOT01a187fc / native_ej_existing / win-naji; leases e0dd41f05 +97c9d0518 +7f3227f2d before each scope edit','files':files,'base_dependencies':{'keys_py':'Root genuine44ae/eaf report promotion a84ae65109b2c40f61ec5177901896582753c2ba6596e92ed7ab8631d0833e95','deferred_py':'117c92e73b9220b059279504fa5a22ca9e0f87bcacb77eaaad4fa554515978e4','properties_py':'f7914feb911ccb8531c3977e95ba9065174dde107cec696cd4ed92de4f9eadda','eaf_evidence':'6af76c46f98fd2cbe0185f3076c2471a3f801d00dbb2a641957c7e7378b0c52e','acceptance':'Separate upstream report-key native/export acceptance not inferred here; exact dependency byte snapshots preserved'},'defaults':'max_revisions3; settle5000; indeterminate1000/60; entryretry0; reduceretry3; backoff exact typed int tuple(200,400,800); fault3/3600; manualtrue. Existing report8000/PHASE_5_REPORT_KEYS exact AST held.','bounds_and_policy':'Strict original int domains and existing MAX_SAFE_INT. Revision count>=0 means schema allowance0; actual consumer binding remains OPEN. N3 entry retry strictint0 only. Configured reduce retries>=0, no new immutable cap3; backoff strict positive ints, no invented tuple-length/order policy. No runtime retry/query authorization.','actor_and_consistency':'One exact documented manual.symbol_lock H NEVER HUMAN-only NamespaceRule rejects AI/SYSTEM; existing namespace behaviour otherwise unchanged. Only added cross-key rule settle<=protect deadline, gated on actual int values/presence.','evidence_table':'Seven exact promoted rows removed in SAME proposal from already-eaf-repaired table; no remaining defaults changed; EX-03 report row stays removed.','checks':{'source_scope':'Ruff12 + strictmypy6 GREEN over six candidate Python files with exact source shadows','new_fixture_scope':'Ruff2 + strictmypy1 GREEN only exact affected existing fixture file, prior passed6 not replayed','new_cases':45,'selectors':'PROOF.json literal AST parsed; reserved request absent; target old fixture selector AST checked','failures_preserved':['ruff-first.json/mypy-first.json/log','fixture-authoring-first-failure.json (next-def delimiter assumed for last function; stopped before candidate write, repaired to EOF span)'],'native':'NOT RUN','independent_review':'OPEN'},'proofs':{'PREFLIGHT_sha256':sha((out/'PREFLIGHT.json').read_bytes()),'PROOF_sha256':sha((out/'PROOF.json').read_bytes()),'patch_sha256':sha((out/'candidate.patch').read_bytes()),'original_bytes':'originals/ and readonly-inputs/; every old key/deferred/registry/property function/class AST held, except the one authorized consistency call insertion and two exact old fixture DATA edits. All original assertions held.'},'size':{'actual_source_test_doc_added_plus_removed':267,'actual_new_support_files':0,'ROOT_metadata_and_export':'UNMEASURED; ROOT must measure actual final Git diff including docs/HANDOFF.md and generated config/settings/defaults.export.toml after upstream dependencies. Ignored cache proofs are not invented tracked PR metadata.','headroom_before_required_ROOT_changes':133,'limit':400,'final_size_accepted':False},'remaining':['REQUIRED config/settings/defaults.export.toml actual registry export is ROOT adoption step; child did not import active registry or alter export. Upstream report export is separately stale/unaccepted; do not silently ignore export scan.','Runtime consumer/startup/Engine/Intake/Recon retry scheduling/actual manual locking binding remains OPEN. Schema alone does not prove a zero-revision consumer or any typed-list scheduling is supported operationally.','exec.http.write_timeout_ms stays deferred10000 here; P5 E7/C-03 amends5000 and belongs its separate source/default migration goal.','Native focused config/protection/doc/export scopes, architecture after changed inputs, required gates/mutations, integrated review, verified merge/release/deployment and phase closure OPEN.'],'next':'ROOT adopts exact dependency and nine candidate files, generates required actual registry export, measures whole tracked diff <=400, validates identity/selectors and runs affected native config/protection/docs/export checks plus architecture before broader gates/review. No child tracked/Git/WT/native edits.'}
save('SOURCE_READY.json',ready)
print(json.dumps({'SOURCE_READY_sha256':sha((out/'SOURCE_READY.json').read_bytes()),'PROOF_sha256':sha((out/'PROOF.json').read_bytes()),'actual_diff':267,'file_count':len(files),'files':files},indent=2))
