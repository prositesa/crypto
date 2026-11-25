"""Bound actual readonly-invocation evidence; preserve all case/concurrency guards."""
import ast
import hashlib
import importlib.util
import inspect
import json
import sys
from pathlib import Path

C=Path('C:/Users/NSDAA/CRYPTO')
A=Path(__file__).resolve().parent
V=C/'.cache/integration/p6-core-portal-12ff-custody-01a20b61/v5-distinct-current-recovery'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def load(p,n):
 s=importlib.util.spec_from_file_location(n,p);m=importlib.util.module_from_spec(s);sys.modules[n]=m;s.loader.exec_module(m);return m
facts_path=A/'fixed5921-observation/facts.json'
assert sha(facts_path)=='1e529d76ca780213208f55100bd957f611657d92fc01e04f74ac2e6be52b5deb'
f=json.loads(facts_path.read_bytes());r=json.loads((facts_path.parent/'RESULT.json').read_bytes())
assert r['exit']==0 and r['source_held'] is True and r['tool_source_held'] is True
assert f['purpose']=='FIXED5921_READ_ONLY' and f['effects'] is False
assert f['witness_before']==f['witness_after']
assert all(x['state']=='OBSERVED' for x in f['own_observer_after'])
assert [x['process'] for x in f['own_observer_after']]==f['own_observer_before']
prior_rows=[x['process'] for x in f['witness_after'] if x['state']=='OBSERVED']+f['own_observer_before']
dedup={json.dumps(x,sort_keys=True):x for x in prior_rows}
prior={'purpose':f['purpose'],'effects':False,'source_head':'12ff07ffcd71791b1d4dc32b4490254f241fb7f4',
 'tool_head':'53273bd3d0af12ccabe84f97cc61ba5d7d422948','boot_id':f['boot_id'],
 'namespaces':f['namespaces'],'ancestry':list(dedup.values()),'fact_sha256':sha(facts_path)}
(V/'OWNED-READONLY-INVOCATION.json').write_text(json.dumps(prior,indent=2)+'\n',encoding='utf-8')
base=(V/'native_disposition_observer_evidence.py').read_text(encoding='utf-8')
new=base
old='    verifier_rows: list[dict[str, Any]] | None = None,\n) -> list[dict[str, Any]]:'
replacement='    verifier_rows: list[dict[str, Any]] | None = None,\n    readonly_invocation_rows: list[dict[str, Any]] | None = None,\n) -> list[dict[str, Any]]:'
assert new.count(old)==1;new=new.replace(old,replacement)
needle='        try:\n            require(0 < item["start_ticks"] < OWNER_BIRTH, "ROOT_PROCESS_SINCE_CASE_UNRESOLVED")'
addition='''        if readonly_invocation_rows is not None and verifier_row_matches(item, readonly_invocation_rows):
            emit("OWN_READONLY_TRANSPORT_LIFETIME_MATCH", observation_only=True, process=item)
            continue
'''
assert new.count(needle)==1;new=new.replace(needle,addition+needle)
needle='        pre_case = process_projection(\n'
addition='''        prior = self.expected.get("verified_owned_readonly_invocation")
        readonly_rows = None
        if prior is not None:
            require(
                prior["purpose"] == "FIXED5921_READ_ONLY"
                and prior["effects"] is False
                and prior["source_head"] == HEAD
                and prior["tool_head"] == "53273bd3d0af12ccabe84f97cc61ba5d7d422948"
                and prior["boot_id"] == self.expected["native_boot_id"]
                and prior["namespaces"] == self.expected["native_namespaces"],
                "OWN_READONLY_INVOCATION_CONTEXT_CHANGED",
            )
            readonly_rows = prior["ancestry"]
            # One changed-predicate control uses genuine current pidfd-backed Root rows.
            # It is not a Root-profile fixture or an execution admission certificate.
            if not getattr(self, "readonly_predicate_observed", False):
                ancestors = {item["pid"] for item in ancestry_before["processes"]}
                candidates = [item for item in processes
                    if item["pid"] not in ancestors
                    and item["start_ticks"] >= OWNER_BIRTH
                    and verifier_row_matches(item, present_verifier_rows(chain_before))]
                if candidates:
                    actual = candidates[0]
                    wanted = {key: actual[key] for key in ("pid", "ppid", "pgid", "session", "start_ticks")}
                    wanted.update(uid=actual["credentials"]["Uid"], gid=actual["credentials"]["Gid"])
                    try:
                        process_projection([actual], ancestry_before, ancestry_after, [], [])
                    except ValueError as error:
                        require(str(error) == "ROOT_PROCESS_SINCE_CASE_UNRESOLVED", "PREDICATE_CONTROL_WRONG_REFUSAL")
                    else:
                        raise ValueError("PREDICATE_CONTROL_OLD_BRANCH_DID_NOT_REFUSE")
                    require(process_projection([actual], ancestry_before, ancestry_after, [], [], [wanted]) == [],
                            "PREDICATE_CONTROL_OWN_TRANSPORT_NOT_RECOGNIZED")
                    different = dict(wanted)
                    different["start_ticks"] = OWNER_BIRTH
                    try:
                        process_projection([actual], ancestry_before, ancestry_after, [], [], [different])
                    except ValueError as error:
                        require(str(error) == "ROOT_PROCESS_SINCE_CASE_UNRESOLVED", "PREDICATE_CONTROL_DIFFERENT_LIFETIME_WRONG_REFUSAL")
                    else:
                        raise ValueError("PREDICATE_CONTROL_DIFFERENT_LIFETIME_ACCEPTED")
                    emit("OWN_READONLY_CHANGED_PREDICATE_CONTROL", actual_pidfd_row=True,
                         original_refused=True, exact_lifetime_matched=True, different_birth_refused=True)
                    self.readonly_predicate_observed = True
                else:
                    emit("OWN_READONLY_CHANGED_PREDICATE_CONTROL", state="NO_LIVE_DISTINCT_W_ROW_AT_READ_NOT_A_PASS")
'''
assert new.count(needle)==1;new=new.replace(needle,addition+needle)
old='            present_verifier_rows(chain_before),\n        )'
replacement='            present_verifier_rows(chain_before),\n            readonly_rows,\n        )'
assert new.count(old)==1;new=new.replace(old,replacement)
compile(new,'<owned-readonly-transport>','exec')
out=V/'native_disposition_owned_readonly.py';out.write_text(new,encoding='utf-8',newline='\n')
# Keep all other definitions and all original guards byte/AST held.
before=ast.parse(base);after=ast.parse(new)
changed=[]
for left,right in zip(before.body,after.body,strict=True):
 if ast.dump(left,include_attributes=False)!=ast.dump(right,include_attributes=False):changed.append(left.name)
