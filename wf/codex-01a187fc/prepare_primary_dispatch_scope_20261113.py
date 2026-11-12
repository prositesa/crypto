from pathlib import Path
from datetime import datetime, timezone
import ast
import difflib
import hashlib
import json
import os
import subprocess

R=Path('C:/Users/NSDAA/CRYPTO');W=R/'.claude/worktrees/wf_716d3a0b-6d1-1'
E=R/'.cache/claude-85437152/p5-primary-receiver/dispatch-owner-repair-faec-v1';E.mkdir(exist_ok=True)
env=dict(os.environ,GIT_OPTIONAL_LOCKS='0')
base=subprocess.run(['git','-c','core.fsmonitor=false','rev-parse','HEAD'],cwd=W,env=env,check=True,capture_output=True,text=True).stdout.strip();assert base=='faec6a0acd6ee5d44d6886da6493c353b6243a1e'
names=['src/trader/execution/dispatch.py','src/trader/sys/service/paper_financial_source.py','src/trader/sys/service/paper_protection_source.py','tests/unit/service/test_native_paper_economic_operation.py']
raw={name:(W/name).read_bytes() for name in names};source={name:b.decode('utf-8') for name,b in raw.items()};changed=dict(source)
def one(name,old,new):
    assert changed[name].count(old)==1,(name,old[:100]);changed[name]=changed[name].replace(old,new,1)
d,f,p,t=names
one(d,'Opaque pure-function provenance, never a caller\'s write capability.','Opaque defining-function provenance, never a caller\'s write capability.')
changed[d]=changed[d].replace('_DispatchPureRoles','_DispatchFunctionRoles')
one(d,'for name, operation in (("_bind", _bind), ("send_window", send_window))','for name, operation in (("_bind", _bind), ("send_window", send_window), ("_write", _write))')
one(f,'    _bind as _dispatch_bind,\n','    _bind as _dispatch_bind,\n    _write as _dispatch_write,\n')
one(f,'outcome.value = await operation.binding.venue.submit_order(\n                    cast("DispatchToken", operation.token),\n                    cast("OrderRequest", operation.request),\n                    deadline_ns=operation.deadline_ns,\n                )','outcome.value = await _economic_dispatch_originals()["_write"](\n                    operation.binding.venue,\n                    WriteOperation.ORDER_NEW,\n                    cast("DispatchToken", operation.token),\n                    cast("OrderRequest", operation.request),\n                    operation.deadline_ns,\n                )')
one(f,'outcome.value = await operation.binding.venue.set_leverage(\n                    cast("DispatchToken", operation.token),\n                    cast("SettingRequest", operation.request),\n                    deadline_ns=operation.deadline_ns,\n                )','outcome.value = await _economic_dispatch_originals()["_write"](\n                    operation.binding.venue,\n                    WriteOperation.LEVERAGE,\n                    cast("DispatchToken", operation.token),\n                    cast("SettingRequest", operation.request),\n                    operation.deadline_ns,\n                )')
one(f,'# before returning the two originals. The tuple itself is not authority.','# before returning the defining originals. The tuple itself is not authority.')
one(f,'if originals != {"_bind": _dispatch_bind, "send_window": send_window}:','if originals != {"_bind": _dispatch_bind, "send_window": send_window, "_write": _dispatch_write}:')
one(p,'    name = {\n        "SUBMIT_ALGO": "submit_algo",\n        "SUBMIT_ORDER": "submit_order",\n        "CANCEL_ALGO": "cancel_algo",\n        "CANCEL_ORDER": "cancel_order",\n    }[transition_operation(operation)]\n    source_module._declaration(venue, _NATIVE_FLAT_VENUE_DECLARATION)\n    original = dict(_NATIVE_FLAT_VENUE_DECLARATION[1])[name]\n    return await original(\n        venue, operation.token, operation.request, deadline_ns=operation.deadline_ns\n    )','    selected = {\n        "SUBMIT_ALGO": WriteOperation.ALGO_NEW,\n        "SUBMIT_ORDER": WriteOperation.ORDER_NEW,\n        "CANCEL_ALGO": WriteOperation.ALGO_CANCEL,\n        "CANCEL_ORDER": WriteOperation.ORDER_CANCEL,\n    }[transition_operation(operation)]\n    source_module._declaration(venue, _NATIVE_FLAT_VENUE_DECLARATION)\n    original = source_module._economic_dispatch_originals()["_write"]\n    return await original(\n        venue, selected, operation.token, operation.request, operation.deadline_ns\n    )')
one(t,'@pytest.mark.parametrize("component", ["getter", "roles", "holder"])','@pytest.mark.parametrize("component", ["getter", "roles", "holder", "write_function", "write_code"])')
one(t,'    """Pure provenance in an isolated process, no Runtime/approval/FULL grant."""','    """Defining provenance in an isolated process, no Runtime/approval/FULL grant."""')
one(t,'original_holder = defining._DISPATCH_BINDING_ORIGINALS\n','original_holder = defining._DISPATCH_BINDING_ORIGINALS\noriginal_write = defining._write\noriginal_write_code = original_write.__code__\n')
one(t,'else:\n    defining._DISPATCH_BINDING_ORIGINALS = object.__new__(type(original_holder))\nfrom trader.sys.service','elif COMPONENT == "holder":\n    defining._DISPATCH_BINDING_ORIGINALS = object.__new__(type(original_holder))\nelif COMPONENT == "write_function":\n    defining._write = donated\nelse:\n    original_write.__code__ = donated.__code__\nfrom trader.sys.service')
one(t,'raise AssertionError("replaced pure provenance was accepted")','raise AssertionError("replaced defining provenance was accepted")')
one(t,'defining._DISPATCH_BINDING_ORIGINALS = original_holder\n# Restore','defining._DISPATCH_BINDING_ORIGINALS = original_holder\ndefining._write = original_write\noriginal_write.__code__ = original_write_code\n# Restore')
one(t,'consumer._DISPATCH_BINDING_ORIGINALS = original_holder\nrestored','consumer._DISPATCH_BINDING_ORIGINALS = original_holder\nconsumer._dispatch_write = original_write\nrestored')
one(t,'assert restored["send_window"] is defining.send_window\n','assert restored["send_window"] is defining.send_window\nassert restored["_write"] is defining._write\n')
diff=[];pins={}
for name in names:
    ast.parse(changed[name]);assert (W/name).read_bytes()==raw[name]
    for folder,data in [('original',raw[name]),('candidate',changed[name].encode('utf-8'))]:
        out=E/folder/name;out.parent.mkdir(parents=True,exist_ok=True);out.write_bytes(data)
    diff.extend(difflib.unified_diff(source[name].splitlines(keepends=True),changed[name].splitlines(keepends=True),fromfile='a/'+name,tofile='b/'+name))
    pins[name]={'before':hashlib.sha256(raw[name]).hexdigest(),'candidate':hashlib.sha256(changed[name].encode()).hexdigest()}
