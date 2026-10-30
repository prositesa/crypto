"""Finalize only actual ROOT-created frozen DATA; no Git/Docker/native action."""
from __future__ import annotations
import argparse
import ast
import hashlib
import json
import re
import stat
from pathlib import Path
HERE=Path(__file__).resolve().parent
CACHE=Path("C:/Users/NSDAA/CRYPTO/.cache/p6-full-closure").resolve()
def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()
def constant(tree,name):
    return ast.literal_eval(next(node for node in tree.body if isinstance(node,ast.Assign) and any(isinstance(target,ast.Name) and target.id==name for target in node.targets)).value)
def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--frozen",type=Path,required=True)
    parser.add_argument("--expected-head",required=True)
    parser.add_argument("--expected-archive-sha256",required=True)
    parser.add_argument("--expected-file-count",type=int,required=True)
    parser.add_argument("--label",required=True)
    args=parser.parse_args()
    assert re.fullmatch(r"[0-9a-f]{40}",args.expected_head)
    assert re.fullmatch(r"[0-9a-f]{64}",args.expected_archive_sha256)
    assert args.expected_file_count>0 and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,79}",args.label)
    assert not (HERE/"frozen-proof.json").exists() and not (HERE/"runner.py").exists()
    frozen=args.frozen.resolve(strict=True)
    assert CACHE in frozen.parents and (frozen/"source").is_dir()
    raw=(frozen/"manifest.json").read_bytes()
    manifest=json.loads(raw.decode("utf-8"))
    assert manifest["head"]==args.expected_head and manifest["archive_sha256"]==args.expected_archive_sha256
    assert manifest["file_count"]==args.expected_file_count==len(manifest["files"])
    assert manifest["all_git_blobs_match"] is True
    template=(HERE/"runner-template.py").read_bytes()
    tree=ast.parse(template.decode("utf-8"))
    pins=constant(tree,"PINS")
    inner=constant(tree,"CONTAINER_DRIVER").encode("utf-8")
    assert inner==(HERE/"container_driver.py").read_bytes()
    inventory=set()
    for path in (frozen/"source").rglob("*"):
        assert not path.is_symlink() and not path.is_junction()
        info=path.lstat()
        assert stat.S_ISDIR(info.st_mode) or stat.S_ISREG(info.st_mode)
        if stat.S_ISREG(info.st_mode):inventory.add(path.relative_to(frozen/"source").as_posix())
    assert inventory==set(manifest["files"])
    for name,pin in manifest["files"].items():
        assert type(name) is str and not name.startswith("/") and "\\" not in name and all(x not in {"",".",".."} for x in name.split("/"))
        target=frozen/"source"/name
        assert target.resolve().is_relative_to((frozen/"source").resolve()) and sha(target)==pin
    assert sha(frozen/"frozen.zip")==args.expected_archive_sha256
    for name,pin in pins.items():assert manifest["files"].get(name)==pin and sha(frozen/"source"/name)==pin
    test_path=frozen/"source/tests/unit/deploy/test_brain_helper_barrier.py"
    test=ast.parse(test_path.read_text(encoding="utf-8"))
    proof=json.loads((HERE/"root4-six-functions-AST.json").read_text(encoding="utf-8"))
    for row in proof:
        functions=[node for node in test.body if isinstance(node,ast.FunctionDef) and node.name==row["function"]]
        assert len(functions)==1
        assert hashlib.sha256(ast.dump(functions[0],include_attributes=False).encode()).hexdigest()==row["AST_sha256"]
    for name in ("_native_root_state_control","_native_helper_ready_control"):
        assert len([node for node in test.body if isinstance(node,ast.FunctionDef) and node.name==name])==1
    # Re-read identities after full validation before publishing any final proof.
    assert (frozen/"manifest.json").read_bytes()==raw and (HERE/"runner-template.py").read_bytes()==template
    assert sha(frozen/"frozen.zip")==args.expected_archive_sha256
    metadata={"format":"p6.root6-finalized-frozen.v1","frozen":str(frozen),"head":args.expected_head,
              "archive_sha256":args.expected_archive_sha256,"manifest_sha256":hashlib.sha256(raw).hexdigest(),
              "file_count":args.expected_file_count,"runner_sha256":hashlib.sha256(template).hexdigest(),
              "inner_sha256":hashlib.sha256(inner).hexdigest(),"critical_pins":pins,
              "root4_ast_proof_sha256":sha(HERE/"root4-six-functions-AST.json")}
    with (HERE/"runner.py").open("xb") as handle:handle.write(template)
    with (HERE/"frozen-proof.json").open("xb") as handle:handle.write((json.dumps(metadata,sort_keys=True,indent=2)+"\n").encode("utf-8"))
    command=["C:/Python314/python.exe","-I",str(HERE/"runner.py"),"--frozen",str(frozen),"--expected-head",args.expected_head,"--label",args.label]
    result={"format":"p6.root6-data-finalized.v1","status":"ACTUAL_FROZEN_DATA_FINALIZED_NOT_NATIVE","metadata":metadata,"command":command,"native":False,"Docker":False,"Git":False}
    with (HERE/"finalized-data.json").open("xb") as handle:handle.write((json.dumps(result,sort_keys=True,indent=2)+"\n").encode("utf-8"))
    print(json.dumps({"status":result["status"],"head":args.expected_head,"file_count":args.expected_file_count,"runner_sha256":metadata["runner_sha256"]}),flush=True)
if __name__=="__main__":main()
