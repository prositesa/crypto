from pathlib import Path
import hashlib,json
R=Path(r'C:/Users/NSDAA/CRYPTO');W=R/'.claude/worktrees/p6-current-status-startup'
E=R/'.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1/root-safebox-fixture1-qualification-v1/unconfirmed2/observation-source-v1'
p=W/'tests/safebox/attestd/test_current_status_native_execution.py';before=p.read_bytes();sha=lambda v:hashlib.sha256(v).hexdigest();assert sha(before)=='ecfd5ed6e5279c17c1d4908ad6cd18f9fca929327aa370bb932c92287fef2d31'
old='''        except BaseException:
            primary.add_note("native fixture RPC observation failed")
            raise primary from None
'''
new='''        except BaseException as secondary:
            primary.add_note("native fixture RPC observation failed")
            if secondary is primary:
                raise
            raise primary from None
'''
text=before.decode('utf-8');assert text.count(old)==1;after=text.replace(old,new,1).encode('utf-8');assert p.read_bytes()==before;p.write_bytes(after);(E/'AFTER_REFINEMENT.py').write_bytes(after)
script=(R/'_wf/codex-01a187fc/static_safebox_rpc_observation_source1_20261113.py').read_text(encoding='utf-8')
script=script.replace('57f49a4a3e4ba0865048815098218da8476f16ea52e5a13000b34b17a20b6fb9',sha(after)).replace("E/'static-001'","E/'static-002'").replace("E/'AFTER_FORMAT.py'","E/'AFTER_FORMAT_002.py'").replace("E/'format.stdout'","E/'format_002.stdout'").replace("E/'format.stderr'","E/'format_002.stderr'")
out=R/'_wf/codex-01a187fc/static_safebox_rpc_observation_source1_v2_20261113.py';out.write_text(script,encoding='utf-8',newline='\n')
print(json.dumps({'before':sha(before),'after':sha(after),'static_script':str(out)},indent=2))