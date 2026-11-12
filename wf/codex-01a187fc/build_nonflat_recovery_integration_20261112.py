"""Generate exact-base integration hunks; never edit another owner's checkout."""
import ast
import difflib
import hashlib
import json
import subprocess
from pathlib import Path

ROOT = Path('C:/Users/NSDAA/CRYPTO')
BASE = '04e44aca2cf5d8800bfcb067523dabd0cea14058'
OUT = ROOT / '.cache/p6-full-closure/native-execution-prerequisites-20261107/native-paper-entry-preflight-v1/initial-s9-source-v1/nonempty-recovery-v1/nonflat-recovery-v1/claude-integration-v2'
PATHS = ('src/trader/store/repos/paper.py','src/trader/sys/service/paper_financial_source.py')
OUT.mkdir(exist_ok=False)

def once(text, before, after):
    assert text.count(before)==1, before
    return text.replace(before,after,1)

def method(text, owner, name, change):
    tree=ast.parse(text)
    parents=tree.body if owner is None else next(node for node in tree.body if isinstance(node,ast.ClassDef) and node.name==owner).body
    hits=[node for node in parents if isinstance(node,(ast.FunctionDef,ast.AsyncFunctionDef)) and node.name==name]
    assert len(hits)==1
    node=hits[0];lines=text.splitlines(keepends=True)
    old=''.join(lines[node.lineno-1:node.end_lineno]);new=change(old)
    result=''.join(lines[:node.lineno-1])+new+''.join(lines[node.end_lineno:]);ast.parse(result)
    return result

def import_census(text):
    return once(text,'if TYPE_CHECKING:\n','if TYPE_CHECKING:\n    from trader.store.repos.paper_protection import NativePaperProtectionCensus\n')

def store(text):
    text=import_census(text)
    text=method(text,None,'_make_native_operating_recovery_completion',lambda body:once(body,'            "_joined_flat_census",\n','            "_joined_flat_census",\n            "_nonflat_covers",\n            "_nonflat_primary_join",\n            "_nonflat_open_cover",\n            "_nonflat_positions",\n            "_joined_nonflat_census",\n'))
    def read(body):
        body=once(body,'        NativePaperMachineSnapshot, tuple[PaperPrimaryEffectDebt, ...], tuple[DispatchKey, ...]\n','        NativePaperMachineSnapshot, tuple[PaperPrimaryEffectDebt, ...], tuple[DispatchKey, ...],\n        NativePaperProtectionCensus,\n')
        body=once(body,'        self._check_native_operating_recovery(writer, history, repository, machine, effects, result)\n        return machine, effects, result\n','        protection = self._read_native_protection_census(writer)\n        self._check_native_operating_recovery(\n            writer, history, repository, machine, effects, result, protection\n        )\n        return machine, effects, result, protection\n')
        return body
    text=method(text,'PaperRepository','_read_native_operating_recovery',read)
    def check(body):
        body=once(body,'        expected_unresolved: tuple[DispatchKey, ...],\n','        expected_unresolved: tuple[DispatchKey, ...],\n        expected_protection: NativePaperProtectionCensus | None = None,\n')
        body=once(body,'        digest = journal.current_digest(writer)\n','        protection = self._recheck_native_protection_census(writer)\n        if expected_protection is not None and protection != expected_protection:\n            raise RepositoryConflictError("PAPER_RECOVERY_PROTECTION_CENSUS_CHANGED")\n        digest = journal.current_digest(writer)\n')
        return body
    return method(text,'PaperRepository','_check_native_operating_recovery',check)

def source(text):
    text=import_census(text)
    def issue(body):
        body=once(body,'            tuple[DispatchKey, ...],\n','            tuple[DispatchKey, ...],\n            NativePaperProtectionCensus,\n')
        body=once(body,'        writer, machine, effects, unresolved = read_result\n','        writer, machine, effects, unresolved, protection = read_result\n')
        body=once(body,'            unresolved,\n            now,\n','            unresolved,\n            now,\n            protection,\n')
        guard='        paper = _paper(binding)\n        cover_kind = _economic_store_method(paper, "_native_protection_cover_type")(paper)\n        if paper_recovery.Cover is not cover_kind:\n            raise NativePaperFinancialUnavailableError("PAPER_RECOVERY_ORIGINAL_COVER_KIND_REQUIRED")\n'
        return once(body,'        candidate = operations.cut(*arguments, b"", pending.deadline_ns)\n',guard+'        candidate = operations.cut(*arguments, b"", pending.deadline_ns)\n')
    text=method(text,'NativePaperFinancialSource','_issue_operating_cut',issue)
    def read(body):
        body=once(body,'            tuple[DispatchKey, ...],\n','            tuple[DispatchKey, ...],\n            NativePaperProtectionCensus,\n')
        body=once(body,'            machine, effects, unresolved = _economic_store_method(\n','            machine, effects, unresolved, protection = _economic_store_method(\n')
        body=once(body,'            return writer, machine, effects, unresolved\n','            return writer, machine, effects, unresolved, protection\n')
        body=once(body,'        writer, machine, effects, unresolved = await paper.owner.run(read)\n','        writer, machine, effects, unresolved, protection = await paper.owner.run(read)\n')
        return once(body,'            self, pending, history, (writer, machine, effects, unresolved), before\n','            self, pending, history, (writer, machine, effects, unresolved, protection), before\n')
    text=method(text,'NativePaperFinancialSource','_read_operating_recovery',read)
    def unit(body):
        body=once(body,'            captured.observation.unresolved_dispatches,\n','            captured.observation.unresolved_dispatches,\n            captured.observation.protection,\n')
        guard='        cover_kind = _economic_store_method(paper, "_native_protection_cover_type")(paper)\n        if paper_recovery.Cover is not cover_kind:\n            raise NativePaperFinancialUnavailableError("PAPER_RECOVERY_ORIGINAL_COVER_KIND_REQUIRED")\n'
        return once(body,'        unit = operations.prepare(captured)\n',guard+'        unit = operations.prepare(captured)\n')
    return method(text,'NativePaperFinancialSource','operating_state_unit',unit)

parts=[];proof={}
for name,change in zip(PATHS,(store,source),strict=True):
    raw=subprocess.run(['git','show',BASE+':'+name],cwd=ROOT,check=True,capture_output=True).stdout
    original=raw.decode('utf-8');candidate=change(original)
    compile(candidate,name,'exec')
    for category,value in [('original',raw),('candidate',candidate.encode('utf-8'))]:
        p=OUT/category/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(value)
    proof[name]={'base_sha256':hashlib.sha256(raw).hexdigest(),'candidate_sha256':hashlib.sha256(candidate.encode()).hexdigest()}
    parts.extend(difflib.unified_diff(original.splitlines(keepends=True),candidate.splitlines(keepends=True),fromfile='a/'+name,tofile='b/'+name))
patch=''.join(parts).encode('utf-8');(OUT/'integration.patch').write_bytes(patch)
(OUT/'PROOF.json').write_text(json.dumps({'base':BASE,'files':proof,'patch_sha256':hashlib.sha256(patch).hexdigest(),'status':'SOURCE_PROPOSAL_UNAPPLIED_UNRUN','dependency':'s9_completion original protection producer and wrapper/issuer integration; WIP48a9 is not qualified','protected_file':'No physical access; not included'},sort_keys=True,indent=2)+'\n',encoding='utf-8')
print(json.dumps({'patch_sha256':hashlib.sha256(patch).hexdigest(),'files':list(proof),'status':'SOURCE_PROPOSAL_UNAPPLIED_UNRUN'},sort_keys=True))
