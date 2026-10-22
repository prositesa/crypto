"""Freeze the author's offered source/static artifacts; no acceptance self-review."""
import ast
import hashlib
import json
import shutil
from pathlib import Path

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[3]
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
write=lambda p,v:p.write_bytes((json.dumps(v,indent=2)+"\n").encode())
pins=lambda b:{p.relative_to(b).as_posix():sha(p) for p in sorted(b.rglob("*")) if p.is_file()}
target="src/trader_safebox/vault/filevault.py"
test="tests/safebox/vault/test_held_index_auth.py"
source=HERE/"source"
sourcepins=json.loads((HERE/"source22-pins.json").read_bytes())
baseline=json.loads((HERE/"baseline21-pins.json").read_bytes())
assert len(sourcepins)==22 and pins(source)==sourcepins
assert len(baseline)==21 and pins(HERE/"baseline-source21")==baseline
assert set(sourcepins)-set(baseline)=={test}
assert [p for p,h in baseline.items() if sourcepins[p]!=h]==[target]
assert baseline[target]=="ecaa37a9387399d533733e5d88c644c36144858f0f87b45c146f5adc9874cca1"
final=HERE/"statics/run-1792649585443352900-check/receipt.json"
assert sha(final)=="f22761737710233115746ea31b324519ee19e22bcd9224a78ed645fe26fbcf4d"
receipt=json.loads(final.read_bytes())
assert receipt["exit"]==0 and [r["exit"] for r in receipt["proof"]["tools"]]==[0,0,0]
assert receipt["proof"]["original_HYG_scope_findings"]==[] and receipt["source22_before"]==sourcepins==receipt["source22_after"]
proof=HERE/"source-conservation-proof-r11-v2.json"
assert sha(proof)=="e88f6d8fb0ef20b68381e1e834d899a4c77357cba38d654114141ab244144c52"
assert json.loads(proof.read_bytes())["static_case_forecast_not_collected"]==28
style=HERE/"test-style-inverse-r11-v1.json"
assert sha(style)=="9bd39bea22a65dd70982b841fc18eaf73dcc6514f3184ec0f5085d9b0cc29493"
for p in (source/target,source/test):ast.parse(p.read_bytes())
frozen=HERE/"frozen-source22"
assert not frozen.exists()
shutil.copytree(source,frozen)
assert pins(frozen)==sourcepins
write(HERE/"candidate2-pins.json",{target:sourcepins[target],test:sourcepins[test]})
external_paths={
 "root_grant":HERE.parent/"held-auth-reader-cache2-root-grant-v1.json",
 "original_full_owner_design":HERE.parent/"held-transaction-owner-next-contract-worker-01a16039-v1.json",
 "accepted_kernel_runtime_union":HERE.parent/"atomic-writer-v1/fresh-runtime-union-packet-01a16039.json",
 "accepted_kernel_source_static_packet":HERE.parent/"atomic-writer-v1/source-static-preparation-packet-01a16039.json",
}
external={k:{"path":str(p.relative_to(ROOT)).replace("\\","/"),"sha256":sha(p)} for k,p in external_paths.items()}
assert external["root_grant"]["sha256"]=="f9e2762b9830b2f81ffdc7aa09dbda5548c44ae262fb5734afbdf152191b50ab"
assert external["original_full_owner_design"]["sha256"]=="f1027fe926b800c6a0800515d1a1cd2cdcffb832c136199a5c27e4c0602a4ed9"
assert external["accepted_kernel_runtime_union"]["sha256"]=="fa3583e9e79cf95bade7095ee7271f8dbf7f524958fc7d1e59b0423bf16cbe12"
write(HERE/"external-basis-pins.json",external)
evidence={p.relative_to(HERE).as_posix():sha(p) for p in sorted(HERE.rglob("*")) if p.is_file() and p.name not in {"source-static-preparation-packet-r11-v1.json","evidence-pins-r11-v1.json"}}
write(HERE/"evidence-pins-r11-v1.json",evidence)
packet={
 "kind":"AUTHOR_CACHE_HELD_AUTHENTICATED_READER_SOURCE_STATIC_PREPARATION",
 "status":"SOURCE2_STATIC_GREEN_DIFFERENT_PEER_AND_ROOT_REVIEW_REQUIRED_NO_RUNTIME_GRANT",
 "author":"r11_feasibility / SAME root claim / 01a16039",
 "exact2":[target,test],"candidate2":{p:sourcepins[p] for p in (target,test)},
 "source22_pins":{"path":"source22-pins.json","sha256":sha(HERE/"source22-pins.json"),"count":22},
 "baseline21_pins":{"path":"baseline21-pins.json","sha256":sha(HERE/"baseline21-pins.json"),"count":21},
 "frozen_source22":"frozen-source22","external_basis":external,
 "evidence_pins":{"path":"evidence-pins-r11-v1.json","sha256":sha(HERE/"evidence-pins-r11-v1.json"),"count":len(evidence)},
 "source_inverse":{"path":proof.name,"sha256":sha(proof),"whole_original_module_after_declared_extraction_inverse_exact":True,"other_original_functions_exact":27,"read_index_whole_AST_exact":True,"original_kernel_AST_exact":True},
 "test_style_inverse":{"path":style.name,"sha256":sha(style),"all75_original_assertion_nodes_as_same_ordered_atoms_preserved":True,"final_assertion_nodes":94},
 "statics":{"path":final.relative_to(HERE).as_posix(),"sha256":sha(final),"Ruff_check":0,"Ruff_format_check":0,"strict_mypy_changed2_original21_closure":0,"original_HYG_scope":[]},
 "preserved_RED":[{"path":"statics/run-1792649524712011500-check/receipt.json","sha256":sha(HERE/"statics/run-1792649524712011500-check/receipt.json"),"meaning":"Ruff18 style findings; format/strict pass, HYGempty"},{"path":"statics/run-1792649570811262800-check/receipt.json","sha256":sha(HERE/"statics/run-1792649570811262800-check/receipt.json"),"meaning":"single new nested-helper blank-line format finding; Ruff/strict pass, HYGempty"}],
 "helper_protocol":{
  "_read_authenticated_fd":"Borrow freshly-opened offset0 primary descriptor; original bounded stable read/auth tail exactly; no register/close/seek/reopen/retry. Ordinary syscall failures remain for caller's original handler.",
  "_open_authenticated_at":"Borrow already-checked parent; fixed vault.tv1 open/acquire registers into supplied owner list immediately; return reason/opened/sameFD, retaining sameFD through refusal after open. None only means no FD returned/registered. Original primary ENOENT tracking and error mapping once.",
  "_perform":"Same original pathwalk and ordinary handlers; delegate outside path try so secondary handler errors reach original public outer closure once. read_index still closes all its own FDs before return, original public AST unchanged.",
  "no_new_parent_helper":"Root grant selected original _perform pathwalk retained in place, with primary-open + borrowed-read private extraction only. The earlier fullowner draft's parent-helper suggestion remains later design."
 },
 "new_test_families":json.loads(proof.read_bytes())["new_test_families_static"],
 "new_case_forecast_not_collection":28,"functional_cases_executed":0,"product_imports_or_pytest_collection":0,
 "meaningful_oracles":["Genuine encrypted bytes/auth and selected detached opaque key holders on same retained descriptor","Original parent survives rename and primary replacement after poststat may return historical sameFD generation","Short reads authenticate exactly once; cap+1, oversize, growth, shortEOF and in-place metadata mismatch refuse before auth","Framing/key/auth/index namespace precedence and caller-owned retainedFD on failed auth","Absent/symlink/nonregular/wronguid/invalidparent fixed statuses and exact ownership","After-open ENOENT is STORAGE; caller close once","Registration MemoryError/control plus distinct close control preserves original and closes unregisteredFD once","Active read control survives distinct caller cleanup control","Public reader closes retainedFD once and has no leak on secondary error.errno failure"],
 "runtime_followup_only_after_root_and_different_peer_review":"Fresh new28 plus original reader70 is justified by changed _perform. Existing kernel53 source/AST unchanged and should not repeat without a concrete new concern. Original evidence belongs only its old epochs.",
 "limits":["Private tuples/FD integers are facts, not authentication/flock/capability authority","Future trusted native owner must retain checked parent+cooperative lock+sameoldFD through mutation","No fullowner, lock, clock, duration, nonce, transform, write/entry operation or public API/export","No latest-at-return, malicious sameUID/root isolation, rollback or powerloss guarantee","Ordinary exception closure fixed; active BaseException identity preserved through caller cleanup; arbitrary Python introspection/heap mutation is not isolated"],
 "actual_source_docs_memory_git_sync_or_policy_changes":False,"actual_SI3_or_full_project_acceptance":False,
}
write(HERE/"source-static-preparation-packet-r11-v1.json",packet)
print(json.dumps({"packet_sha256":sha(HERE/"source-static-preparation-packet-r11-v1.json"),"candidate2":packet["candidate2"],"evidence":len(evidence),"source":22,"baseline":21,"new_forecast":28,"runtime":0}))
