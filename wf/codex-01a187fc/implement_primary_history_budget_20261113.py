from pathlib import Path
from datetime import datetime, timezone
import ast
import hashlib
import json
import os
import subprocess

R=Path('C:/Users/NSDAA/CRYPTO'); W=R/'.claude/worktrees/wf_716d3a0b-6d1-1'
E=R/'.cache/claude-85437152/p5-primary-receiver/r6-native-history-budget-v1'
assert not E.exists()
env=dict(os.environ,GIT_OPTIONAL_LOCKS='0')
def git(root,*args):return subprocess.run(['git','-c','core.fsmonitor=false',*args],cwd=root,env=env,check=True,capture_output=True).stdout
assert git(W,'rev-parse','HEAD').decode().strip()=='5655948fe267b7a15f51e2bbaebe38d46c0c3487'
assert not git(W,'diff','--name-only','--','.',' :(exclude)deploy/router/bootstrap.toml'.strip())
assert not git(W,'diff','--cached','--name-only')
stamp=datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')
claim=f'ANSWER {stamp} TO ROOT: SoleRoot claims R6 S4 FIRST bounded native_flat_history deadline entry on SAME PRIMARY5655948/0ea. Effective R6 section7 accepted design89877738/Root decisions5e4ca and original H A/B terminal baseline reused; original default no-deadline constructor behavior remains. Scope only primary typed read-deadline factory, optional native history read budget, and genuine existing fresh-bootstrap controls. Remaining S4 loop checkpoints/production-size cost and actual R6 stages remain explicit debt. No duplicate full H/native21 or Source donor/fixture-ready workaround.\n'
def add_now(root,note):
    h=root/'docs/HANDOFF.md';raw=h.read_bytes();s=raw.decode('utf-8').replace('\r\n','\n');anchor='## Now (current entries only)\n';assert s.count(anchor)==1;assert h.read_bytes()==raw;h.write_bytes(s.replace(anchor,anchor+'\n'+note,1).encode('utf-8'))
add_now(R,claim);git(R,'diff','--check','--','docs/HANDOFF.md');git(R,'add','--','docs/HANDOFF.md');git(R,'commit','-m','Claim R6 native history deadline entry in original primary branch');git(R,'push','origin','main')
E.mkdir()
paths=['src/trader/store/repos/paper.py','src/trader/store/repos/paper_risk.py','tests/unit/service/test_native_paper_fresh_bootstrap.py']
original={name:(W/name).read_bytes() for name in paths}
for name,raw in original.items():(E/(name.replace('/','__')+'.before.txt')).write_bytes(raw)
texts={name:raw.decode('utf-8') for name,raw in original.items()}
name=paths[1];s=texts[name]
anchor='class PaperPrimaryEffectRefusedError(RepositoryConflictError):'
assert s.count(anchor)==1
s=s.replace(anchor,'class NativePaperPrimaryReadDeadlineError(RepositoryConflictError):\n    """The original physical Writer history read exceeded its absolute horizon."""\n\n\n'+anchor,1)
texts[name]=s
name=paths[0];s=texts[name]
anchor='    PAPER_RISK_EVENT_KIND,\n    PaperConfigurationEvent,';assert s.count(anchor)==1
s=s.replace(anchor,'    PAPER_RISK_EVENT_KIND,\n    NativePaperPrimaryReadDeadlineError,\n    PaperConfigurationEvent,',1)
old='    async def native_flat_history(self) -> _NativeFlatHistory:\n'
new='''    def _primary_read_check(
        self, writer: WriterConnection, deadline_ns: int
    ) -> Callable[[], None]:
        """Restrict the original Writer read; this grants no read or completion authority."""
        self._verify_native_owner()
        if type(deadline_ns) is not int or not self.owner.audit_connection_is_owned(writer):
            raise RepositoryConflictError("PAPER_PRIMARY_ORIGINAL_READ_DEADLINE_REQUIRED")
        clock = self.owner.clock

        def check() -> None:
            if self.owner.clock is not clock or clock.monotonic_ns() >= deadline_ns:
                raise NativePaperPrimaryReadDeadlineError(
                    "PAPER_PRIMARY_PHYSICAL_READ_DEADLINE_EXPIRED"
                )

        return check

    async def native_flat_history(self, *, deadline_ns: int | None = None) -> _NativeFlatHistory:
'''
assert s.count(old)==1;s=s.replace(old,new,1)
tree=ast.parse(s);methods=[n for n in ast.walk(tree) if isinstance(n,ast.AsyncFunctionDef) and n.name=='native_flat_history'];assert len(methods)==1
reader=[n for n in methods[0].body if isinstance(n,ast.FunctionDef) and n.name=='read'];assert len(reader)==1
lines=s.splitlines(keepends=True);r=reader[0]
body=''.join(lines[r.body[0].lineno-1:r.end_lineno])
replacement='''            try:
                with (
                    nullcontext()
                    if deadline_ns is None
                    else writer.read_budget(self._primary_read_check(writer, deadline_ns))
                ):
'''+''.join('        '+line if line.strip() else line for line in body.splitlines(keepends=True))+'''            except NativePaperPrimaryReadDeadlineError:
                # A cut during capture_source is after _sync; its trust cannot survive.
                self._trust = None
                if self._risk is not None:
                    self._risk.invalidate_primary_effect_index()
                raise
'''
lines[r.body[0].lineno-1:r.end_lineno]=[replacement];s=''.join(lines)
oldtree=ast.parse(original[name].decode('utf-8'));oldmethod=next(n for n in ast.walk(oldtree) if isinstance(n,ast.AsyncFunctionDef) and n.name=='native_flat_history');oldreader=next(n for n in oldmethod.body if isinstance(n,ast.FunctionDef) and n.name=='read')
newmethod=next(n for n in ast.walk(ast.parse(s)) if isinstance(n,ast.AsyncFunctionDef) and n.name=='native_flat_history');newreader=next(n for n in newmethod.body if isinstance(n,ast.FunctionDef) and n.name=='read');assert isinstance(newreader.body[0],ast.Try);assert ast.dump(ast.Module(body=newreader.body[0].body[0].body,type_ignores=[]))==ast.dump(ast.Module(body=oldreader.body,type_ignores=[]))
texts[name]=s
name=paths[2];s=texts[name];anchor='from trader.store.repos.paper_risk import PaperRiskRepository\n';assert s.count(anchor)==1
s=s.replace(anchor,'from trader.store.repos.paper_risk import (\n    NativePaperPrimaryReadDeadlineError,\n    PaperRiskRepository,\n)\n',1)
anchor='''                            history = await paper.native_flat_history()
                            assert history.latest == (saved,)
''';assert s.count(anchor)==1
new='''                            history = await paper.native_flat_history()
                            assert history.latest == (saved,)
                            # Actual SystemClock/Writer/GR1; expiry must never return a partial cut.
                            with pytest.raises(
                                NativePaperPrimaryReadDeadlineError,
                                match=r"^PAPER_PRIMARY_PHYSICAL_READ_DEADLINE_EXPIRED$",
                            ):
                                await paper.native_flat_history(
                                    deadline_ns=rig.clock.monotonic_ns() - 1
                                )
                            assert paper._trust is None
                            journal = paper._risk
                            assert journal is not None
                            assert journal._effect_index_state == "UNTRUSTED"
                            bounded_history = await paper.native_flat_history(
                                deadline_ns=rig.clock.monotonic_ns() + FUNCTIONAL_NS
                            )
                            assert bounded_history.latest == history.latest
                            assert bounded_history.financial == history.financial
                            assert bounded_history.risk == history.risk
                            assert journal._effect_index_state == "COMPLETE"
''';s=s.replace(anchor,new,1);texts[name]=s
for name,s in texts.items():
    compile(s,name,'exec');p=W/name;assert p.read_bytes()==original[name];p.write_bytes(s.encode('utf-8'))
