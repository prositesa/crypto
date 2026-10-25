"""Disposable Linux ROOT fixture for real attestd/client UIDs; never production/S09.

Do not run on the host/router. The host launcher supplies the unchanged locked gate
container and a bounded private tmpfs /run/brain. Only numeric child credentials and
fixture files are provisioned. No CLI, login, model, vendor data, peer mock or receipt mint.
"""
from __future__ import annotations

import asyncio
import hashlib
import json
import os
import select
import shutil
import socket
import stat
import struct
import subprocess
import sys
from contextlib import suppress
from dataclasses import replace
from pathlib import Path
from typing import Any

SOCKET_PATH = Path('/run/brain/attestd.sock')
PRIVATE = Path('/run/brain/.uid-route')
SOURCE = Path('/work')
CONTROLS = (
    'UID1120_1134_PIPE_FAULT_ROUTE',
    'CONTEXT_AND_ONE_USE_DENY_ONLY',
    'EOF_CLEANUP_LEASE_NO_ATTEST',
    'UID1121_REFUSED_BEFORE_REQUEST',
)
CREDENTIALS = struct.Struct('3i')


class FixtureInfra(RuntimeError):
    pass


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def emit(value: dict[str, Any], *, atomic: bool = False) -> None:
    data = (json.dumps(value, sort_keys=True, ensure_ascii=True, separators=(',', ':'))+'\n').encode('ascii')
    if atomic and len(data) > os.fpathconf(1, 'PC_PIPE_BUF'):
        raise FixtureInfra('ready record exceeds native atomic pipe bound')
    if atomic:
        if os.write(1, data) != len(data):
            raise FixtureInfra('ready record was not written completely')
    else:
        sys.stdout.write(data.decode('ascii')); sys.stdout.flush()


def pidns() -> int:
    return Path('/proc/self/ns/pid').stat().st_ino


def status_fields(pid: int) -> dict[str, str]:
    result = {}
    for line in Path(f'/proc/{pid}/status').read_text(encoding='ascii').splitlines():
        key, _, value = line.partition(':')
        if key in {'Uid','Gid','Groups','CapEff','CapPrm','CapInh','CapAmb','NSpid'}:
            result[key] = value.strip()
    return result


def identity(uid: int, expected_ns: int) -> dict[str, Any]:
    actual = status_fields(os.getpid())
    if os.getresuid() != (uid,uid,uid) or os.getresgid() != (uid,uid,uid) or os.getgroups():
        raise FixtureInfra('numeric child UID/GID/groups differ')
    if any(int(actual.get(key,'-1'),16) != 0 for key in ('CapEff','CapPrm','CapInh','CapAmb')):
        raise FixtureInfra('child retained capabilities')
    if os.getpid() <= 0 or pidns() != expected_ns:
        raise FixtureInfra('PID namespace mismatch or nonpositive PID; no invariant waiver')
    return {'pid':os.getpid(),'uid':uid,'gid':uid,'groups':os.getgroups(),
            'pidns_inode':pidns(),'kernel_status':actual}


def product_paths(plan: dict[str, Any], expected: dict[str, str]) -> None:
    for relative, wanted in expected.items():
        path = SOURCE / relative
        if digest(path) != wanted:
            raise FixtureInfra('frozen product source differs')
    sys.dont_write_bytecode = True
    sys.path[:0] = [str(SOURCE),str(SOURCE/'src')]


def origins(modules: dict[str, Any], pins: dict[str, str]) -> dict[str, Any]:
    observed = {}
    for relative,module in modules.items():
        path=Path(module.__file__).resolve(strict=True)
        if path != (SOURCE/relative).resolve(strict=True) or digest(path) != pins[relative]:
            raise FixtureInfra('actual module origin or bytes differ')
        observed[relative]={'path':str(path),'sha256':digest(path)}
    return observed


