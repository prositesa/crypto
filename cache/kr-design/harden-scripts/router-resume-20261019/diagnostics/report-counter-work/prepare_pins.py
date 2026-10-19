"""Shadow-only preparation. Never changes canonical recorder/manifest/wrappers."""
import ast
import hashlib
import json
from pathlib import Path

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[5]
RESUME=HERE.parents[1]
RECORDER=ROOT/'.cache/recorder'
SYNC=ROOT/'.cache/sync-router'
OLD='87ed3190102123f274ac01da09b30b684f5547de73307fc0ddb9d8e6055e4d03'
NEW='11fcb86edca074988715b1220c178aac3abe9f1ad88d878cbeb4aa7d50a5001a'
def digest(raw):return hashlib.sha256(raw).hexdigest()
def save(path,raw,preserve=False):
    path.parent.mkdir(parents=True,exist_ok=True)
    if preserve and path.exists():assert path.read_bytes()==raw,('preserved bytes changed',path)
    else:path.write_bytes(raw)
def classes(text):
    return [ast.dump(node,include_attributes=False) for node in ast.parse(text).body if isinstance(node,ast.ClassDef)]
assert digest((RECORDER/'xv_tops.py').read_bytes())==OLD
assert digest((HERE/'xv_tops.py').read_bytes())==NEW
previous={}
for group,source,names in (
    ('recorder',RECORDER,('xv_tops.py','xv_replay.py','xv_split_replay.py')),
    ('sync-router',SYNC,('docker_replay_unittest.py','docker_split_replay_unittest.py','docker_unittest.py','manifest.json')),
    ('focused-baseline',RESUME/'harness-work',('test_xv_replay.py',)),
    ('focused-split',RESUME/'split-replay-work',('test_xv_split_replay.py',))):
    for name in names:
        raw=(source/name).read_bytes();save(HERE/'previous'/group/name,raw,True)
        previous[str(source/name)]={'bytes':len(raw),'sha256':digest(raw)}
harness=HERE/'harness';harness.mkdir(exist_ok=True)
proofs={}
for name in ('xv_replay.py','xv_split_replay.py'):
    raw=(RECORDER/name).read_bytes();text=raw.decode();assert text.count(OLD)==1
    new=text.replace(OLD,NEW).encode()
    assert new.replace(NEW.encode(),OLD.encode())==raw
    save(harness/name,new)
    proofs[name]={'only_source_sha_pin_changed':True,'old_sha256':digest(raw),'new_sha256':digest(new)}

baseline=(RESUME/'harness-work/test_xv_replay.py').read_text()
adapted=baseline.replace('REPO = HERE.parents[2] if HERE.name == "tests" else HERE.parents[4]',
    'REPO = HERE.parents[6]\nFRAMES = REPO / ".cache/recorder/xv_replay_frames.json"')
assert adapted!=baseline
adapted=adapted.replace('WORK / "xv_replay_frames.json"','FRAMES')
assert classes(adapted)==classes(baseline.replace('WORK / "xv_replay_frames.json"','FRAMES'))
save(harness/'test_xv_replay.py',adapted.encode())
split=(RESUME/'split-replay-work/test_xv_split_replay.py').read_text()
adapted=split.replace('ROOT = HERE.parents[4]','ROOT = HERE.parents[6]')
adapted=adapted.replace('FRAMES = HERE.parent / "harness-work/xv_replay_frames.json"',
    'FRAMES = ROOT / ".cache/recorder/xv_replay_frames.json"')
assert adapted!=split and classes(adapted)==classes(split)
save(harness/'test_xv_split_replay.py',adapted.encode())

