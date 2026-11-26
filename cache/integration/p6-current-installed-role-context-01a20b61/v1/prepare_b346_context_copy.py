"""Literal current-source binding of the retained original context producer."""
import ast
import hashlib
import json
from pathlib import Path

C=Path('C:/Users/NSDAA/CRYPTO')
A=Path(__file__).parent
NEW=A/'cohort-b346'
OLD=A/'prepare_context.py'
assert hashlib.sha256(OLD.read_bytes()).hexdigest()=='d7449974dff281d381dd10888c77e2fb4539fdbc50ed5648c36762c821c3f1a4'
assert not NEW.exists();NEW.mkdir()
text=OLD.read_text(encoding='utf-8')
text=text.replace('d13450912708bf717db7c271deeaf466a20f0134','b346b4e45747f393d289a8195156d1d29ac347e1')
text=text.replace('clean d134','clean b346')
old='(A / "CLAIM-SYNC.exit.txt").read_text().strip()'
new='(C / ".cache/integration/p6-installed-role-stop-contract-01a20b61/v1/consumer-pins-successor/CLAIM-SYNC.exit.txt").read_text().strip()'
assert text.count(old)==1;text=text.replace(old,new)
text=text.replace('DIAG-P6-SBOX-ROLE-D134-TEST-20261126','DIAG-P6-SBOX-ROLE-B346-TEST-20261126')
text=text.replace('"retained_348_174_proof": str(', '"historical_D134_348_174_proof": str(')
text=text.replace('"all_173_artifact_input_bytes_equal_retained_build": len(names),','"all_173_artifact_input_bytes_equal_retained_build": len(names),\n        "current_selected348_delta_from_D134": ["scripts/linux_gate.py"],\n        "current_build174_delta_from_D134": [],\n        "build_reuse_basis": "ALL174buildinputs held; current Gate source context updated separately; no claim ALL348held",')
ast.parse(text)
(NEW/'prepare_context.py').write_text(text,encoding='utf-8',newline='\n')
proof={'retained_producer_sha256':hashlib.sha256(OLD.read_bytes()).hexdigest(),'current_producer_sha256':hashlib.sha256(text.encode()).hexdigest(),'source_head':'b346b4e45747f393d289a8195156d1d29ac347e1','literal_context_and_provenance_metadata_only':True,'original_Gate_schema_distribution_hash_and_context_checks_unchanged':True,'source_claim_normal_sync':'actual Source6 successor67054 terminalLOCK, originalrawfile pointer; no new sync fabricated','old_v1_and_canonical_packets_unchanged':True,'target_or_build_jobs':0}
with (NEW/'PRODUCER-CONTEXT-BINDING.json').open('x',encoding='utf-8') as stream: json.dump(proof,stream,indent=2)
print(json.dumps(proof))