assert changed==['process_projection','FixedDisposition'],changed
old=(V/'dispose_once.py').read_text(encoding='utf-8')
host=old.replace('RECOVER-P6-CORE-PORTAL-12FF-6D296-R2-20261125','RECOVER-P6-CORE-PORTAL-12FF-6D296-OWNREAD-20261125')
host=host.replace('output = A / "disposition"','output = A / "owned-readonly-recovery"')
host=host.replace('A / "ARCHIVE.json"','A / "ARCHIVE-OWNREAD.json"')
host=host.replace('"native_disposition.py").read_text','"native_disposition_owned_readonly.py").read_text')
host=host.replace('    expected_text = compact(json.loads(raw))',
 '''    expected = json.loads(raw)
    prior_path = A / "OWNED-READONLY-INVOCATION.json"
    require(hashlib.sha256(prior_path.read_bytes()).hexdigest() == "'''+sha(V/'OWNED-READONLY-INVOCATION.json')+'''", "OWNED_READONLY_BOUNDARY_CHANGED")
    expected["verified_owned_readonly_invocation"] = json.loads(prior_path.read_bytes())
    expected_text = compact(expected)''')
host=host.replace('require(json.loads(expected_text) == json.loads(raw), "Incident JSON compact roundtrip changed")',
 'require(json.loads(expected_text) == expected, "Incident JSON compact roundtrip changed")')
host=host.replace('A / "MANIFEST.json"','A / "MANIFEST-OWNREAD.json"')
hostpath=V/'dispose_owned_readonly_once.py';hostpath.write_text(host,encoding='utf-8',newline='\n')
m=load(hostpath,'owned_readonly_bound_host')
_,_,contract=m.bound_tool();template=m.assemble(None,contract)
manifest=json.loads((V/'MANIFEST.json').read_bytes())
manifest['native_template_sha256']=hashlib.sha256(template).hexdigest()
manifest['files']['native_disposition_owned_readonly.py']=sha(out)
manifest['files']['OWNED-READONLY-INVOCATION.json']=sha(V/'OWNED-READONLY-INVOCATION.json')
(V/'MANIFEST-OWNREAD.json').write_text(json.dumps(manifest,indent=2)+'\n',encoding='utf-8')
proof={'changed_definitions':changed,'native_owner_sha256':sha(out),'host_sha256':sha(hostpath),
 'actual_invocation_fact_sha256':sha(facts_path),'template_sha256':manifest['native_template_sha256'],
 'unchanged_native_files':{p:sha(V/p) for p in ['native_readonly_probe.py','native_prefix_retirement.py','namespace_mechanics.py','native_namespace_geometry.py','native_current_resources.py','native_run_current.py']},
 'root_kills_or_static_pid_exemption':False,'original_casegroup_nonroot_unknown_before_match':True,
 'independent_review_debt':'one final integrated review; pending is nonblocking'}
(V/'OWNREAD-DELTA.json').write_text(json.dumps(proof,indent=2)+'\n',encoding='utf-8')
print(json.dumps(proof))
