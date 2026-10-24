"""Read and pin only the frozen five-file metadata delta, never import it."""
from pathlib import Path
import ast
import difflib
import hashlib
import json
import sys

BASE=Path(__file__).resolve().parents[1]
j=json.loads((BASE/'proof/source-ready.json').read_text(encoding='utf-8'))
sha=lambda b:hashlib.sha256(b).hexdigest()
for rel,pin in j['files'].items():
    assert sha((BASE/'source'/rel).read_bytes())==pin['sha256']
    assert sha((BASE/'before'/rel).read_bytes())==j['preimages'][rel]
    if len(sys.argv)>1 and not any(x in rel for x in sys.argv[1:]):continue
    print('FILE',rel)
    old=(BASE/'before'/rel).read_text(encoding='utf-8').splitlines()
    new=(BASE/'source'/rel).read_text(encoding='utf-8').splitlines()
    print('\n'.join(difflib.unified_diff(old,new,fromfile='before/'+rel,tofile='after/'+rel,n=4)))
