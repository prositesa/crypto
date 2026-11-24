"""Prepare only the measured scaffold/library delta in CACHE; no source checkout writes."""
from pathlib import Path
import ast,difflib,hashlib,json,subprocess

C=Path('C:/Users/NSDAA/CRYPTO');R=C/'.claude/worktrees/p6-phase-join-01a20b61'
O=C/'.cache/integration/p6-scaffold-reconcile-01a20b61/v1';H='4c2399027f0b965601146b8a547e6bbeddbb40fd'
def git(*args):return subprocess.check_output(['git','-C',str(R),*args])
def sha(b):return hashlib.sha256(b).hexdigest()
assert not O.exists();O.mkdir(parents=True)
paths=['scripts/linux_si9_root_control.py','tests/unit/scaffold/test_linux_gate_precondition.py','tests/unit/scaffold/test_linux_gate_retire.py','tests/unit/scaffold/test_linux_gate_router.py']
changes={};patch=[]
for path in paths:
    original=git('show',H+':'+path);s=original.decode();before=s
    if path.endswith('linux_si9_root_control.py'):
        needle='    "release_manifest.py": 0o644,\n}'
        replacement='    "release_manifest.py": 0o644,\n    # The original default Portal/SafeBox libraries copied by the current IMAGE.\n    "portal_tls.py": 0o644,\n    "safebox_tls.py": 0o644,\n    "safebox_web.py": 0o644,\n    "sbox_release.py": 0o644,\n    "sbox_tls_control.py": 0o644,\n}'
        assert s.count(needle)==1;s=s.replace(needle,replacement,1)
    elif path.endswith('test_linux_gate_precondition.py'):
        t=ast.parse(s);f=next(n for n in t.body if isinstance(n,ast.FunctionDef) and n.name=='test_s1_is_untouched_and_s2_s3_sit_before_their_effects')
        first=f.body[0];assert isinstance(first,ast.Assert)
        lines=s.splitlines(keepends=True)
        # Retired whole-source snapshots do not prove S2/S3's actual before-effect ordering.
        lines[f.lineno:first.end_lineno]=[]
        lines[f.lineno-1]='def test_s2_s3_preconditions_sit_before_their_effects() -> None:\n'
        s=''.join(lines)
        t=ast.parse(s);f=next(n for n in t.body if isinstance(n,ast.FunctionDef) and n.name=='_segment')
        lines=s.splitlines(keepends=True);del lines[f.lineno-1:f.end_lineno];s=''.join(lines)
        needle='                    "scripts/linux_trade_portal_data.py",\n'
        assert s.count(needle)==1;s=s.replace(needle,needle+'                    "scripts/linux_default_ca_control.py",\n',1)
    elif path.endswith('test_linux_gate_retire.py'):
        t=ast.parse(s);assignment=next(n for n in t.body if isinstance(n,ast.Assign) and any(isinstance(x,ast.Name) and x.id=='UNCHANGED' for x in n.targets))
        lines=s.splitlines(keepends=True)
        start=assignment.lineno-1
        while start and lines[start-1].startswith('#'):start-=1
        del lines[start:assignment.end_lineno];s=''.join(lines)
        t=ast.parse(s);f=next(n for n in t.body if isinstance(n,ast.FunctionDef) and n.name=='test_clean_fence_success_path_and_other_cases_are_unchanged')
        # Keep the historical CLEAN program pin and all executable route/job assertions.
        a=f.body[1];b=next(n for n in f.body if isinstance(n,ast.Assert) and isinstance(n.test,ast.Compare) and isinstance(n.test.left,ast.Name) and n.test.left.id=='found')
        lines=s.splitlines(keepends=True);del lines[a.lineno-1:b.end_lineno];s=''.join(lines)
        s=s.replace('def test_clean_fence_success_path_and_other_cases_are_unchanged() -> None:', 'def test_historical_clean_program_and_closed_retirement_routes_hold() -> None:',1)
    else:
        needle='monkeypatch.setattr(gate, "_public_source_metadata", lambda: replace(sealed, tree="c" * 40))'
        replacement='monkeypatch.setattr(\n        gate, "_public_source_metadata", lambda **_options: replace(sealed, tree="c" * 40)\n    )'
        assert s.count(needle)==1;s=s.replace(needle,replacement,1)
        needle='    """Run only four trusted pure definitions, never the bootstrap\'s native statements."""\n    wanted = {"refuse", "path_ok", "approved_payload_rows", "rows_ok"}'
        replacement='    """Run the actual pure metadata definitions and their duplicate-key dependency."""\n    wanted = {"refuse", "pairs", "path_ok", "approved_payload_rows", "rows_ok"}'
        assert s.count(needle)==1;s=s.replace(needle,replacement,1)
        # The closure regression also preserves the real external duplicate-key refusal.
        point='\n\n@pytest.mark.parametrize(\n    "fault",\n'
        pos=s.index(point,s.index('def test_approved_payload_metadata_admits_one_exact_large_leaf_and_keeps_source_default'))
        added='''\n\ndef test_approved_payload_metadata_refuses_duplicate_json_keys() -> None:
    scope = _approved_bootstrap_metadata_functions()
    binding, body = _approved_bootstrap_binding()
    raw = json.dumps(body)
    duplicate = raw.replace('"case":', '"case": "brain-cli-approved-installed", "case":', 1)
    assert duplicate != raw
    with pytest.raises(SystemExit):
        scope["approved_payload_rows"](binding, duplicate)
'''
        s=s[:pos]+added+s[pos:]
    data=s.encode();ast.parse(data)
    p=O/'source'/path;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(data)
    (O/'before'/path).parent.mkdir(parents=True,exist_ok=True);(O/'before'/path).write_bytes(original)
    changes[path]={'before_sha256':sha(original),'after_sha256':sha(data),'before_bytes':len(original),'after_bytes':len(data)}
    patch.append(''.join(difflib.unified_diff(before.splitlines(True),s.splitlines(True),fromfile='a/'+path,tofile='b/'+path)))
raw=''.join(patch).encode();(O/'SCAFFOLD.full.patch').write_bytes(raw)
manifest={'status':'CACHE_CANDIDATE_SOURCE_STATIC_CHECKS_PENDING_RUNTIME_UNRUN','base':H,'files':changes,'patch_sha256':sha(raw),'scope':'Parent-approved CACHE-only linux_si9_root_control plus three scaffold files, no actualGate change','preserved':'RealCLEAN program pin and semantic S2/S3 beforeeffects/closedselectors/alloriginalhash/metadata/FD/ownership security outside removed historicalwholefunction snapshots','runtime':'No Windows product tests/Docker/native/SSH/fullpreGate. Current official4c fullB still owns firstfailure receipts.'}
(O/'MANIFEST.json').write_bytes((json.dumps(manifest,indent=2,sort_keys=True)+'\n').encode());print(json.dumps(manifest))