for name in ('docker_replay_unittest.py','docker_split_replay_unittest.py'):
    text=(SYNC/name).read_text()
    old='ROOT = Path(__file__).resolve().parents[2]'
    assert text.count(old)==1
    text=text.replace(old,'ROOT = Path(__file__).resolve().parents[2] if Path(__file__).resolve().parent.name == "sync-router" else Path(__file__).resolve().parents[6]')
    if name=='docker_replay_unittest.py':
        text=text.replace('independently reviewed/tested harness-work bytes','independently reviewed/tested report-counter shadow bytes')
        text=text.replace('WORK = RESUME / "harness-work"','WORK = RESUME / "diagnostics/report-counter-work/harness"')
        text=text.replace('router-resume-20261019/harness-work/test_xv_replay.py',
                          'router-resume-20261019/diagnostics/report-counter-work/harness/test_xv_replay.py')
        start=text.index('    for name in ("xv_replay.py", "xv_replay_frames.json"):')
        end=text.index('    argv = [',start)
        text=text[:start]+'''    pairs = [(RECORDER / "xv_replay.py", WORK / "xv_replay.py"),
             (RECORDER / "xv_tops.py", RESUME / "diagnostics/report-counter-work/xv_tops.py"),
             (RECORDER / "xv_replay_frames.json", RESUME / "harness-work/xv_replay_frames.json")]
    for candidate, reviewed in pairs:
        try:
            left, right = candidate.read_bytes(), reviewed.read_bytes()
        except OSError as exc:
            print(f"docker_replay_unittest: {candidate.name}: {exc}", file=sys.stderr)
            return 1
        if left != right:
            print(f"docker_replay_unittest: {candidate.name}: staged bytes differ from reviewed shadow", file=sys.stderr)
            return 1
        print(f"docker_replay_unittest: matched {candidate.name} sha256={hashlib.sha256(left).hexdigest()}", flush=True)
'''+text[end:]
    else:
        text=text.replace('router-resume-20261019/split-replay-work/test_xv_split_replay.py',
                          'router-resume-20261019/diagnostics/report-counter-work/harness/test_xv_split_replay.py')
        text=text.replace('RESUME / "split-replay-work/xv_split_replay.py"',
                          'RESUME / "diagnostics/report-counter-work/harness/xv_split_replay.py"')
        text=text.replace('RESUME / "diagnostics/binance-yield-work/xv_tops.py"',
                          'RESUME / "diagnostics/report-counter-work/xv_tops.py"')
    compile(text,str(HERE/name),'exec');save(HERE/name,text.encode())

staging=[]
for source,target in (
    (HERE/'xv_tops.py',RECORDER/'xv_tops.py'),
    (harness/'xv_replay.py',RECORDER/'xv_replay.py'),
    (harness/'xv_split_replay.py',RECORDER/'xv_split_replay.py'),
    (HERE/'tests/test_report_counter.py',RECORDER/'tests/test_report_counter.py'),
    (HERE/'docker_replay_unittest.py',SYNC/'docker_replay_unittest.py'),
    (HERE/'docker_split_replay_unittest.py',SYNC/'docker_split_replay_unittest.py')):
    raw=source.read_bytes();compile(raw,str(source),'exec')
    staging.append({'shadow':str(source.relative_to(ROOT)),'canonical_target':str(target.relative_to(ROOT)),
                    'bytes':len(raw),'sha256':digest(raw)})
controls={}
for name in ('test_xv_replay.py','test_xv_split_replay.py'):
    path=harness/name;tree=ast.parse(path.read_bytes())
    controls[name]={'path':str(path.relative_to(ROOT)),'bytes':path.stat().st_size,'sha256':digest(path.read_bytes()),
      'test_methods':sum(isinstance(node,(ast.FunctionDef,ast.AsyncFunctionDef)) and node.name.startswith('test_') for node in ast.walk(tree)),
      'test_class_ast_unchanged_after_normalizing_only_frame_path':True}
result={'schema':1,'old_production_sha256':OLD,'new_production_sha256':NEW,'staging':staging,
 'harness_pin_only_proofs':proofs,'focused_controls':controls,'preserved_inputs':previous,
 'mandatory_source_test':'C:/Python314/python.exe -I ../sync-router/docker_unittest.py (cwd .cache/recorder); includes new test_report_counter automatically',
 'focused_checks_after_root_staging':['C:/Python314/python.exe -I -B .cache/sync-router/docker_replay_unittest.py',
    'C:/Python314/python.exe -I -B .cache/sync-router/docker_split_replay_unittest.py'],
 'frame_bundle_unchanged_sha256':'00b256ff8626431c1b7fac00c90cef3513b10e6d16d3e31bac5cb7a3ce1e8c7f',
 'prior_checks_reused':['candidate.json:2PASS0.046s','baseline-negative.json:old87 second report2→0 instead of2→3'],
 'scope':'Shadow preparation only. Canonical recorder, wrappers and manifest unchanged. Focused test class ASTs match after normalizing only the frame-file expression; predicates/control algorithms retained. Only source pin or local mount/test/provenance paths adapt. Original frames are referenced without duplicating bundle. No performance waiver/native benchmark rerun inferred.'}
save(HERE/'staging-inventory.json',(json.dumps(result,indent=2,sort_keys=True)+'\n').encode())
print(json.dumps(result,indent=2,sort_keys=True))
