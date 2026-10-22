"""Source/AST-only follow-up for AW_R11_01; no product execution."""
import ast
from copy import deepcopy
import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
dump = lambda n: ast.dump(n,include_attributes=False)
current = HERE/"source/src/trader_safebox/vault/filevault.py"
before = HERE/"history/source-epoch0001/filevault.py"
reader = HERE.parent/"authenticated-reader-v1/source/src/trader_safebox/vault/filevault.py"
assert sha(current)=="ecaa37a9387399d533733e5d88c644c36144858f0f87b45c146f5adc9874cca1"
assert sha(before)=="b8110c1b01f93d455ee354da3150d0bd42be309952de6a5b83e7235f767969c7"
assert sha(reader)=="6f565b048f1b230664037a5da646942ec02ceefb5a970b60236b0486229302de"
new_tree,old_tree,reader_tree = [ast.parse(p.read_bytes()) for p in (current,before,reader)]
normalized = deepcopy(new_tree)
width = next(n for n in normalized.body if isinstance(n,ast.Assign) and isinstance(n.targets[0],ast.Name) and n.targets[0].id=="_TEMP_TOKEN_HEX_CHARS")
assert isinstance(width.value,ast.Constant) and width.value.value==16
normalized.body.remove(width)
shape = next(n for n in normalized.body if isinstance(n,ast.FunctionDef) and n.name=="_write_shape")
class TokenWidth(ast.NodeTransformer):
    def visit_Name(self,node):
        return ast.Constant(value=16) if node.id=="_TEMP_TOKEN_HEX_CHARS" else node
shape = TokenWidth().visit(shape)
index = next(i for i,n in enumerate(normalized.body) if isinstance(n,ast.FunctionDef) and n.name=="_write_shape")
normalized.body[index]=shape
reason = next(n for n in normalized.body if isinstance(n,ast.FunctionDef) and n.name=="_write_os_reason")
handler = next(n for n in ast.walk(reason) if isinstance(n,ast.ExceptHandler))
assert len(handler.body)==1 and isinstance(handler.body[0],ast.Return) and handler.body[0].value.value=="STORAGE"
handler.body=[ast.Pass()]
replace = next(n for n in normalized.body if isinstance(n,ast.FunctionDef) and n.name=="_replace_complete_at")
outer = next(n for n in replace.body if isinstance(n,ast.Try))
assert len(outer.body)==1 and isinstance(outer.body[0],ast.Try)
inner = outer.body[0]
assert inner.orelse==inner.finalbody==[]
assert [h.type.id for h in inner.handlers]==["OSError","Exception"]
assert len(outer.handlers)==1 and outer.handlers[0].type.id=="BaseException"
outer.body=inner.body
outer.handlers=inner.handlers+outer.handlers
assert dump(normalized)==dump(old_tree)
reader_inverse = deepcopy(new_tree)
last_reader = max(i for i,n in enumerate(reader_inverse.body) if isinstance(n,ast.FunctionDef) and n.name=="read_index")
reader_inverse.body=reader_inverse.body[:last_reader+1]
for node in list(reader_inverse.body):
    if isinstance(node,ast.ImportFrom) and node.module=="dataclasses":
        assert [n.name for n in node.names]==["dataclass","field"]
        reader_inverse.body.remove(node)
    elif isinstance(node,ast.ImportFrom) and node.module=="typing":
        assert [n.name for n in node.names]==["Literal","NamedTuple","NoReturn","cast"]
        node.names=[n for n in node.names if n.name not in {"Literal","NamedTuple"}]
assert dump(reader_inverse)==dump(reader_tree)
early = HERE/"early-source-peer-b811-r11-v1.json"
assert sha(early)=="cc44bba5b256d36fff9b3f40cdedc656bf67ee468dff2d0dba9389faeec83394"
out = {"status":"CLEAR_SOURCE_DELTA_ONLY_AW_R11_01_OUTER_CONTROL_REPAIR_RUNTIME_AND_FINAL_TEST_STATIC_PENDING","reviewer":"/root/r11_feasibility","source_sha256":sha(current),"old_b811_source_sha256":sha(before),"early_NON_CLEAR_sha256":sha(early),"declared_delta_inverse_whole_AST_exact":True,"declared_delta":["one immutable native token width16 name replaces literal16","ordinary errno-property Exception returns same STORAGE directly","outer BaseException handler now protects both operation and its ordinary handlers; preserves active control into cleanup"],"accepted_reader_entire_module_AST_exact_after_only_new_imports_and_append_removal":True,"reader_sha256":sha(reader),"finding_disposition":{"AW_R11_01":"SOURCE_REPAIR_CLOSED_NOT_RUNTIME_ACCEPTANCE","why":"The outer try now encloses _write_os_reason inside the OSError handler. Any process-control BaseException from that handler first marks unwinding True and is re-raised; existing cleanup suppresses its own pending control only while preserving that original active unwind."},"meaningful_two_fault_test_source_seen":"Draft test_control_from_errno_handler_survives_a_distinct_cleanup_control establishes a real owned temp, injects file-sync OSError errno getter raising retained KeyboardInterrupt, closes owned FD then raises distinct SystemExit, still unlinks owned name, and asserts original identity/ordered attempts/old primary+previous+borrowed FDs. Mutable test epoch is not pinned or credited yet.","source_findings":[],"product_imports_tools_collect_pytest_runtime":False,"final_source_static_or_adoption_clearance":False,"limits":"No new syscall/authority/auth/flock/sameUID/powerloss guarantee. Final immutable test+statics packet remains required; no old reader70/composition133 rerun.","helper_sha256":sha(Path(__file__))}
target=HERE/"ecaa-source-delta-independent-peer-r11-v1.json"
assert not target.exists()
target.write_text(json.dumps(out,indent=2)+"\n")
print(target.as_posix(),sha(target))
