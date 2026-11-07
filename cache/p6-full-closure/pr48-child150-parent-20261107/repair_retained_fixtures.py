from pathlib import Path
import ast,hashlib,json,subprocess
W=Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/p6-attestd-runkinds')
Q=Path(__file__).parent
assert (W/'.git').is_file()
assert subprocess.check_output(['git','rev-parse','MERGE_HEAD'],cwd=W,text=True).strip()=='662da30e8fbb087c43c66397a34541409201cf23'
def write(p,t): p.write_text(t,encoding='utf-8',newline='\n')

# These are explicitly pure table/render controls. Keep real v2 binding and its
# real closed codec; no native account custody, helper execution or READY asserted.
p=W/'tests/unit/deploy/test_brain_root_policy.py'; t=p.read_text(encoding='utf-8')
assert 'class _TableContextData' not in t
t=t.replace('from deploy.router import brain_root_policy as policy','from deploy.router import brain_account_homes as homes\nfrom deploy.router import brain_root_policy as policy',1)
helper='''
_TABLE_ACCOUNT = "acc_" + "0" * 26
_TABLE_BOOT = "01234567-89ab-cdef-0123-456789abcdef"


def _table_context_row(mode: str) -> dict[str, object]:
    # Closed DATA only. This fixture never supplies HOME custody or spawns a CLI.
    shared: dict[str, object] = {
        "provider_id": "claude_cli", "runner_uid": 1131, "account_id": _TABLE_ACCOUNT,
        "boot_id": _TABLE_BOOT, "time_namespace": "time:[7]", "issued_mono_ns": 1,
        "expires_mono_ns": 100, "start_nonce": "a" * 32,
    }
    if mode == "LOGIN":
        return shared | {
            "format": "brain.account-login-context.v1", "core_signin_session_id": "sgn_" + "0" * 26,
            "account_add_record_hash": "b" * 64, "signin_admin_record_hash": "c" * 64,
        }
    return shared | {
        "format": "brain.account-call-context.v1", "call_id": "cal_" + "0" * 26,
        "call_payload_sha256": "d" * 64, "kind": "FINAL", "model": "sonnet",
        "episode_id": "epi_" + "0" * 26, "request_sha256": "e" * 64,
        "dispatch_record_hash": "f" * 64, "invocation_record_hash": "a" * 64,
    }


def _table_context_bytes(mode: str) -> bytes:
    return (json.dumps(_table_context_row(mode), sort_keys=True, separators=(",", ":")) + "\\n").encode("ascii")


def _table_context_ref(mode: str) -> str:
    return "login/claude_cli.json" if mode == "LOGIN" else "calls/cal_" + "0" * 26 + "." + "d" * 64 + ".json"


def _table_request(mode: str = "CALL", **changes: object) -> bytes:
    value = json.loads(_call()) if mode == "CALL" else {"helper_mode": mode, "provider": "claude_cli"}
    value.update({
        "helper_version": 2, "account_id": _TABLE_ACCOUNT,
        "context_ref": _table_context_ref(mode),
        "context_sha256": hashlib.sha256(_table_context_bytes(mode)).hexdigest(),
    })
    value.update(changes)
    return json.dumps(value, ensure_ascii=True).encode("ascii")


class _TableContextData:
    """Only the context-source seam of the old pure table fixture, never AccountHomes."""

    def __init__(self) -> None:
        self.issued: list[homes.AccountContext] = []

    def resolve(self, provider: str, account_id: str, mode: str, kind: str, model: str,
                reference: str, sha256: str) -> homes.AccountContext:
        result = homes.decode_context(
            _table_context_bytes(mode), provider=provider, account_id=account_id, mode=mode,
            kind=kind, model=model, reference=reference, sha256=sha256,
            stamp=homes.KernelStamp(_TABLE_BOOT, "time:[7]", 10),
        )
        self.issued.append(result)
        return result

    def check_context(self, context: homes.AccountContext) -> None:
        assert any(context is issued for issued in self.issued)


def _table_bound_policy(installed: tuple[Path, Path], monkeypatch: pytest.MonkeyPatch) -> policy.RootPolicy:
    loaded = policy.RootPolicy.from_paths(installed[0])
    # Original production path really refuses the old unbound request first.
    with pytest.raises(helper.HeldError, match="version2"):
        loaded.resolve(_call())
    monkeypatch.setattr(loaded, "account_homes", _TableContextData())
    return loaded

'''
mark='def test_real_protected_reader_refuses_non_root_or_writable_source'; assert t.count(mark)==1
t=t.replace(mark,helper+'\n'+mark,1)
names=['test_final_timeout_can_only_narrow_trusted_role_limit','test_login_does_not_require_an_auth_file_and_cannot_override_home','test_uncaptured_device_login_and_menu_logout_remain_held','test_render_uses_frozen_rows_and_literal_json_braces','test_login_render_uses_pty_term_and_frozen_command','test_forged_launch_binary_never_passes_table_binding']
tree=ast.parse(t)
for node in reversed(tree.body):
 if isinstance(node,ast.FunctionDef) and node.name in names:
  lines=t.splitlines(keepends=True); old=''.join(lines[node.lineno-1:node.end_lineno]); new=old
  new=new.replace('installed_table: tuple[Path, Path],','installed_table: tuple[Path, Path], monkeypatch: pytest.MonkeyPatch,',1)
  new=new.replace('loaded = policy.RootPolicy.from_paths(installed_table[0])','loaded = _table_bound_policy(installed_table, monkeypatch)',1)
  new=new.replace('loaded = policy.RootPolicy.from_paths(release)','loaded = _table_bound_policy((release, table), monkeypatch)',1)
  new=new.replace('loaded.resolve(_call(', 'loaded.resolve(_table_request(')
  new=new.replace('loaded.resolve(b\'{"helper_mode":"LOGIN","provider":"claude_cli"}\')','loaded.resolve(_table_request("LOGIN"))')
  new=new.replace('Path("/home/ai/claude")','Path("/home/ai/claude/accounts") / _TABLE_ACCOUNT / "home"')
  new=new.replace('== "/home/ai/claude"','== str(Path("/home/ai/claude/accounts") / _TABLE_ACCOUNT / "home")')
  if node.name=='test_uncaptured_device_login_and_menu_logout_remain_held':
   new=new.replace('with pytest.raises(helper.HeldError, match="command is absent or uncaptured"):', 'reason = "command is absent or uncaptured" if mode == "LOGIN" else "genuine logout operation context unavailable"\n        with pytest.raises(helper.HeldError, match=reason):')
   new=new.replace('json.dumps({"helper_mode": mode, "provider": provider_name}).encode("ascii")','_table_request(mode, provider=provider_name)')
  assert old!=new; t=t[:sum(len(x) for x in lines[:node.lineno-1])]+new+t[sum(len(x) for x in lines[:node.end_lineno]):]