async def serve(ctx: dict[str, Any]) -> dict[str, Any]:
    own = identity(ctx['server_uid'],ctx['pidns_inode'])
    plan=ctx['plan']; pins=plan['source_files']; product_paths(plan,pins)
    events: list[str] = []; stats: dict[str,Any] = {'connections':0,'received_bytes':0,'submit_count':0,
        'factory_opens':0,'control_eof_count':0,'owner_done':False,'backend_returned':False}
    peers=[]; finished=asyncio.Event()
    if ctx['case']=='positive':
        from trader_safebox.attestd import call_fault_execution,protocol,server,slots,spawn_profile,tool_watch
        actual_origins=origins({
            'src/trader_safebox/attestd/call_fault_execution.py':call_fault_execution,
            'src/trader_safebox/attestd/protocol.py':protocol,
            'src/trader_safebox/attestd/server.py':server,
            'src/trader_safebox/attestd/slots.py':slots,
            'src/trader_safebox/attestd/spawn_profile.py':spawn_profile,
            'src/trader_safebox/attestd/tool_watch.py':tool_watch,
        },pins)
        raw=(SOURCE/'src/trader_safebox/attestd/data/deciders.toml').read_bytes()
        count=raw.count(b'tree_sha256 = ""')
        if count != 4: raise FixtureInfra('controlled testprofile source shape differs')
        # Explicit fixture CODE hash, never a claimed vendor CLI release/tree digest.
        table=spawn_profile.load_profiles(raw.replace(b'tree_sha256 = ""',
            b'tree_sha256 = "'+ctx['fixture_code_sha256'].encode('ascii')+b'"'))
        pool=slots.SlotPool(table)

        class Factory:
            async def open(self, call):
                stats['factory_opens']+=1
                r,w=os.pipe(); control,peer=socket.socketpair(socket.AF_UNIX,socket.SOCK_STREAM)
                peer.setblocking(False)
                payload=b'{"text":"\xe2\x82\xac","type":"tool_call"}\n{"type":"result","answer":"late clean"}'
                stats['pipe_written_sha256']=hashlib.sha256(payload).hexdigest()
                stats['bound_request_sha256']=hashlib.sha256(protocol.encode_call(call.request)).hexdigest()
                stats['context']={'call_id':call.request.call_id,'episode_id':call.request.episode_id,
                    'kind':call.request.kind.value,'role':call.request.role,'model':call.request.model,
                    'provider':call.profile.provider,'runner_uid':call.profile.runner_uid}
                async def owner():
                    try:
                        try:
                            if os.write(w,payload) != len(payload):
                                raise AssertionError('controlled writer did not write all bytes')
                            events.append('pipe-written')
                        finally: os.close(w)
                        if await asyncio.get_running_loop().sock_recv(peer,1) != b'':
                            raise AssertionError('actual control EOF missing')
                        stats['control_eof_count']+=1
                        stats['lease_at_eof']=pool.snapshot().total
                        assert stats['lease_at_eof']==1,'lease released before owner cleanup'
                        events.append('control-eof')
                    finally:
                        peer.close(); stats['owner_done']=True; events.append('owner-cleanup-done')
                completion=asyncio.create_task(owner())
                self.completion=completion
                return call_fault_execution.OwnedCallSession(call,r,control,
                    framing=tool_watch.Framing.JSON_LINES,
                    limits=tool_watch.WatchLimits(**plan['watch_limits']),completion=completion)
        factory=Factory(); component=call_fault_execution.ToolFaultExecution(factory)
        class Execution:
            async def execute(self,call):
                value=await component.execute(call)
                assert type(value) is call_fault_execution.ObservedToolFault,'not an observed tool fault'
                assert factory.completion.done() and stats['owner_done'],'cleanup Task not complete'
                assert pool.snapshot().total==1,'lease missing before bound fault return'
                stats['server_fault_payload_sha256']=hashlib.sha256(value.payload_for(call)).hexdigest()
                stats['backend_returned']=True; events.append('backend-return')
                return value
        class Sink:
            async def submit(self, _frame):
                stats['submit_count']+=1
                raise AssertionError('attestation.submit reached on tool refusal')
        class AuditServer(server.AttestServer):
            async def handle_connection(self,reader,writer):
                stats['connections']+=1
                native=writer.get_extra_info('socket')
                peer=CREDENTIALS.unpack(native.getsockopt(socket.SOL_SOCKET,socket.SO_PEERCRED,CREDENTIALS.size))
                if peer[0]<=0: raise FixtureInfra('peer PID0; no namespace downgrade')
                peers.append({'pid':peer[0],'uid':peer[1],'gid':peer[2]})
                try: await super().handle_connection(reader,writer)
                finally:
                    stats['lease_after_handler']=pool.snapshot().total
                    events.append('handler-done');finished.set()
        application=AuditServer(table,pool,execution=Execution(),attestation=Sink(),
            frame_timeout_ms=plan['fixture_timeout_ms'])
        async def start(listener):return await application.start(listener)
    else:
        actual_origins={}
        async def accept(reader,writer):
            stats['connections']+=1
            native=writer.get_extra_info('socket')
            peer=CREDENTIALS.unpack(native.getsockopt(socket.SOL_SOCKET,socket.SO_PEERCRED,CREDENTIALS.size))
            if peer[0]<=0:raise FixtureInfra('negative peer PID0')
            peers.append({'pid':peer[0],'uid':peer[1],'gid':peer[2]})
            try:stats['received_bytes']+=len(await reader.read())
            finally:
                writer.close()
                with suppress(ConnectionError):await writer.wait_closed()
                finished.set()
        async def start(listener):return await asyncio.start_unix_server(accept,sock=listener)
    listener=socket.socket(socket.AF_UNIX,socket.SOCK_STREAM)
    try:
        # Listener is created and bound AFTER actual UID drop, never inherited from root.
        listener.bind(str(SOCKET_PATH));SOCKET_PATH.chmod(0o666);listener.listen();listener.setblocking(False)
        emit({'event':'SERVER_READY','identity':own,'case':ctx['case'],
              'fixture_code_sha256':ctx['fixture_code_sha256']},atomic=True)
        if sys.stdin.buffer.read(1)!=b'G':raise FixtureInfra('root fixture GO absent')
        running=await start(listener)
        async with running:await asyncio.wait_for(finished.wait(),plan['fixture_timeout_ms']/1000)
        assert stats['connections']==1,'unexpected additional connection'
        if ctx['case']=='positive':
            assert stats['submit_count']==0 and stats['control_eof_count']==1
            assert stats['factory_opens']==1 and stats['owner_done'] and stats['backend_returned']
            assert stats['lease_after_handler']==0
            assert events.index('owner-cleanup-done')<events.index('backend-return')<events.index('handler-done')
        else:assert stats['received_bytes']==0,'wrong-UID server received request/prompt bytes'
        return {'event':'SERVER_RESULT','identity':own,'case':ctx['case'],'stats':stats,
                'peers':peers,'events':events,'origins':actual_origins,'production_backend':False}
    finally:listener.close()