(E/'candidate.patch').write_bytes(''.join(diff).encode('utf-8'))
check=subprocess.run(['git','-c','core.fsmonitor=false','apply','--check',str(E/'candidate.patch')],cwd=W,env=env,capture_output=True);(E/'APPLY_CHECK.stdout').write_bytes(check.stdout);(E/'APPLY_CHECK.stderr').write_bytes(check.stderr);assert check.returncode==0,check.stderr
proof={'utc':datetime.now(timezone.utc).isoformat(),'base':base,'plan_sha256':hashlib.sha256((R/'.cache/p5-design/PLAN.md').read_bytes()).hexdigest(),'rule':'P5 lines518,559 only execution/dispatch calls VenueWrites; E11/E15 and amendment5 remain','paths':pins,'patch_sha256':hashlib.sha256((E/'candidate.patch').read_bytes()).hexdigest(),'status':'SOURCE_CANDIDATE_AST_AND_APPLY_CHECK_ONLY','runtime':'UNRUN','original_dispatch_write_body':'UNCHANGED','grants_or_scanner_changed':False,'authority':'Original Source operation/custody/venue/task/token/deadline before same existing dispatcher; no additional TX2 or permission. Protection route also moved from captured venue function to same dispatcher.'}
(E/'PREPARATION.json').write_text(json.dumps(proof,indent=2)+'\n',encoding='utf-8');print(json.dumps(proof))
