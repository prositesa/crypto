"""Adapt the closed source-only static runner; never execute product modules."""
import ast
import hashlib
from pathlib import Path

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[3]
source=ROOT/".cache/p4-impl/R11/resume-20261019/native-quality-funding-joint15-v1/venue-guard-repair-v1/check_source_statics_linux_01a16039.py"
text=source.read_bytes().decode("utf-8")
changes=[
    ('ROOT = HERE.parents[5]','ROOT = HERE.parents[3]'),
    ('    for node in ast.walk(ast.parse(raw,filename=relative)):', '    if not relative.endswith(".py"):\n        continue\n    for node in ast.walk(ast.parse(raw,filename=relative)):'),
    ('shutil.copyfile(ROOT/"pyproject.toml",source/"pyproject.toml")\nclosure["pyproject.toml"]={"sha256":sha(ROOT/"pyproject.toml"),"candidate":False,"actual_preimage_sha256":sha(ROOT/"pyproject.toml")}',
     'assert (source/"pyproject.toml").read_bytes() == (candidate/"pyproject.toml").read_bytes()'),
    ('targets=list(json.loads(Path("/control/candidate-pins.json").read_bytes()))',
     'targets=[p for p in json.loads(Path("/control/candidate-pins.json").read_bytes()) if p.endswith(".py")]'),
    ('path="src/trader_domain/funding_history.py"','path="src/trader_safebox/_duration.py"'),
    ('or name=="trader_domain" or name.startswith("trader_domain.") for name',
     'or name=="trader_domain" or name.startswith("trader_domain.") or name=="trader_safebox" or name.startswith("trader_safebox.") for name'),
    ('VENUE_REPAIR_STATIC_RESULT','DURATION_STATIC_RESULT'),
    ('"venue-static-"','"duration-static-"'),
]
for old,new in changes:
    assert text.count(old)>=1,old
    text=text.replace(old,new)
# A new module has no actual preimage; candidate still has its independently pinned bytes.
text=text.replace('"actual_preimage_sha256":sha(actual)}',
                  '"actual_preimage_sha256":sha(actual) if actual.is_file() else None}')
ast.parse(text)
path=HERE/"check_source_statics_linux_01a16039.py"
assert not path.exists()
path.write_bytes(text.encode("utf-8"))
print(hashlib.sha256(path.read_bytes()).hexdigest())