lesson='An optional native history read horizon must use the SAME original Writer read_budget and real Clock. Preserve the None/default read body exactly. A deadline refusal after _sync (including capture_source) invalidates both the Paper trust and effect index before rethrowing the original typed error; a later read must rebuild. No deadline or fake-ready result belongs in constructor replay.'
for name in ('AGENTS.md','docs/spec/mistakes-ledger.md'):
 p=W/name;raw=p.read_bytes();assert lesson not in raw.decode('utf-8');p.write_bytes(raw+('\n\n2026-11-13 R6 history-read deadline: '+lesson+'\n').encode('utf-8'))
add_now(W,claim+'SOURCE WIP: original optional history budget and genuine fresh-bootstrap expiry/rebuild controls written; not yet static/runtime qualified.\n')
report={'status':'SOURCE_WIP_NOT_QUALIFIED','base':'5655948fe267b7a15f51e2bbaebe38d46c0c3487','original_history_read_body_AST_exact':True,'scope':'R6 S4 first entry only; no loop/census/lifecycle/QUERY implementation claim','inputs':{name:hashlib.sha256(raw).hexdigest() for name,raw in original.items()},'after':{name:hashlib.sha256((W/name).read_bytes()).hexdigest() for name in paths},'remaining':['Current static and genuine control execution','Remaining R6 S4 explicit loop checkpoints and production-size costs','Integrated review and full phase acceptance']}
(E/'SOURCE_WIP.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
print(json.dumps(report),flush=True)
for args in ([str(R/'.venv/Scripts/ruff.exe'),'check',*paths],[str(R/'.venv/Scripts/ruff.exe'),'format','--check',*paths]):
    done=subprocess.run(args,cwd=W,capture_output=True);name='RUFF' if args[1]=='check' else 'FORMAT';(E/(name+'.stdout')).write_bytes(done.stdout);(E/(name+'.stderr')).write_bytes(done.stderr);print(name,done.returncode,done.stdout.decode('utf-8')[-3000:],done.stderr.decode('utf-8')[-1000:]);
    if done.returncode:raise SystemExit(done.returncode)
