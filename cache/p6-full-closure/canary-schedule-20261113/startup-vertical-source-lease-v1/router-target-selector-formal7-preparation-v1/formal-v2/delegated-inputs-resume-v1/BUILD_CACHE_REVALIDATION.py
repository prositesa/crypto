from pathlib import Path
import difflib
import hashlib

D = Path(__file__).parent
A = D / 'amendment-v2'
A.mkdir(exist_ok=False)
raw = (D / 'amendment-v1/PROPOSED_DELEGATED_INPUTS.py').read_bytes()
assert hashlib.sha256(raw).hexdigest() == '30fd25d1224991c64519412b1c35378efd9708c7f00e9d342a46ae79949e97d8'
text = raw.decode('utf-8')
text = text.replace('        "venv_and_rsrc_unchanged_since_prior_capture": True,\n        "no_intervening_package_install_or_mutation": True,\n        "no_intervening_delegate_or_project_execution": True,', '''        "rsrc_and_venv_nonbytecode_unchanged_since_prior_capture": True,
        "no_intervening_package_install_or_record_mutation": True,''')
old = '''                reused = True
            else:
                require(resume is None or active not in resume["outside"], "previously outside bytecode now enters execution namespace")'''
new = '''                # Python may have created/refreshed caches since the first capture.
                # Reuse only the exact old bytes; authenticate each changed cache anew.
                if digest(safe_file(path, V)) == proof["sha256"]:
                    reused = True
                else:
                    proof = authenticate_pyc(path, V, verified)
                    reused = False
            else:
                require(resume is None or active not in resume["outside"], "previously outside bytecode now enters execution namespace")'''
assert text.count(old) == 1
text = text.replace(old, new)
assert 'no_intervening_delegate_or_project_execution' not in text
assert 'venv_and_rsrc_unchanged_since_prior_capture' not in text
(A / 'PROPOSED_DELEGATED_INPUTS.py').write_bytes(text.encode('utf-8'))
(A / 'DIFF_FROM_30FD.patch').write_text(''.join(difflib.unified_diff(raw.decode('utf-8').splitlines(True), text.splitlines(True), fromfile='PROPOSED.30fd.py', tofile='PROPOSED.cache-revalidation.py')), encoding='utf-8')
print(hashlib.sha256(text.encode('utf-8')).hexdigest())