async def client(ctx: dict[str, Any]) -> dict[str, Any]:
    own=identity(1134,ctx['pidns_inode']);plan=ctx['plan'];pins=plan['source_files'];product_paths(plan,pins)
    from tests.unit.brain.test_wire import ACCOUNT,call_request
    from trader_domain import brain_cli,brain_specs,brain_wire,clock
    from trader_domain.brain_catalog import ProviderId,Role
    from trader_harness.supervisor import attest_client,runner
    actual_origins=origins({'src/trader_domain/brain_cli.py':brain_cli,
        'src/trader_domain/brain_specs.py':brain_specs,'src/trader_domain/brain_wire.py':brain_wire,
        'src/trader_domain/clock.py':clock,'src/trader_harness/supervisor/attest_client.py':attest_client,
        'src/trader_harness/supervisor/runner.py':runner},pins)
    assert not any(name.startswith('trader_safebox') for name in sys.modules),'client cross-imported SAFE_BOX'
    native_clock=clock.SystemClock()
    request=call_request(role=Role.FINAL,model_id='grok-test',system_text='fixture role',
        user_text='fixture user',output_schema_id='brain.decision.v1',
        deadline_utc_ns=native_clock.now_utc_ns()+plan['fixture_timeout_ms']*1_000_000)
    context=attest_client.CallContext(ProviderId.GROK_CLI,1134,'uid-route-call','uid-route-episode',
        attest_client.CallKind.FINAL,request)
    transport=attest_client.AttestFaultClient(context,endpoint=SOCKET_PATH,
        frame_timeout_ms=plan['fixture_timeout_ms'])
    class RecordingPort:
        def __init__(self):self.calls=0;self.receipt=None;self.error_type=None
        async def execute(self, value):
            self.calls+=1
            try:self.receipt=await transport.execute(value)
            except attest_client.ClientHeldError as error:
                self.error_type=type(error).__name__;raise
            return self.receipt
    port=RecordingPort()
    fixture_spec=replace(brain_specs.GROK_SPEC,tree_sha256=ctx['fixture_code_sha256'])
    coordinator=runner.BrainRunner(runner.RunnerScope(fixture_spec,ACCOUNT,Path(ctx['account_home'])),native_clock,port)
    expected_request_hash=hashlib.sha256(attest_client.encode_call_payload(context,request)).hexdigest()
    value=await coordinator.run(request,run_dir=Path(ctx['client_home']))
    assert isinstance(value,runner.AdmissionRefusal),'a result/answer was fabricated'
    result={'event':'CLIENT_RESULT','identity':own,'case':ctx['case'],'port_calls':port.calls,
        'reason':value.reason.value,'detail_code':value.detail_code,'expected_request_sha256':expected_request_hash,
        'origins':actual_origins,'BrainCallResult_created':False,'context':{'call_id':context.call_id,
        'episode_id':context.episode_id,'kind':context.kind.value,'role':request.role.value,'model':request.model_id,
        'provider':context.provider_id.value,'runner_uid':context.runner_uid}}
    assert port.calls==1,'transport not invoked exactly once'
    if ctx['case']=='positive':
        assert value.reason is brain_wire.BrainReason.LOCKDOWN_VIOLATION
        assert value.detail_code=='tool_use:attestd_tool_event'
        assert type(port.receipt) is attest_client.AuthenticatedCallFault
        peer=port.receipt._peer
        assert peer[0]>0 and peer[1]==1120 and peer[2]==1120,'genuine attestd credentials differ'
        result['actual_peer_stamp']=list(peer)
        try:port.receipt.consume_for(request,provider_id=ProviderId.GROK_CLI,account_id=ACCOUNT)
        except attest_client.ClientHeldError:result['receipt_reuse_refused']=True
        else:raise AssertionError('consumed receipt was reusable')
        try:await transport.execute(request)
        except attest_client.ClientHeldError as error:
            assert str(error)=='call context already used','second execution reached another route'
            result['same_client_reexecution_refused']=True
        else:raise AssertionError('one-call client retried')
    else:
        assert port.receipt is None,'wrong-UID response minted receipt'
        assert value.reason is brain_wire.BrainReason.CLI_ERROR and value.detail_code=='execution_failed'
        assert port.error_type=='ClientHeldError'
    return result


