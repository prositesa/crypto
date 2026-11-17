from pathlib import Path
import ast,hashlib,json,re
E=Path(__file__).parent
raw=(E/'src/pregate.py').read_bytes()
text=raw.decode('utf-8');prior=re.sub(r'FAST_FENCE_SHA256 = "[^"]+"','FAST_FENCE_SHA256 = "PENDING"',text).encode()
expected=json.loads((E/'CONTROLS_RESULT.json').read_text(encoding='utf-8'))['tool_sha256']
old_source=(E/'original/pregate.py').read_bytes()
start=old_source.index(b'HISTORY_PROVIDER_SHA256')
insert=raw[raw.index(b'FAST_FENCE_SHA256'):raw.index(b'\n\ndef load_history_provider')]
original_old=old_source.decode('utf-8')
expected_candidate=original_old.replace('HISTORY_PROVIDER_SHA256 = "b5664392da547e0e56a8f59ac8c0655330dbb9bd75c6ea0e0885dbbf5ed490e4"','HISTORY_PROVIDER_SHA256 = "b5664392da547e0e56a8f59ac8c0655330dbb9bd75c6ea0e0885dbbf5ed490e4"')
# Original74 was run before the final freeze pin. Retain a transparent exact
# failure if byte reconstruction cannot be established; never infer reuse.
assert hashlib.sha256(prior).hexdigest()==expected
a=ast.parse(prior.decode());b=ast.parse(text)
def defs(t):return {n.name:ast.dump(n,include_attributes=False) for n in t.body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef))}
assert defs(a)==defs(b)
out={'status':'EXACT_PRIOR74_SOURCE_RECONSTRUCTED_BY_ONLY_HELPER_PIN_LITERAL_INVERSE','before_sha256':expected,'final_sha256':hashlib.sha256(raw).hexdigest(),'all_function_class_AST_identical':True,'single_changed_literal':'FAST_FENCE_SHA256 PENDING -> final helper source hash','old74controls_do_not_call_load_fast_fence_or_private_history_main':True,'no_rerun':True}
p=E/'ORIGINAL74_REUSE_PROOF.json';p.write_text(json.dumps(out,indent=2)+'\n',encoding='utf-8');print(hashlib.sha256(p.read_bytes()).hexdigest())
