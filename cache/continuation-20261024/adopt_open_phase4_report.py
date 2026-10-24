from pathlib import Path
import hashlib
import json
root=Path('C:/Users/NSDAA/CRYPTO')
draft=root/'.cache/continuation-20261024/phase4-report-proposal/repair13-open-draft.md'
target=root/'.claude/worktrees/codex-phase4-integration/docs/evidence/phase-4/report.md'
before=target.read_bytes()
assert hashlib.sha256(before).hexdigest()=='078d901e35d08b3c0addf8073589814ce4d47ad4d79bbbfdde11223b645fe578'
new=draft.read_bytes()
assert hashlib.sha256(new).hexdigest()=='f440b72d20518280ed48ed3e9c02bfcafcc56c11cef38ec8df8f837a77182f90'
assert target.read_bytes()==before
target.write_bytes(new)
print(json.dumps({'path':str(target),'phase':'OPEN','native_repairs':76,'full_gates_accepted':False,'stats_complete':False,'report_sha256':hashlib.sha256(new).hexdigest()}),flush=True)
