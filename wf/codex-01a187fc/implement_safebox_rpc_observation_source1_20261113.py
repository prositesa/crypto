from pathlib import Path
import ast,hashlib,json
R=Path(r'C:/Users/NSDAA/CRYPTO');W=R/'.claude/worktrees/p6-current-status-startup'
B=R/'.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1'
E=B/'root-safebox-fixture1-qualification-v1/unconfirmed2/observation-source-v1'
name='tests/safebox/attestd/test_current_status_native_execution.py';p=W/name
before=p.read_bytes();sha=lambda value:hashlib.sha256(value).hexdigest()
assert sha(before)=='df3aaae28884f397fd7dd30848e0ddf1792303b35036d7731f7ad6d366a597cd'
claim_path=B/'root-safebox-fixture1-qualification-v1/unconfirmed2/observation-claim-v1/CLAIM.json'
claim=json.loads(claim_path.read_text(encoding='utf-8'));assert claim['before_sha256']==sha(before)
assert not E.exists();E.mkdir();(E/'BEFORE.py').write_bytes(before)
text=before.decode('utf-8');tree=ast.parse(text)
owner=next(n for n in tree.body if isinstance(n,ast.ClassDef) and n.name=='StartupNativeStatus')
close=next(n for n in owner.body if isinstance(n,ast.FunctionDef) and n.name=='close')
helper='''    def observe_rpc_failure(self, rpc: asyncio.Task[None], primary: BaseException) -> None:
        """Attach only bounded fixture state to the exact original failure."""
        try:
            done, cancelled = rpc.done(), rpc.cancelled()
            error = rpc.exception() if done and not cancelled else None
            frames = [
                {"file": frame.f_code.co_filename, "function": frame.f_code.co_name, "line": frame.f_lineno}
                for frame in rpc.get_stack(limit=8)
            ]
            formats = {"brain.status-current.reply.v2", "brain.status-current.denied.v2"}
            observation = {
                "rpc_done": done,
                "rpc_cancelled": cancelled,
                "rpc_frames_kind": "traceback" if error is not None else "stack",
                "rpc_frames": frames,
                "rpc_exception_type": (
                    f"{type(error).__module__}.{type(error).__qualname__}"
                    if error is not None
                    else None
                ),
                "requests_count": len(self.requests),
                "root_granted": self.granted.is_set(),
                "native_present": self.pipes.native is not None,
                "reply_formats": [
                    value if value in formats else "unrecognized-format" for value in self.replies[-8:]
                ],
            }
            primary.add_note("native fixture RPC observation: " + json.dumps(observation, sort_keys=True))
        except BaseException:
            primary.add_note("native fixture RPC observation failed")
            raise primary from None

'''
lines=text.splitlines(keepends=True);index=sum(map(len,lines[:close.lineno-1]));text=text[:index]+helper+text[index:]
tree=ast.parse(text)
fn=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=='test_actual_core_denial_never_substitutes_for_unconfirmed_native_cleanup')
old=ast.get_source_segment(text,fn)
anchor='''                    ]
                finally:
                    try:
                        await rig.pipes.finish_peer(native, primary=sys.exception())'''
replacement='''                    ]
                except BaseException as primary:
                    rig.observe_rpc_failure(rpc, primary)
                    raise
                finally:
                    try:
                        await rig.pipes.finish_peer(native, primary=sys.exception())'''
assert old.count(anchor)==1
new=old.replace(anchor,replacement,1);assert text.count(old)==1;text=text.replace(old,new,1)
after=text.encode('utf-8');ast.parse(text)
assert p.read_bytes()==before;p.write_bytes(after)
(E/'AFTER_INITIAL.py').write_bytes(after)
(E/'IMPLEMENTATION.json').write_text(json.dumps({'before':sha(before),'after_initial':sha(after),'claim_sha256':sha(claim_path.read_bytes()),'scope':'one new fixture helper plus one failure-only except branch; original finally untouched'},indent=2)+'\n',encoding='utf-8',newline='\n')
print(json.dumps({'evidence':str(E),'before':sha(before),'after_initial':sha(after)},indent=2))