from pathlib import Path
import difflib
import sys
b=Path('C:/Users/NSDAA/CRYPTO/.cache/continuation-20261024/h4-execution')
for name in sys.argv[1:]:
    old=(b/'harness-v2-scratch-only'/name).read_text(encoding='utf-8').splitlines(True)
    new=(b/'harness-create-proposal'/name).read_text(encoding='utf-8').splitlines(True)
    print(''.join(difflib.unified_diff(old,new,fromfile='validated/'+name,tofile='proposal/'+name,n=3)))