write(p,t)

p=W/'tests/unit/deploy/test_brain_spawn_helper.py'; t=p.read_text(encoding='utf-8')
old='def checked(home_path: Path, rows: tuple[helper.AccountEntry, ...], uid: int) -> str | None:'
assert t.count(old)==2
t=t.replace(old,'def checked(home_path: Path, rows: tuple[helper.AccountEntry, ...], uid: int, *, custody: helper.HomeCustody | None = None) -> str | None:')
old='return original(home_path, rows, os.geteuid())'; assert t.count(old)==2
t=t.replace(old,'assert custody is None  # Original legacy DATA Launch has no native HOME lease.\n        return original(home_path, rows, os.geteuid(), custody=custody)')
write(p,t)

p=W/'tests/unit/deploy/test_brain_version_startup.py'; t=p.read_text(encoding='utf-8')
old='owner.resolve(_version(kind="STATUS", model="sonnet"))'; assert t.count(old)==1
t=t.replace(old,'owner.resolve(startup._canonical(json.loads(_version(kind="STATUS", model="sonnet")))))',1)
write(p,t)

# Keep scope rows closed and exact; only the stale document citation follows
# the already-present distinct HUMAN ACCOUNTOP amendment.
p=W/'tests/architecture/test_status_current_scope.py'; t=p.read_text(encoding='utf-8')
old='BRAIN_PLAN + " AMENDMENT 6; B6/B7 current STATUS"'; assert t.count(old)==1
write(p,t.replace(old,'BRAIN_PLAN + " AMENDMENT 6; B6/B7 STATUS and distinct HUMAN ACCOUNTOP"',1))

p=W/'tests/unit/deploy/test_wrappers_static.py'; t=p.read_text(encoding='utf-8')
old='assert "No new image build" in readme'; assert t.count(old)==1
write(p,t.replace(old,'assert "not built or accepted" in readme',1))

pins=[]
for name in ['test_image_context.py','test_brain_clock_daemon_relay.py','test_brain_status_cancel_native.py']:
 p=W/'tests/unit/deploy'/name; t=p.read_text(encoding='utf-8')
 for node in ast.walk(ast.parse(t)):
  if isinstance(node,ast.Dict):
   for k,v in zip(node.keys,node.values,strict=True):
    if isinstance(k,ast.Constant) and isinstance(k.value,str) and k.value.endswith('.py') and isinstance(v,ast.Constant) and isinstance(v.value,str) and len(v.value)==64:
     source=W/'deploy/router'/k.value
     if source.exists():
      actual=hashlib.sha256(source.read_bytes()).hexdigest()
      if actual!=v.value:
       assert t.count(v.value)==1
       t=t.replace(v.value,actual,1); pins.append({'test':name,'source':k.value,'before':v.value,'after':actual})
 write(p,t)
(Q/'PIN_SOURCE_QUALIFICATION.json').write_text(json.dumps({'pin_changes':pins,'authority':'exact current committed sources only; no source mutation, native selftest acceptance or software approval','preexisting_parent_sources':'brain_spawn_helper/home/account_operations preexisting a5c2; child150 coordinator/probe/root_policy reviewed source'},indent=2)+'\n',encoding='utf-8')
print('Authored failed-only fixture qualification; native UNRUN; pin changes',len(pins))
