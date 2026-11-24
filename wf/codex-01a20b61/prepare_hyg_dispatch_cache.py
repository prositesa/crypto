from __future__ import annotations
import ast
import difflib
import hashlib
import json
from pathlib import Path
import subprocess

REPO=Path('C:/Users/NSDAA/CRYPTO')
OUT=REPO/'.cache/integration/p6-hyg-owner-repair-01a20b61/dispatch';OUT.mkdir(exist_ok=True)
HEADS={'root':'c7c1ca418cb48260afd7052e2ec0f19489d58fee','p5':'ec2d3cea04b76ebaba0b2b26d5803f04dc272741'}
PATHS=['src/trader/risk/native_paper.py','src/trader/risk/paper_protection.py','src/trader/sys/service/paper_financial_source.py','src/trader/sys/service/paper_protection_source.py']
SHA=lambda raw:hashlib.sha256(raw).hexdigest()
def get(head: str,path: str) -> bytes:
    return subprocess.run(['git','show',f'{head}:{path}'],cwd=REPO,stdout=subprocess.PIPE,stderr=subprocess.PIPE,check=True).stdout
def replace(text: str,before: str,after: str) -> str:
    assert text.count(before)==1,(before,text.count(before))
    return text.replace(before,after,1)

results={}
for label,head in HEADS.items():
    records={};patch=[]
    for path in PATHS:
        old=get(head,path);text=old.decode()
        if path.endswith('risk/native_paper.py'):
            if 'from collections.abc import Awaitable, Callable, Mapping' not in text:
                text=replace(text,'from collections.abc import Awaitable, Callable','from collections.abc import Awaitable, Callable, Mapping')
            text=replace(text,'_SYSTEM_ACTOR_OPERATIONS: dict[str, FunctionType] = {}','''def _journal_actor_operations() -> Mapping[str, FunctionType]:
    """Read the ordinary immutable table already owned by the completed Sys actor."""
    module = sys.modules.get("trader.sys.service.paper_order_records")
    issuer: _NativePaperJournalIssuer | None = (
        getattr(module, "_NATIVE_PAPER_JOURNAL_ISSUER", None) if module is not None else None
    )
    return MappingProxyType({}) if issuer is None else issuer.operations''')
            text=replace(text,'return _SYSTEM_ACTOR_OPERATIONS[name]','return _journal_actor_operations()[name]')
            text=replace(text,'    operations: dict[str, FunctionType]\n','    operations: Mapping[str, FunctionType]\n')
            text=replace(text,'    _SYSTEM_ACTOR_OPERATIONS.update(operations)\n','')
            text=replace(text,'        module.NativePaperOrderRecords,\n        operations,','        module.NativePaperOrderRecords,\n        MappingProxyType(operations),')
            text=replace(text,'captured = _SYSTEM_ACTOR_OPERATIONS["_journal_request"](actor, record, action, deadline_ns)','captured = _journal_actor_operations()["_journal_request"](actor, record, action, deadline_ns)')
            text=replace(text,'_SYSTEM_ACTOR_OPERATIONS["_journal_capture_current"](captured, caller=caller)','_journal_actor_operations()["_journal_capture_current"](captured, caller=caller)')
            text=replace(text,'del _make_system_execution_originals\n','')
        elif path.endswith('risk/paper_protection.py'):
            text=replace(text,'from dataclasses import dataclass\n','from dataclasses import dataclass\nfrom types import MappingProxyType\n')
            text=replace(text,'if TYPE_CHECKING:\n','if TYPE_CHECKING:\n    from collections.abc import Mapping\n')
            text=replace(text,'    operations: dict[str, FunctionType]\n','    operations: Mapping[str, FunctionType]\n')
            text=replace(text,'_ACTOR: _ProtectionIssuer | None = None','''def _protection_actor_issuer() -> _ProtectionIssuer | None:
    """The existing completed actor owns its immutable operation table."""
    module = sys.modules.get("trader.sys.service.paper_protection_records")
    issuer: _ProtectionIssuer | None = (
        getattr(module, "_NATIVE_PAPER_PROTECTION_ISSUER", None) if module is not None else None
    )
    return issuer''')
            text=replace(text,'    global _ACTOR  # noqa: PLW0603 -- Ordinary import-completion registration.\n','')
            text=replace(text,'    _ACTOR = _ProtectionIssuer(\n','    return _ProtectionIssuer(\n')
            text=replace(text,'        {name: getattr(module, name) for name in names},\n','        MappingProxyType({name: getattr(module, name) for name in names}),\n')
            text=replace(text,'    return _ACTOR\n','')
            text=replace(text,'    if _ACTOR is None or not isinstance(captured.actor(), _ACTOR.actor):','    issuer = _protection_actor_issuer()\n    if issuer is None or not isinstance(captured.actor(), issuer.actor):')
            text=replace(text,'        return _ACTOR.operations[name]','        return issuer.operations[name]')
            text=replace(text,'    if _ACTOR is None:\n','    issuer = _protection_actor_issuer()\n    if issuer is None:\n')
            text=replace(text,'    return _ACTOR.operations[name]','    return issuer.operations[name]')
        elif path.endswith('sys/service/paper_financial_source.py'):
            if 'from collections.abc import Awaitable, Callable, Mapping' not in text:
                text=replace(text,'from collections.abc import Awaitable, Callable','from collections.abc import Awaitable, Callable, Mapping')
            text=replace(text,'_FUNDING = dict(_OWNER_METHODS)','_FUNDING = _OWNER_METHODS')
            text=replace(text,') -> tuple[_ActorOwner, ExecEngine, dict[str, FunctionType]]:',') -> tuple[_ActorOwner, ExecEngine, Mapping[str, FunctionType]]:')
            text=replace(text,'"tuple[_ActorOwner, ExecEngine, dict[str, FunctionType]]", protection','"tuple[_ActorOwner, ExecEngine, Mapping[str, FunctionType]]", protection')
        else:
            text=replace(text,'if TYPE_CHECKING:\n','if TYPE_CHECKING:\n    from collections.abc import Mapping\n')
            text=replace(text,') -> tuple[object, ExecEngine, dict[str, FunctionType]] | None:',') -> tuple[object, ExecEngine, Mapping[str, FunctionType]] | None:')
        after=text.encode();ast.parse(after,filename=path)
        before_path=OUT/label/'before'/path;before_path.parent.mkdir(parents=True,exist_ok=True);before_path.write_bytes(old)
        candidate=OUT/label/'source'/path;candidate.parent.mkdir(parents=True,exist_ok=True);candidate.write_bytes(after)
        records[path]={'before_sha256':SHA(old),'after_sha256':SHA(after)}
        patch.append(''.join(difflib.unified_diff(old.decode().splitlines(True),text.splitlines(True),fromfile='a/'+path,tofile='b/'+path)))
    patch_path=OUT/label/'READONLY_DISPATCH_FUNDING_DELETE.patch';patch_path.write_bytes(''.join(patch).encode())
    results[label]={'head':head,'files':records,'patch':str(patch_path),'patch_sha256':SHA(patch_path.read_bytes())}
(OUT/'PREPARATION.json').write_bytes((json.dumps({'status':'CACHE_CONCRETE_READONLY_EXISTING_ISSUER_TABLE_PROPOSAL_AST_ONLY_RUNTIME_UNRUN','variants':results,'all_source_writes_CACHE_only':True,'no_new_marker_proxy_seal_or_registry':True,'owner':'existing completed frozen Sys issuer objects retain immutable operation maps; missing composition remains unavailable','FUNDING':'reuse existing immutable _OWNER_METHODS literal map; no copy or new callback','Delete':'only remove unneeded private factory-name deletion; factory/closure/actual execution-body bytes unchanged','consumer_type_changes_only':['financial _economic_actor return+existing cast type read-only Mapping','protection actor_operations return Mapping'],'pending':['Ruff/format/strictMypy + whole-body inverses and consumer/lifecycle proof','P5 explicit ownership release + Root claim and SAME actual contextual review before tracked changes','Official genuine Linux owner/Task/lease/FULL/cleanup controls; runtimeUNRUN']},indent=2,sort_keys=True)+'\n').encode())
print(json.dumps({'status':'CACHE_AST_ONLY','paths':len(PATHS),'variants':{k:v['patch_sha256'] for k,v in results.items()}}))