def read_ready(process: subprocess.Popen[bytes], seconds: float) -> dict[str,Any]:
    if process.stdout is None or not select.select([process.stdout],[],[],seconds)[0]:
        raise FixtureInfra('server readiness timeout')
    line=process.stdout.readline()
    if len(line)>65536:raise FixtureInfra('server readiness record too large')
    value=json.loads(line.decode('ascii'))
    if value.get('event')!='SERVER_READY':raise FixtureInfra('server not ready')
    return value


def terminal(data: bytes, event: str) -> dict[str,Any]:
    values=[json.loads(line) for line in data.decode('utf-8').splitlines() if line.startswith('{')]
    found=[v for v in values if v.get('event')==event]
    if len(found)!=1:raise FixtureInfra('missing or duplicate child terminal result')
    return found[0]


def stop_owned(process: subprocess.Popen[bytes], seconds: float) -> bool:
    if process.poll() is not None:return False
    process.terminate()
    try:process.wait(timeout=seconds)
    except subprocess.TimeoutExpired:
        process.kill();process.wait(timeout=seconds)
    return True


def root_main(plan_path: Path) -> dict[str,Any]:
    if os.geteuid()!=0 or os.getegid()!=0:raise FixtureInfra('supplement requires actual container root')
    plan=json.loads(plan_path.read_text(encoding='utf-8'))
    status=SOCKET_PATH.parent.lstat()
    if status.st_uid!=0 or status.st_gid!=0 or stat.S_IMODE(status.st_mode)!=0o700:
        raise FixtureInfra('private tmpfs must initially be root:root0700')
    mounted=False
    for line in Path('/proc/self/mountinfo').read_text(encoding='ascii').splitlines():
        before,_,after=line.partition(' - ')
        if before.split()[4]=='/run/brain' and after.split()[0]=='tmpfs':mounted=True
    if not mounted:raise FixtureInfra('/run/brain is not the reviewed private tmpfs')
    if PRIVATE.exists() or SOCKET_PATH.exists():raise FixtureInfra('fresh fixture paths required')
    PRIVATE.mkdir(mode=0o755)
    here=Path(__file__).resolve(strict=True);copy=PRIVATE/'fixture.py';copy.write_bytes(here.read_bytes());copy.chmod(0o444)
    code_sha=digest(copy)
    if code_sha!=plan['fixture_sha256']:raise FixtureInfra('fixture code pin differs')
    summaries=[];forced=False; seconds=plan['fixture_timeout_ms']/1000
    try:
        for case,uid in [('positive',1120),('negative',1121)]:
            home=PRIVATE/f'{case}-client';home.mkdir(mode=0o700);os.chown(home,1134,1134)
            account=PRIVATE/f'{case}-account';account.mkdir(mode=0o700);os.chown(account,1134,1134)
            context={'case':case,'server_uid':uid,'pidns_inode':pidns(),'fixture_code_sha256':code_sha,
                     'client_home':str(home),'account_home':str(account),'plan':plan}
            ctx=PRIVATE/f'{case}.json';ctx.write_text(json.dumps(context),encoding='utf-8');ctx.chmod(0o444)
            # A single trusted fixture server provisions its listener; root locks the ancestor
            # before the untrusted-role client starts. Sticky bit protects root-owned helper files.
            SOCKET_PATH.parent.chmod(0o1777)
            env={'PATH':'/opt/venv/bin:/usr/local/bin:/usr/bin:/bin','HOME':str(home),
                 'LANG':'C.UTF-8','TZ':'UTC','PYTHONDONTWRITEBYTECODE':'1'}
            server_process=subprocess.Popen([sys.executable,'-I','-X','utf8',str(copy),'server',str(ctx)],
                stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,
                user=uid,group=uid,extra_groups=[],env=env,cwd=str(PRIVATE))
            client_process=None
            try:
                ready=read_ready(server_process,seconds)
                kernel=status_fields(server_process.pid)
                assert [int(v) for v in kernel['Uid'].split()]==[uid]*4,'root-observed UID differs'
                assert [int(v) for v in kernel['Gid'].split()]==[uid]*4,'root-observed GID differs'
                assert kernel['Groups']=='','root-observed supplementary groups differ'
                assert ready['identity']['pid']==server_process.pid and ready['identity']['uid']==uid
                assert ready['identity']['pidns_inode']==pidns()
                SOCKET_PATH.parent.chmod(0o755)
                assert server_process.stdin is not None
                server_process.stdin.write(b'G');server_process.stdin.flush()
                client_process=subprocess.Popen([sys.executable,'-I','-X','utf8',str(copy),'client',str(ctx)],
                    stdout=subprocess.PIPE,stderr=subprocess.PIPE,user=1134,group=1134,
                    extra_groups=[],env=env,cwd=str(home))
                cout,cerr=client_process.communicate(timeout=seconds)
                if client_process.returncode!=0:raise FixtureInfra('client failed; bounded raw child output retained')
                sout,serr=server_process.communicate(timeout=seconds)
                if server_process.returncode!=0:raise FixtureInfra('server failed; bounded raw child output retained')
                child=terminal(cout,'CLIENT_RESULT');service=terminal(sout,'SERVER_RESULT')
                assert child['identity']['pid']==client_process.pid and child['identity']['uid']==1134
                assert service['peers']==[{'pid':client_process.pid,'uid':1134,'gid':1134}]
                assert service['identity']['pid']==server_process.pid
                assert not cerr and not serr,'unexpected child stderr'
                if case=='positive':
                    assert child['actual_peer_stamp'][0]==server_process.pid and child['actual_peer_stamp'][1]==1120
                    assert service['stats']['context']==child['context']
                    assert service['stats']['bound_request_sha256']==child['expected_request_sha256']
                summaries.append({'case':case,'server':service,'client':child,'ready':ready,
                    'root_observed_server_kernel':kernel,'server_exit':server_process.returncode,
                    'client_exit':client_process.returncode})
            finally:
                if client_process is not None:forced=stop_owned(client_process,seconds) or forced
                forced=stop_owned(server_process,seconds) or forced
                SOCKET_PATH.parent.chmod(0o700)
                if SOCKET_PATH.exists():
                    if not stat.S_ISSOCK(SOCKET_PATH.lstat().st_mode):raise FixtureInfra('fixture socket changed type')
                    SOCKET_PATH.unlink()
        if forced:raise FixtureInfra('forced fixture child cleanup occurred')
        return {'status':'SUPPLEMENTAL_UID_ROUTE_PASS','controls':list(CONTROLS),'cases':summaries,
                'same_pid_namespace_inode':pidns(),'fixture_code_sha256':code_sha,
                'synthetic_profile_pin':'actual fixture-code SHA only; NOT vendor/release digest',
                'production_backend_or_SF1_or_S09_accepted':False}
    finally:SOCKET_PATH.parent.chmod(0o700)


def main() -> int:
    try:
        if len(sys.argv)!=3:raise FixtureInfra('expected mode and plan/context path')
        mode,path=sys.argv[1],Path(sys.argv[2])
        if mode=='root':value=root_main(path)
        else:
            ctx=json.loads(path.read_text(encoding='utf-8'))
            if digest(Path(__file__))!=ctx['fixture_code_sha256']:raise FixtureInfra('child helper changed')
            value=asyncio.run(serve(ctx) if mode=='server' else client(ctx))
        emit(value);return 0
    except AssertionError as error:
        emit({'status':'UID_ROUTE_ASSERTION_FAIL','assertion':str(error)});return 1
    except Exception as error:
        emit({'status':'UID_ROUTE_INFRA','exception_type':type(error).__name__,
              'reason':str(error) if isinstance(error,FixtureInfra) else 'fixture prerequisite/operation failed'});return 3


if __name__=='__main__':raise SystemExit(main())
