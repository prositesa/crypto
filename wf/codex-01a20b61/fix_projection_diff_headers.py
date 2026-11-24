"""Repair the measured Git header/content collision; keep every other tool function."""
from pathlib import Path
import ast,difflib,hashlib,json,os
C=Path('C:/Users/NSDAA/CRYPTO');W=C/'_wf/claude-85437152';T=W/'pregate.py';V=C/'.cache/integration/p6-pregate-hook-installation-01a20b61/v1';O=V.parent/'v2-header-fix'
sha=lambda b:hashlib.sha256(b).hexdigest()
old=T.read_bytes();assert sha(old)=='ec2cb102b49e831368143205541d6f4eb1e7cb9f0e9287754455fd14f15b9408';assert not O.exists()
red=V/'header-collision-causal-v1/ACTUAL-CONTROL-RED.json';assert sha(red.read_bytes())=='2692662ca9ed37fea4321a50279e62b3016839ea85c83e9a71942fedad77d26b'
s=old.decode();a='    current, destination = None, None\n    for line in diff.splitlines():\n        if line.startswith("+++ "):\n';b='    current, destination = None, None\n    in_header = False\n    for line in diff.splitlines():\n        if line.startswith("diff --git "):\n            current, destination = None, None\n            in_header = True\n        elif in_header and line.startswith("+++ "):\n';assert s.count(a)==1;s=s.replace(a,b,1)
a='        elif line.startswith("@@") and destination is not None:\n            spec =';b='        elif line.startswith("@@") and destination is not None:\n            in_header = False\n            spec =';assert s.count(a)==1;s=s.replace(a,b,1)
new=s.encode();before=ast.parse(old);after=ast.parse(new)
def without(tree):return ast.dump(ast.Module(body=[n for n in tree.body if not(isinstance(n,ast.FunctionDef) and n.name=='changed_python_lines')],type_ignores=[]))
assert without(before)==without(after)
O.mkdir(parents=True);(O/'pregate-before-ec2.py').write_bytes(old);(O/'pregate-fixed.py').write_bytes(new);(O/'pregate-before.py').write_bytes((V/'pregate-before.py').read_bytes())
tmp=T.with_name('pregate.py.p6-header-01a20b61.pending');assert not tmp.exists();tmp.write_bytes(new);assert T.read_bytes()==old;os.replace(tmp,T);assert T.read_bytes()==new
patch=''.join(difflib.unified_diff(old.decode().splitlines(True),s.splitlines(True),fromfile='a/pregate.py',tofile='b/pregate.py')).encode();(O/'HEADER_STATE_ONLY.patch').write_bytes(patch)
control=(V/'check_actual_hook_controls.py').read_bytes();assert control.count(sha(old).encode())==1;control=control.replace(sha(old).encode(),sha(new).encode(),1);(O/'check_actual_hook_controls.py').write_bytes(control)
(O/'C13').mkdir();(O/'check_actual_c13.py').write_bytes((V/'check_actual_c13.py').read_bytes())
proof={'status':'ACTUAL_HEADER_STATE_FIX_INSTALLED_CONTROLS_REVIEW_PENDING','before_sha256':sha(old),'after_sha256':sha(new),'module_sha256':sha((W/'strict_projection_guard.py').read_bytes()),'only_changed_function':'changed_python_lines','all_other_AST_including_full5b_and_policies_held':True,'causal_actual_RED_sha256':sha(red.read_bytes()),'repair':'Only actual bare diff --git opens file header state; +++ is a header only before first real hunk. Added Python docstring text cannot switch file destination. Original later Step8 scopes retained and legacy IO header collision corrected for the measured case.','no_new_flags_or_guard_waivers':True}
(O/'SOURCE-GUARD.json').write_bytes((json.dumps(proof,indent=2,sort_keys=True)+'\n').encode());print(json.dumps(proof))
