"""Prepared failed-peer-only Root CLOCK diagnostic. ROOT alone executes it.

No source freeze, Git, router, extra capability, native substitute or provider
operation is performed. The supplied frozen directory must already be qualified.
"""

from __future__ import annotations

import argparse
import ast
import hashlib
import importlib.util
import json
import re
import stat
import subprocess
import sys
import time
from pathlib import Path

assert sys.flags.isolated == 1 and sys.dont_write_bytecode is True

PROJECT = Path("C:/Users/NSDAA/CRYPTO")
CACHE = PROJECT / ".cache/p6-full-closure"
HERE = Path('C:\\Users\\NSDAA\\CRYPTO\\.cache\\p6-full-closure\\account-custody-v1\\clock-probe-root-first\\production-exec-peer-diagnostic-v1\\a65-v5')
TAG = "trader-linux-test:c4c2f8cdce5c"
IMAGE = "sha256:b04f04597a1f5fc35beac8ef4b61a2d8080135fdaf3740d476cf50b22d3c70ba"
PINS = {'deploy/router/brain_clock_probe.py': '25e0bbd1070fd2979fe12eeac5190eb730c35ce59f3c8e78e3f37a5c2fc2dd8d', 'deploy/router/brain_startup_coordinator.py': '1354689f8e0a3b00317fc172b6eb945da001b2ab5f5cd41afcd7492b8bc9041f', 'deploy/router/brain_account_homes.py': '55fcccbc4c4ee6122328d29d0d5586543663525d89654feab32946c8599e9c08', 'deploy/router/brain_root_policy.py': '01b2f1d8477308d577ef76c02c1bff2b5d248c8569b5bafc7d93464bf8c2b0ef', 'deploy/router/supervisor.py': '6c020c566b8fa86180d57890946a192f63883936999f05e5b8c37058e9191688', 'deploy/router/supervisor_image.py': '056fd946d7cca08e16747c5e7178e8964c3dd6a5de52539a9dd5997f276262ae', 'scripts/linux_gate.py': 'd51039f5b44fdb679f97dad2514e31e743c3b43f137c94e1c1e529c00b830b67', 'scripts/linux-runner.Dockerfile': '23fd6428b283d635ec0d2557a2231a0419b03d392de72be14613f2bec2161edf'}
CASES = ('exec-peer',)
MANIFEST_TARGET = '/clock-exec-frozen-manifest.json'

CONTAINER_DRIVER = '"""One production-shaped synthetic exec peer; diagnostic only, ROOT alone runs."""\nfrom pathlib import Path\nimport ctypes,errno,hashlib,json,os,re,select,signal,socket,stat,struct,sys,time\nassert sys.dont_write_bytecode is True\nsys.path.insert(0,\'/work\')\nPINS = {\'deploy/router/brain_clock_probe.py\': \'25e0bbd1070fd2979fe12eeac5190eb730c35ce59f3c8e78e3f37a5c2fc2dd8d\', \'deploy/router/brain_startup_coordinator.py\': \'1354689f8e0a3b00317fc172b6eb945da001b2ab5f5cd41afcd7492b8bc9041f\', \'deploy/router/brain_account_homes.py\': \'55fcccbc4c4ee6122328d29d0d5586543663525d89654feab32946c8599e9c08\', \'deploy/router/brain_root_policy.py\': \'01b2f1d8477308d577ef76c02c1bff2b5d248c8569b5bafc7d93464bf8c2b0ef\', \'deploy/router/supervisor.py\': \'6c020c566b8fa86180d57890946a192f63883936999f05e5b8c37058e9191688\', \'deploy/router/supervisor_image.py\': \'056fd946d7cca08e16747c5e7178e8964c3dd6a5de52539a9dd5997f276262ae\', \'scripts/linux_gate.py\': \'d51039f5b44fdb679f97dad2514e31e743c3b43f137c94e1c1e529c00b830b67\', \'scripts/linux-runner.Dockerfile\': \'23fd6428b283d635ec0d2557a2231a0419b03d392de72be14613f2bec2161edf\'}\nCLOSED_SOURCES = {\'/work/deploy/router/brain_clock_probe.py\': {\'functions\': [\'<module>\', \'__init__\', \'__post_init__\', \'_alive\', \'_boot_id\', \'_clock_data\', \'_clock_domain\', \'_clock_feature_domain\', \'_clock_features\', \'_clock_identity\', \'_clock_mounts\', \'_clock_native\', \'_clock_proc_fd\', \'_clock_status\', \'_credentials\', \'_directory_identity\', \'_file_identity\', \'_guard_bytes\', \'_load_guard\', \'_mono\', \'_require\', \'_root\', \'_start_ticks\', \'close\', \'measure\', \'observe_peer\', \'snapshot\'], \'lines\': 394}, \'/work/deploy/router/brain_startup_coordinator.py\': {\'functions\': [\'<module>\', \'__call__\', \'_boot_id\', \'_bounds\', \'_canonical\', \'_check_parents\', \'_clock_context\', \'_clock_data\', \'_clock_data_fd\', \'_clock_domain\', \'_clock_feature_domain\', \'_clock_features\', \'_clock_identity\', \'_clock_link\', \'_clock_link_fd\', \'_clock_mount_row\', \'_clock_mounts\', \'_clock_native\', \'_clock_ns_value\', \'_clock_offsets\', \'_clock_open_feature\', \'_clock_path\', \'_clock_proc_fd\', \'_clock_read_fd\', \'_clock_status\', \'_clock_under\', \'_dir_identity\', \'_directory\', \'_file\', \'_file_identity\', \'_identity\', \'_image\', \'_installed_due\', \'_installed_inputs\', \'_mono\', \'_object\', \'_observation\', \'_operation_context\', \'_operation_main\', \'_operational_row_failure\', \'_pairs\', \'_parent\', \'_projection_absent\', \'_projection_bytes\', \'_projection_rows\', \'_projection_structure\', \'_publication_directory\', \'_publication_parent\', \'_publish\', \'_read\', \'_read_entry\', \'_release_record\', \'_remove_temp\', \'_rename_new\', \'_replace_entry\', \'_root\', \'_row_structure\', \'_same_inputs\', \'_time_namespace\', \'_withdraw_expected\', \'_withdraw_installed_projection\', \'_withdraw_removed\', \'_write_all\', \'coordinate\', \'coordinate_installed\', \'from_paths\', \'fs_type\', \'installed_providers\', \'open_at\', \'read_installed_projection\', \'shared_mount\', \'verify_installed_projection_absence\'], \'lines\': 1536}, \'/usr/local/lib/trader-vps/brain_startup_coordinator.py\': {\'functions\': [\'<module>\', \'__call__\', \'_boot_id\', \'_bounds\', \'_canonical\', \'_check_parents\', \'_clock_context\', \'_clock_data\', \'_clock_data_fd\', \'_clock_domain\', \'_clock_feature_domain\', \'_clock_features\', \'_clock_identity\', \'_clock_link\', \'_clock_link_fd\', \'_clock_mount_row\', \'_clock_mounts\', \'_clock_native\', \'_clock_ns_value\', \'_clock_offsets\', \'_clock_open_feature\', \'_clock_path\', \'_clock_proc_fd\', \'_clock_read_fd\', \'_clock_status\', \'_clock_under\', \'_dir_identity\', \'_directory\', \'_file\', \'_file_identity\', \'_identity\', \'_image\', \'_installed_due\', \'_installed_inputs\', \'_mono\', \'_object\', \'_observation\', \'_operation_context\', \'_operation_main\', \'_operational_row_failure\', \'_pairs\', \'_parent\', \'_projection_absent\', \'_projection_bytes\', \'_projection_rows\', \'_projection_structure\', \'_publication_directory\', \'_publication_parent\', \'_publish\', \'_read\', \'_read_entry\', \'_release_record\', \'_remove_temp\', \'_rename_new\', \'_replace_entry\', \'_root\', \'_row_structure\', \'_same_inputs\', \'_time_namespace\', \'_withdraw_expected\', \'_withdraw_installed_projection\', \'_withdraw_removed\', \'_write_all\', \'coordinate\', \'coordinate_installed\', \'from_paths\', \'fs_type\', \'installed_providers\', \'open_at\', \'read_installed_projection\', \'shared_mount\', \'verify_installed_projection_absence\'], \'lines\': 1536}, \'/work/deploy/router/supervisor.py\': {\'functions\': [\'<module>\', \'__init__\', \'__post_init__\', \'__repr__\', \'_abort\', \'_brain_attestd_shape\', \'_brain_helper_shape\', \'_brain_listener_shape\', \'_brain_role_shape\', \'_brain_runner_shape\', \'_brain_ssh_shape\', \'_child_exec\', \'_close_child_channels\', \'_close_log\', \'_control_request\', \'_descendants\', \'_drain\', \'_exited\', \'_feed_log\', \'_fork_exec\', \'_generation\', \'_helper_allows\', \'_helper_consumers\', \'_helper_deadline\', \'_helper_endpoint\', \'_helper_file_identity\', \'_helper_live\', \'_helper_match\', \'_helper_tick\', \'_installation_begin\', \'_installation_cancel\', \'_installation_capture\', \'_installation_check\', \'_installation_drain\', \'_installation_due\', \'_installation_finish\', \'_installation_invalidate\', \'_installation_poll\', \'_installation_retry\', \'_installation_tick\', \'_invalidate_helper\', \'_json_object\', \'_object\', \'_on_signal\', \'_owned_pidfd\', \'_reap\', \'_require_directory_custody\', \'_require_helper_generation\', \'_require_installation\', \'_rotate\', \'_signal_descendants\', \'_signal_group\', \'_start_tick\', \'_state_owner\', \'_stop_tick\', \'_terminate\', \'_watchdog\', \'accept\', \'byte_patterns\', \'check\', \'clean\', \'close\', \'command\', \'core_service\', \'emit\', \'environment\', \'exited\', \'harden_root\', \'heartbeat_fresh\', \'listen\', \'mask_chunk\', \'mono_ns\', \'patterns\', \'peer_allowed\', \'pipe\', \'poll\', \'read\', \'ready\', \'request_restart\', \'serve\', \'start\', \'status\', \'stop\', \'take_fifo\', \'take_root_key\', \'target\', \'tick\', \'wall_ns\', \'write\'], \'lines\': 2055}}\nCHILD_CODE=\'"""Frozen metadata-only synthetic peer; no authority/credential/provider operation."""\\nimport ctypes\\nimport hashlib\\nimport json\\nimport os\\nimport re\\nimport resource\\nimport socket\\nimport stat\\nimport struct\\nimport sys\\n\\nCAP=4096\\n\\ndef identity(info):\\n    return [info.st_dev,info.st_ino,info.st_mode,info.st_uid,info.st_gid,info.st_nlink]\\n\\ndef feature(directory,name,link):\\n    flags=(os.O_PATH if link else os.O_RDONLY|os.O_NONBLOCK)|os.O_NOFOLLOW|os.O_CLOEXEC\\n    try: fd=os.open(name,flags,dir_fd=directory)\\n    except FileNotFoundError: return None\\n    try:\\n        before=identity(os.fstat(fd))\\n        if link:\\n            assert stat.S_ISLNK(os.fstat(fd).st_mode)\\n            value=os.readlink(\\\'\\\',dir_fd=fd)\\n            assert re.fullmatch(r\\\'time:\\\\[[1-9][0-9]{0,19}\\\\]\\\',value)\\n        else:\\n            assert stat.S_ISREG(os.fstat(fd).st_mode)\\n            data=os.read(fd,513)\\n            assert len(data)<=512 and not os.read(fd,1)\\n            value=hashlib.sha256(data).hexdigest()\\n        assert identity(os.fstat(fd))==before\\n        return value\\n    finally: os.close(fd)\\n\\ndef facts():\\n    pid=os.getpid()\\n    fields={x.split(\\\':\\\',1)[0]:x.split(\\\':\\\',1)[1].strip() for x in open(\\\'/proc/self/status\\\',encoding=\\\'ascii\\\').read().splitlines() if \\\':\\\' in x}\\n    uid=[int(x) for x in fields[\\\'Uid\\\'].split()];gid=[int(x) for x in fields[\\\'Gid\\\'].split()]\\n    caps={n:fields[n] for n in (\\\'CapEff\\\',\\\'CapPrm\\\',\\\'CapInh\\\',\\\'CapAmb\\\',\\\'CapBnd\\\')}\\n    assert uid==gid==[1120]*4 and os.getresuid()==os.getresgid()==(1120,)*3\\n    assert all(re.fullmatch(\\\'[0-9a-f]{16}\\\',v) and int(v,16)==0 for v in caps.values())\\n    assert fields[\\\'NoNewPrivs\\\']==\\\'1\\\' and sorted(os.getgroups())==[1110]\\n    libc=ctypes.CDLL(None,use_errno=True)\\n    libc.prctl.argtypes=[ctypes.c_int,ctypes.c_ulong,ctypes.c_ulong,ctypes.c_ulong,ctypes.c_ulong]\\n    libc.prctl.restype=ctypes.c_int\\n    dumpable=libc.prctl(3,0,0,0,0)  # GET only; no credential or dumpable setter.\\n    assert dumpable in (0,1,2)\\n    flags=os.O_PATH|os.O_DIRECTORY|os.O_NOFOLLOW|os.O_CLOEXEC\\n    process=os.open(\\\'/proc/\\\'+str(pid),flags)\\n    try:\\n        ns=os.open(\\\'ns\\\',flags,dir_fd=process)\\n        try:\\n            anchors=[identity(os.fstat(process)),identity(os.fstat(ns))]\\n            features=[feature(ns,\\\'time\\\',True),feature(ns,\\\'time_for_children\\\',True),feature(process,\\\'timens_offsets\\\',False)]\\n            statfd=os.open(\\\'stat\\\',os.O_RDONLY|os.O_NOFOLLOW|os.O_CLOEXEC,dir_fd=process)\\n            try: raw=os.read(statfd,4097);assert len(raw)<=4096 and not os.read(statfd,1)\\n            finally:os.close(statfd)\\n            assert raw.startswith(str(pid).encode()+b\\\' (\\\')\\n            ticks=int(raw.rsplit(b\\\') \\\',1)[1].split()[19]);assert ticks>0\\n            assert anchors==[identity(os.fstat(process)),identity(os.fstat(ns))]\\n            assert anchors==[identity(os.stat(\\\'/proc/\\\'+str(pid),follow_symlinks=False)),identity(os.stat(\\\'ns\\\',dir_fd=process,follow_symlinks=False))]\\n            core=resource.getrlimit(resource.RLIMIT_CORE);assert core==(0,0)\\n            return {\\\'pid\\\':pid,\\\'start_ticks\\\':ticks,\\\'uid4\\\':uid,\\\'gid4\\\':gid,\\\'caps\\\':caps,\\\'nnp\\\':int(fields[\\\'NoNewPrivs\\\']),\\\'seccomp\\\':int(fields[\\\'Seccomp\\\']),\\\'groups\\\':sorted(os.getgroups()),\\\'dumpable\\\':dumpable,\\\'anchors\\\':anchors,\\\'features\\\':features,\\\'core_limits\\\':list(core)}\\n        finally:os.close(ns)\\n    finally:os.close(process)\\n\\nassert len(sys.argv)==3 and re.fullmatch(\\\'@brain-clock-exec-peer-fixture-[1-9][0-9]*\\\',sys.argv[1])\\nroot_pid=int(sys.argv[2]);assert root_pid>0\\nwith socket.socket(socket.AF_UNIX,socket.SOCK_STREAM) as channel:\\n    channel.settimeout(10)\\n    channel.connect(\\\'\\\\0\\\'+sys.argv[1][1:])\\n    server=struct.unpack(\\\'3i\\\',channel.getsockopt(socket.SOL_SOCKET,socket.SO_PEERCRED,12))\\n    assert server==(root_pid,0,0)\\n    value=facts();assert facts()==value\\n    raw=json.dumps(value,sort_keys=True,separators=(\\\',\\\',\\\':\\\'),ensure_ascii=True).encode(\\\'ascii\\\')\\n    assert len(raw)<=CAP\\n    channel.sendall(struct.pack(\\\'!I\\\',len(raw))+raw)\\n    assert channel.recv(1)==b\\\'x\\\'\\n\'\n_seen=set()\ndef diagnostic(error,status=\'ROOT_EXEC_PEER_DIAGNOSTIC\'):\n    records=[];seen=set();current=error;budget=24\n    allowed={\'ClockProbeHeldError\',\'_ClockDomainError\',\'OSError\',\'PermissionError\',\'FileNotFoundError\',\'ProcessLookupError\',\'NotADirectoryError\',\'IsADirectoryError\',\'InterruptedError\',\'BlockingIOError\',\'ValueError\',\'RuntimeError\',\'TypeError\',\'AttributeError\',\'ImportError\',\'OverflowError\',\'AssertionError\',\'KeyboardInterrupt\',\'SystemExit\',\'TimeoutError\'}\n    while current is not None and len(records)<8 and id(current) not in seen:\n        seen.add(id(current));name=type(current).__name__;number=current.errno if isinstance(current,OSError) else None;frames=[];tb=current.__traceback__;count=0\n        while tb is not None and count<64:\n            count+=1;code=tb.tb_frame.f_code;row=CLOSED_SOURCES.get(code.co_filename)\n            if row is not None and code.co_name in row[\'functions\'] and 1<=tb.tb_lineno<=row[\'lines\']:\n                frames.append({\'source\':code.co_filename,\'function\':code.co_name,\'line\':tb.tb_lineno})\n            tb=tb.tb_next\n        frames=frames[-min(budget,8):] if budget else [];budget-=len(frames)\n        records.append({\'exception_class\':name if name in allowed else \'UNLISTED_EXCEPTION\',\'errno\':number if type(number) is int else None,\'frames\':frames,\'depth\':len(records)})\n        current=current.__context__\n    payload={\'status\':status,\'case\':\'exec-peer\',\'contexts\':records,\'truncated\':current is not None,\'classification\':\'DIAGNOSTIC_DATA_ONLY\',\'target_or_P0_acceptance\':False}\n    data=json.dumps(payload,sort_keys=True,separators=(\',\',\':\'),ensure_ascii=True);assert len(data.encode(\'ascii\'))<=8192\n    print(data,flush=True);_seen.add(id(error))\ndef hook(_type,error,_tb):\n    if id(error) not in _seen:diagnostic(error,\'ROOT_EXEC_UNHANDLED\')\nsys.excepthook=hook\nmanifest_sha,head,archive=sys.argv[1:]\nmanifest_path=Path(\'/clock-exec-frozen-manifest.json\');manifest_raw=manifest_path.read_bytes();assert hashlib.sha256(manifest_raw).hexdigest()==manifest_sha\nmanifest=json.loads(manifest_raw.decode(\'utf-8\'));assert manifest[\'head\']==head and manifest[\'archive_sha256\']==archive and manifest[\'file_count\']==2022\nassert sys.version.split()[0]==\'3.14.8\' and os.uname().machine==\'x86_64\'\nwork=Path(\'/work\')\ndef identity():\n    assert manifest_path.read_bytes()==manifest_raw\n    assert all(hashlib.sha256((work/n).read_bytes()).hexdigest()==pin for n,pin in manifest[\'files\'].items())\n    assert all(hashlib.sha256((Path(\'/src\')/n).read_bytes()).hexdigest()==pin for n,pin in PINS.items())\ndef root_identity():\n    fields={x.split(\':\',1)[0]:x.split(\':\',1)[1].strip() for x in Path(\'/proc/self/status\').read_text(encoding=\'ascii\').splitlines() if \':\' in x}\n    uid=[int(x) for x in fields[\'Uid\'].split()];gid=[int(x) for x in fields[\'Gid\'].split()]\n    assert uid==gid==[0]*4 and os.getresuid()==os.getresgid()==(0,)*3\n    assert fields[\'CapEff\']==fields[\'CapBnd\']==\'00000000a80425fb\'\n    caps={n:fields[n] for n in (\'CapEff\',\'CapPrm\',\'CapInh\',\'CapAmb\',\'CapBnd\')};assert all(re.fullmatch(\'[0-9a-f]{16}\',x) for x in caps.values())\n    libc=ctypes.CDLL(None,use_errno=True);libc.prctl.argtypes=[ctypes.c_int,ctypes.c_ulong,ctypes.c_ulong,ctypes.c_ulong,ctypes.c_ulong];libc.prctl.restype=ctypes.c_int\n    dumpable=libc.prctl(3,0,0,0,0);assert dumpable in (0,1,2)\n    release=os.uname().release;assert re.fullmatch(\'[A-Za-z0-9._+-]{1,128}\',release)\n    return {\'pid\':os.getpid(),\'uid4\':uid,\'gid4\':gid,\'caps\':caps,\'nnp\':int(fields[\'NoNewPrivs\']),\'seccomp\':int(fields[\'Seccomp\']),\'dumpable\':dumpable,\'kernel_release\':release}\ndef children():return tuple(int(x) for x in Path(f\'/proc/self/task/{os.getpid()}/children\').read_text(encoding=\'ascii\').split())\ndef no_waitable():\n    try:os.waitpid(-1,os.WNOHANG)\n    except ChildProcessError:return\n    raise AssertionError(\'OWNED_CHILD_REMAINED\')\ndef fd_identity():\n    result={};vanished=[]\n    for name in os.listdir(\'/proc/self/fd\'):\n        assert name.isdecimal();fd=int(name)\n        try:i=os.fstat(fd)\n        except OSError as e:assert e.errno==errno.EBADF;vanished.append(fd)\n        else:result[name]=[i.st_dev,i.st_ino,i.st_mode,i.st_uid,i.st_gid,i.st_nlink,i.st_rdev]\n    assert len(vanished)<=1\n    return result\ndef unix_entries():return tuple(x for x in Path(\'/proc/net/unix\').read_text(encoding=\'ascii\').splitlines() if \'@brain-clock-exec-peer-fixture-\' in x)\ndef entry(i):return [i.st_dev,i.st_ino,i.st_mode,i.st_uid,i.st_gid,i.st_nlink,i.st_size,i.st_mtime_ns,i.st_ctime_ns]\ndef protect_guard():\n    target=Path(\'/usr/local/lib/trader-vps/brain_startup_coordinator.py\')\n    for p in reversed(target.parent.parents):\n        i=p.lstat();assert stat.S_ISDIR(i.st_mode) and (i.st_uid,i.st_gid)==(0,0) and stat.S_IMODE(i.st_mode) in {0o711,0o755}\n    if not os.path.lexists(target.parent):target.parent.mkdir(mode=0o755)\n    i=target.parent.lstat();assert stat.S_ISDIR(i.st_mode) and (i.st_uid,i.st_gid)==(0,0) and stat.S_IMODE(i.st_mode) in {0o711,0o755}\n    if not os.path.lexists(target):\n        data=(work/\'deploy/router/brain_startup_coordinator.py\').read_bytes();fd=os.open(target,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW|os.O_CLOEXEC,0o644)\n        try:\n            os.fchown(fd,0,0);os.fchmod(fd,0o644);view=memoryview(data)\n            while view:n=os.write(fd,view);assert n>0;view=view[n:]\n            os.fsync(fd)\n        finally:os.close(fd)\n        fd=os.open(target.parent,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW|os.O_CLOEXEC)\n        try:os.fsync(fd)\n        finally:os.close(fd)\n    return target\ndef protected_identity():\n    for p in (target.parent,*target.parent.parents):\n        i=p.lstat();assert stat.S_ISDIR(i.st_mode) and (i.st_uid,i.st_gid)==(0,0) and stat.S_IMODE(i.st_mode) in {0o711,0o755}\n    before=target.lstat();assert stat.S_ISREG(before.st_mode) and (before.st_uid,before.st_gid)==(0,0) and before.st_nlink==1 and stat.S_IMODE(before.st_mode)==0o644\n    fd=os.open(target,os.O_RDONLY|os.O_NOFOLLOW|os.O_CLOEXEC)\n    try:\n        assert entry(os.fstat(fd))==entry(before)\n        with os.fdopen(fd,\'rb\',closefd=False) as stream:data=stream.read(1048577)\n        assert len(data)==before.st_size and hashlib.sha256(data).hexdigest()==PINS[\'deploy/router/brain_startup_coordinator.py\']\n        assert entry(os.fstat(fd))==entry(before)==entry(target.lstat())\n    finally:os.close(fd)\n    other=(work/\'deploy/router/brain_startup_coordinator.py\').lstat();assert (other.st_dev,other.st_ino)!=(before.st_dev,before.st_ino)\n    return entry(before)\ndef receive(connection,count):\n    data=bytearray()\n    while len(data)<count:\n        part=connection.recv(count-len(data));assert part;data.extend(part)\n    return bytes(data)\ndef pairs(items):\n    result={}\n    for name,value in items:assert name not in result;result[name]=value\n    return result\nidentity();root_before=root_identity();target=protect_guard();protected_before=protected_identity()\nfrom deploy.router import brain_clock_probe as probe\nfrom deploy.router import supervisor as kernel\nassert Path(probe.__file__).resolve()==work/\'deploy/router/brain_clock_probe.py\' and Path(kernel.__file__).resolve()==work/\'deploy/router/supervisor.py\'\nassert hashlib.sha256(CHILD_CODE.encode(\'utf-8\')).hexdigest()==\'411f12523a254695e8221840e76c70e870ec80f5d1cff2778028de920126e174\'\nassert not children() and not unix_entries();no_waitable();fd_before=fd_identity()\nprint(json.dumps({\'status\':\'ROOT_EXEC_PRECONDITIONS\',\'root\':root_before,\'head\':head,\'archive\':archive,\'pins\':PINS,\'source_readonly\':bool(os.statvfs(\'/src\').f_flag&os.ST_RDONLY),\'protected_identity\':protected_before,\'synthetic_peer\':True,\'provider_calls\':0,\'phase_ready\':False}),flush=True)\nassert os.statvfs(\'/src\').f_flag&os.ST_RDONLY\npid=None;pidfd=None;connection=None;listener=None;null=None;wait_status=None;outcome=\'NOT_OBSERVED\';metadata=None;failed=False;child_clean=False\ntry:\n    address=\'@brain-clock-exec-peer-fixture-\'+str(os.getpid())\n    listener=socket.socket(socket.AF_UNIX,socket.SOCK_STREAM);listener.settimeout(10);listener.bind(\'\\0\'+address[1:]);listener.listen(1)\n    argv=(sys.executable,\'-I\',\'-B\',\'-c\',CHILD_CODE,address,str(os.getpid()))\n    spec=kernel.ServiceSpec(\'attestd\',argv,Path(\'/\'),(1110,),nproc=128)\n    command=spec.command()\n    expected=(\'/usr/bin/setpriv\',\'--reuid=1120\',\'--regid=1120\',\'--groups=1110\',\'--no-new-privs\',\'--bounding-set=-all\',\'--inh-caps=-all\',\'--ambient-caps=-all\',\'--\',\'/usr/bin/prlimit\',\'--core=0\',\'--nproc=128\',\'--\',*argv)\n    assert command==expected\n    print(json.dumps({\'status\':\'ROOT_EXEC_COMMAND\',\'service\':\'attestd\',\'command_prefix\':list(command[:13]),\'interpreter\':sys.executable,\'program_sha256\':\'411f12523a254695e8221840e76c70e870ec80f5d1cff2778028de920126e174\',\'synthetic_metadata_program\':True,\'no_environment_output\':True}),flush=True)\n    null=os.open(\'/dev/null\',os.O_RDWR|os.O_CLOEXEC)\n    pid=os.fork()\n    if pid==0:\n        kernel._child_exec(command,spec.cwd,spec.environment(),(-1,null,null))\n        os._exit(70)\n    pidfd=os.pidfd_open(pid,0)\n    connection,_=listener.accept();connection.settimeout(10)\n    peer=struct.unpack(\'3i\',connection.getsockopt(socket.SOL_SOCKET,socket.SO_PEERCRED,12));assert peer==(pid,1120,1120)\n    size=struct.unpack(\'!I\',receive(connection,4))[0];assert 0<size<=4096\n    data=receive(connection,size);metadata=json.loads(data.decode(\'ascii\'),object_pairs_hook=pairs)\n    assert json.dumps(metadata,sort_keys=True,separators=(\',\',\':\'),ensure_ascii=True).encode(\'ascii\')==data\n    assert set(metadata)=={\'pid\',\'start_ticks\',\'uid4\',\'gid4\',\'caps\',\'nnp\',\'seccomp\',\'groups\',\'dumpable\',\'anchors\',\'features\',\'core_limits\'}\n    assert type(metadata[\'pid\']) is int and metadata[\'pid\']==pid and metadata[\'uid4\']==metadata[\'gid4\']==[1120]*4\n    assert type(metadata[\'start_ticks\']) is int and 0<metadata[\'start_ticks\']<=2**63-1 and type(metadata[\'nnp\']) is int and metadata[\'nnp\']==1 and metadata[\'groups\']==[1110] and metadata[\'core_limits\']==[0,0] and all(type(x) is int for x in metadata[\'core_limits\'])\n    assert set(metadata[\'caps\'])=={\'CapEff\',\'CapPrm\',\'CapInh\',\'CapAmb\',\'CapBnd\'} and all(v==\'0000000000000000\' for v in metadata[\'caps\'].values())\n    assert type(metadata[\'dumpable\']) is int and metadata[\'dumpable\'] in (0,1,2) and type(metadata[\'seccomp\']) is int and 0<=metadata[\'seccomp\']<=2\n    assert type(metadata[\'anchors\']) is list and len(metadata[\'anchors\'])==2 and all(type(a) is list and len(a)==6 and all(type(v) is int and v>=0 for v in a) for a in metadata[\'anchors\'])\n    assert type(metadata[\'features\']) is list and len(metadata[\'features\'])==3 and all(v is None or (type(v) is str and re.fullmatch(r\'time:\\[[1-9][0-9]{0,19}\\]\' if i<2 else \'[0-9a-f]{64}\',v)) for i,v in enumerate(metadata[\'features\']))\n    anchors=[Path(\'/proc/\'+str(pid)).lstat(),Path(\'/proc/\'+str(pid)+\'/ns\').lstat()]\n    assert metadata[\'anchors\']==[[i.st_dev,i.st_ino,i.st_mode,i.st_uid,i.st_gid,i.st_nlink] for i in anchors]\n    poll=select.poll();poll.register(pidfd,select.POLLIN|select.POLLHUP|select.POLLERR|select.POLLNVAL);assert not poll.poll(0)\n    print(json.dumps({\'status\':\'ROOT_EXEC_PEER_FACTS\',\'peer\':list(peer),\'peer_pidfd\':pidfd,\'metadata\':metadata,\'classification\':\'ACTUAL_SYNTHETIC_EXEC_PEER_DATA_NOT_PRODUCTION_AUTHORITY\'}),flush=True)\n    try:\n        observed=probe.ClockProbe().observe_peer(*peer)  # ONE unchanged actual peer observation, no standalone measure replay.\n        assert observed.peer_pid==pid and observed.peer_uid==1120 and observed.peer_start_ticks==metadata[\'start_ticks\']\n        assert (observed.peer_proc_dev,observed.peer_proc_ino)==tuple(metadata[\'anchors\'][0][:2]) and (observed.peer_ns_dev,observed.peer_ns_ino)==tuple(metadata[\'anchors\'][1][:2])\n        outcome=\'RETURNED_DATA_ONLY\'\n        print(json.dumps({\'status\':\'ROOT_EXEC_OBSERVATION_RETURNED\',\'peer_pid\':observed.peer_pid,\'peer_start_ticks\':observed.peer_start_ticks,\'domain\':observed.time_namespace,\'target_or_P0_acceptance\':False}),flush=True)\n    except BaseException as error:\n        failed=True;outcome=\'HELD\' if type(error) is probe.ClockProbeHeldError else \'UNEXPECTED_FAILURE\';diagnostic(error);raise\nfinally:\n    cleanup_error=None;complete=False;source_held=False\n    try:\n        if connection is not None:\n            try:connection.sendall(b\'x\')\n            except OSError:pass\n            connection.close()\n        if listener is not None:listener.close()\n        if null is not None:os.close(null)\n        if pid is not None and pid>0:\n            deadline=time.monotonic()+10\n            while True:\n                done,status=os.waitpid(pid,os.WNOHANG)\n                if done:wait_status=status;break\n                if time.monotonic()>=deadline:\n                    os.kill(pid,signal.SIGKILL);done,wait_status=os.waitpid(pid,0);assert done==pid;break\n                time.sleep(0.01)\n            child_clean=os.WIFEXITED(wait_status) and os.WEXITSTATUS(wait_status)==0\n        if pidfd is not None:os.close(pidfd)\n        no_waitable();identity();source_held=True;after_root=root_identity();after_fd=fd_identity();after_protected=protected_identity()\n        complete=(not children() and not unix_entries() and child_clean and after_root==root_before and after_fd==fd_before and after_protected==protected_before)\n    except BaseException as error:\n        cleanup_error=type(error).__name__;diagnostic(error,\'ROOT_EXEC_CLEANUP_DIAGNOSTIC\')\n    print(json.dumps({\'status\':\'ROOT_EXEC_FINAL\',\'case\':\'exec-peer\',\'observations_requested\':1,\'outcome\':outcome,\'original_observation_error_reraised\':failed,\'peer_pid\':pid,\'peer_wait_status\':wait_status,\'child_normal_exit0\':child_clean,\'children_after\':list(children()),\'abstract_fixtures_after\':list(unix_entries()),\'root_before\':root_before,\'root_after\':root_identity(),\'fd_before\':fd_before,\'fd_after\':fd_identity(),\'protected_before\':protected_before,\'protected_after\':protected_identity(),\'source_identity_held\':source_held,\'cleanup_complete\':complete,\'cleanup_error_class\':cleanup_error,\'qualified\':False,\'phase_ready\':False,\'provider_calls\':0,\'target_or_P0_acceptance\':False}),flush=True)\n    if not failed and not complete:raise RuntimeError(\'ROOT_EXEC_CLEANUP_UNCONFIRMED\')\n# A completed diagnostic always remains non-acceptance, including a returned stamp.\nraise SystemExit(1)\n'


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def image_id() -> str:
    return subprocess.check_output(
        ["docker", "image", "inspect", TAG, "--format", "{{.Id}}"], encoding="utf-8"
    ).strip()


def validate_source(frozen: Path, manifest: dict[str, object], expected_head: str) -> None:
    source = frozen / "source"
    assert not source.is_symlink() and source.resolve().parent == frozen
    for name in ("manifest.json", "frozen.zip"):
        item = frozen / name
        assert stat.S_ISREG(item.lstat().st_mode) and not item.is_symlink()
    assert manifest["head"] == expected_head and re.fullmatch(r"[0-9a-f]{40}", expected_head)
    assert manifest["all_git_blobs_match"] is True
    files = manifest["files"]
    assert type(files) is dict and len(files) == manifest["file_count"]
    actual = set()
    for entry in source.rglob("*"):
        assert not entry.is_symlink() and not entry.is_junction()
        details = entry.lstat()
        assert stat.S_ISDIR(details.st_mode) or stat.S_ISREG(details.st_mode)
        if stat.S_ISREG(details.st_mode):
            actual.add(entry.relative_to(source).as_posix())
    assert actual == set(files), (sorted(actual - set(files)), sorted(set(files) - actual))
    for name, pin in files.items():
        assert type(name) is str and not name.startswith("/") and "\\" not in name
        assert all(part not in {"", ".", ".."} for part in name.split("/"))
        path = source / name
        assert source.resolve() in path.resolve().parents
        for parent in path.parents:
            if parent == source:
                break
            assert stat.S_ISDIR(parent.lstat().st_mode) and not parent.is_symlink()
        assert stat.S_ISREG(path.lstat().st_mode) and not path.is_symlink()
        assert sha(path) == pin, name
    assert sha(frozen / "frozen.zip") == manifest["archive_sha256"]
    for name, pin in PINS.items():
        assert files.get(name) == pin and sha(source / name) == pin, name
    test = ast.parse((source / "tests/unit/deploy/test_brain_clock_probe.py").read_text(encoding="utf-8"))
    names = {n.name for n in test.body if isinstance(n, ast.FunctionDef)}
    assert {"_native", "_native_child", "_inspect_native_peer", "_reap_owned"} <= names


def normalize_inspected_mount_metadata(row):
    if type(row) is not dict:raise RuntimeError('OWNED_INSPECT_METADATA_REFUSED')
    if not {'mounts','tmpfs','configured_volumes','readonly_rootfs'}<=set(row):
        raise RuntimeError('OWNED_INSPECT_METADATA_REFUSED')
    normalized=dict(row)
    nulls=[]
    for name in ('tmpfs','configured_volumes'):
        if normalized[name] is None:
            normalized[name]={}
            nulls.append(name)
        if type(normalized[name]) is not dict or len(normalized[name])>64:
            raise RuntimeError('OWNED_INSPECT_METADATA_REFUSED')
        for destination,value in normalized[name].items():
            if type(destination) is not str or not destination.startswith('/')or len(destination)>1024:
                raise RuntimeError('OWNED_INSPECT_METADATA_REFUSED')
            if name=='tmpfs':
                if type(value) is not str or len(value)>1024:raise RuntimeError('OWNED_INSPECT_METADATA_REFUSED')
            elif value!={}:raise RuntimeError('OWNED_INSPECT_METADATA_REFUSED')
    mounts=normalized['mounts']
    if type(mounts) is not list or len(mounts)>64 or type(normalized['readonly_rootfs']) is not bool:
        raise RuntimeError('OWNED_INSPECT_METADATA_REFUSED')
    for mount in mounts:
        if type(mount) is not dict or set(mount)!={'destination','type','rw'}:
            raise RuntimeError('OWNED_INSPECT_METADATA_REFUSED')
        if (type(mount['destination']) is not str or not mount['destination'].startswith('/')
            or len(mount['destination'])>1024 or mount['type']not in {'bind','volume','tmpfs'}
            or type(mount['rw']) is not bool):raise RuntimeError('OWNED_INSPECT_METADATA_REFUSED')
    normalized['optional_nulls_normalized']=nulls
    return normalized

def run_owned_slot(spec, log: Path, timeout_s: int, gate, label: str, *, expected_step: str = "native-root2-version-control"):
    """Same six semaphore names; create/start/cleanup ONLY our returned full ID."""
    assert gate.SLOT_COUNT == 6 and gate.SLOT_PREFIX == "trader-linux-slot-"
    assert gate.SLOT_WAIT_S == 7200 and gate.SLOT_POLL_S == 10
    expected_owner = label
    assert type(expected_step) is str and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,79}",expected_step)
    assert dict(spec.labels).get(gate.LABEL_KEY+".step")==expected_step
    inspect_format = ('{"id":{{json .Id}},"name":{{json .Name}},"image":{{json .Image}},'
                      '"state":{{json .State.Status}},"running":{{json .State.Running}},'
                      '"exit_code":{{json .State.ExitCode}},"oom":{{json .State.OOMKilled}},'
                      '"user":{{json .Config.User}},"owner":{{json (index .Config.Labels "trader.root-audit.owner")}},'
                      '"label":{{json (index .Config.Labels "trader.linux-gate.label")}},'
                      '"step":{{json (index .Config.Labels "trader.linux-gate.step")}},'
                      '"network":{{json .HostConfig.NetworkMode}},"memory":{{json .HostConfig.Memory}},'
                      '"privileged":{{json .HostConfig.Privileged}},"cap_add":{{json .HostConfig.CapAdd}},'
                      '"security_opt":{{json .HostConfig.SecurityOpt}},"auto_remove":{{json .HostConfig.AutoRemove}},'
                      '"mounts":[{{range $i,$m := .Mounts}}{{if $i}},{{end}}{"destination":{{json $m.Destination}},"type":{{json $m.Type}},"rw":{{json $m.RW}}}{{end}}],'
                      '"tmpfs":{{json (index .HostConfig "Tmpfs")}},"configured_volumes":{{json (index .Config "Volumes")}},'
                      '"readonly_rootfs":{{json .HostConfig.ReadonlyRootfs}}}')
    ownership = {"owner":expected_owner,"owned_id":None,"slot":None,"created":False,
                 "started_immediately":False,"removed":False,"cleanup_completed":False,
                 "foreign_touches":0,"same_official_slots":6,"native_timeout_s":timeout_s,
                 "slot_wait_bound_s":gate.SLOT_WAIT_S,"auto_remove":False}
    report = log.parent / "owned-container.json"
    started = time.monotonic()
    deadline = started + gate.SLOT_WAIT_S
    owned_id = None
    slot = None
    process = None
    exit_code = None
    timed_out = False
    stdout_handle = None

    def docker(argv, timeout=30):
        return subprocess.run(argv,capture_output=True,text=True,encoding="utf-8",
                              errors="replace",check=False,timeout=timeout)

    def inspect_owned():
        assert owned_id is not None and re.fullmatch(r"[0-9a-f]{64}",owned_id)
        done = docker(["docker","inspect","--format",inspect_format,owned_id])
        if done.returncode != 0:
            # Closed diagnostics only; do not persist arbitrary Docker stderr.
            ownership['inspect_failure']={'exit':done.returncode,
                'stderr_utf8_bytes':len(done.stderr.encode('utf-8')),
                'stderr_utf8_sha256':hashlib.sha256(done.stderr.encode('utf-8')).hexdigest()}
            raise RuntimeError("OWNED_CONTAINER_INSPECT_UNAVAILABLE")
        if len(done.stdout.encode('utf-8'))>65536:
            raise RuntimeError("OWNED_CONTAINER_INSPECT_METADATA_LIMIT")
        row = json.loads(done.stdout)
        row = normalize_inspected_mount_metadata(row)
        assert row["id"] == owned_id and row["name"] == "/" + slot
        assert row["owner"] == expected_owner and row["label"] == label
        assert row["step"] == expected_step
        assert row["image"] == IMAGE and row["user"] == "0:0"
        assert row["network"] == "none" and row["memory"] == 4*1024**3
        assert row["privileged"] is False and row["auto_remove"] is False
        assert row["cap_add"] in (None,[]) and row["security_opt"] in (None,[])
        return row

    try:
        # Docker create is the atomic semaphore; busy foreign names are never
        # inspected, stopped, removed, or passed to a stale-lock sweeper here.
        stdout_handle = log.open("wb")
        while owned_id is None:
            for index in range(6):
                if time.monotonic() >= deadline:
                    raise RuntimeError("ROOT_AUDIT_ALL_SLOTS_BUSY_WINDOW_EXHAUSTED")
                candidate = "trader-linux-slot-" + str(index)
                argv = gate.create_args(spec,candidate)
                assert argv.count("--rm") == 1
                argv.remove("--rm")  # retain for immediate exited-ID inspect+rm
                created = docker(argv)
                if created.returncode == 0:
                    value = created.stdout.strip()
                    if re.fullmatch(r"[0-9a-f]{64}",value) is None:
                        raise RuntimeError("ROOT_AUDIT_CREATE_ID_UNAVAILABLE")
                    owned_id,slot = value,candidate
                    # Start immediately, before receipt writes or other probes.
                    process = subprocess.Popen(["docker","start","--attach",owned_id],
                                               stdout=stdout_handle,stderr=subprocess.STDOUT)
                    ownership.update(owned_id=owned_id,slot=slot,created=True,
                                     started_immediately=True,create_argv=argv)
                    report.write_text(json.dumps(ownership,indent=2)+"\n",encoding="utf-8",newline="\n")
                    break
                if "already in use" not in created.stderr:
                    raise RuntimeError("ROOT_AUDIT_CREATE_REFUSED")
            if owned_id is None:
                elapsed = int((time.monotonic()-started)*1000)
                (log.parent/"slot-progress.json").write_text(json.dumps({"status":"WAITING_SAME_SIX_OFFICIAL_SLOTS","elapsed_ms":elapsed,"wait_bound_s":7200,"foreign_touches":0})+"\n",encoding="utf-8",newline="\n")
                time.sleep(min(10,max(0,deadline-time.monotonic())))
        try:
            exit_code = process.wait(timeout=timeout_s)
        except subprocess.TimeoutExpired:
            timed_out = True
            row = inspect_owned()
            ownership["timeout_observation"] = row
            if row["running"]:
                docker(["docker","kill",owned_id])
            try:exit_code = process.wait(timeout=30)
            except subprocess.TimeoutExpired:
                process.terminate()
                try:process.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    process.kill();process.wait(timeout=5)
                raise RuntimeError("OWNED_ATTACH_DID_NOT_FINISH") from None
    finally:
        # Capture/inspect/remove our full ID immediately, BEFORE caller's slow
        # all-source/ZIP hashes. A foreign stale sweeper race is not success.
        if owned_id is not None:
            try:
                observed = inspect_owned()
                ownership["immediate_inspect"] = observed
                if observed["running"]:
                    docker(["docker","kill",owned_id])
                    if process is not None:
                        try:process.wait(timeout=30)
                        except subprocess.TimeoutExpired:
                            process.terminate()
                            try:process.wait(timeout=5)
                            except subprocess.TimeoutExpired:
                                process.kill();process.wait(timeout=5)
                    observed = inspect_owned()
                    ownership["after_owned_kill_inspect"] = observed
                assert observed["state"] in {"created","exited","dead"} and not observed["running"]
                removed = docker(["docker","rm","--volumes",owned_id])
                ownership["remove_exit"] = removed.returncode
                assert removed.returncode == 0
                absent = docker(["docker","inspect",owned_id])
                ownership["removed"] = (
                    absent.returncode == 1
                    and absent.stdout.strip() == "[]"
                    and absent.stderr.strip().endswith(owned_id)
                    and absent.stderr.strip().casefold()
                    == ("error: no such object: " + owned_id).casefold()
                )
                ownership["cleanup_completed"] = ownership["removed"]
            except BaseException as cleanup_error:
                ownership["cleanup_error_type"] = type(cleanup_error).__name__
                ownership["cleanup_completed"] = False
        if stdout_handle is not None:
            stdout_handle.close()
        ownership["attach_exit"] = exit_code
        ownership["timed_out"] = timed_out
        ownership["slot_wait_elapsed_ms"] = int((time.monotonic()-started)*1000)
        report.write_text(json.dumps(ownership,indent=2)+"\n",encoding="utf-8",newline="\n")
    if not ownership["cleanup_completed"]:
        raise RuntimeError("OWNED_ROOT_AUDIT_CLEANUP_UNCONFIRMED")
    text = log.read_text(encoding="utf-8",errors="replace")
    try:result = gate.find_result(text)
    except ValueError:result = None
    return gate.ContainerOutcome(slot,exit_code,log,result,timed_out),ownership




CLOSED_SOURCES = {'/work/deploy/router/brain_clock_probe.py': {'functions': ['<module>', '__init__', '__post_init__', '_alive', '_boot_id', '_clock_data', '_clock_domain', '_clock_feature_domain', '_clock_features', '_clock_identity', '_clock_mounts', '_clock_native', '_clock_proc_fd', '_clock_status', '_credentials', '_directory_identity', '_file_identity', '_guard_bytes', '_load_guard', '_mono', '_require', '_root', '_start_ticks', 'close', 'measure', 'observe_peer', 'snapshot'], 'lines': 394}, '/work/deploy/router/brain_startup_coordinator.py': {'functions': ['<module>', '__call__', '_boot_id', '_bounds', '_canonical', '_check_parents', '_clock_context', '_clock_data', '_clock_data_fd', '_clock_domain', '_clock_feature_domain', '_clock_features', '_clock_identity', '_clock_link', '_clock_link_fd', '_clock_mount_row', '_clock_mounts', '_clock_native', '_clock_ns_value', '_clock_offsets', '_clock_open_feature', '_clock_path', '_clock_proc_fd', '_clock_read_fd', '_clock_status', '_clock_under', '_dir_identity', '_directory', '_file', '_file_identity', '_identity', '_image', '_installed_due', '_installed_inputs', '_mono', '_object', '_observation', '_operation_context', '_operation_main', '_operational_row_failure', '_pairs', '_parent', '_projection_absent', '_projection_bytes', '_projection_rows', '_projection_structure', '_publication_directory', '_publication_parent', '_publish', '_read', '_read_entry', '_release_record', '_remove_temp', '_rename_new', '_replace_entry', '_root', '_row_structure', '_same_inputs', '_time_namespace', '_withdraw_expected', '_withdraw_installed_projection', '_withdraw_removed', '_write_all', 'coordinate', 'coordinate_installed', 'from_paths', 'fs_type', 'installed_providers', 'open_at', 'read_installed_projection', 'shared_mount', 'verify_installed_projection_absence'], 'lines': 1536}, '/usr/local/lib/trader-vps/brain_startup_coordinator.py': {'functions': ['<module>', '__call__', '_boot_id', '_bounds', '_canonical', '_check_parents', '_clock_context', '_clock_data', '_clock_data_fd', '_clock_domain', '_clock_feature_domain', '_clock_features', '_clock_identity', '_clock_link', '_clock_link_fd', '_clock_mount_row', '_clock_mounts', '_clock_native', '_clock_ns_value', '_clock_offsets', '_clock_open_feature', '_clock_path', '_clock_proc_fd', '_clock_read_fd', '_clock_status', '_clock_under', '_dir_identity', '_directory', '_file', '_file_identity', '_identity', '_image', '_installed_due', '_installed_inputs', '_mono', '_object', '_observation', '_operation_context', '_operation_main', '_operational_row_failure', '_pairs', '_parent', '_projection_absent', '_projection_bytes', '_projection_rows', '_projection_structure', '_publication_directory', '_publication_parent', '_publish', '_read', '_read_entry', '_release_record', '_remove_temp', '_rename_new', '_replace_entry', '_root', '_row_structure', '_same_inputs', '_time_namespace', '_withdraw_expected', '_withdraw_installed_projection', '_withdraw_removed', '_write_all', 'coordinate', 'coordinate_installed', 'from_paths', 'fs_type', 'installed_providers', 'open_at', 'read_installed_projection', 'shared_mount', 'verify_installed_projection_absence'], 'lines': 1536}, '/work/deploy/router/supervisor.py': {'functions': ['<module>', '__init__', '__post_init__', '__repr__', '_abort', '_brain_attestd_shape', '_brain_helper_shape', '_brain_listener_shape', '_brain_role_shape', '_brain_runner_shape', '_brain_ssh_shape', '_child_exec', '_close_child_channels', '_close_log', '_control_request', '_descendants', '_drain', '_exited', '_feed_log', '_fork_exec', '_generation', '_helper_allows', '_helper_consumers', '_helper_deadline', '_helper_endpoint', '_helper_file_identity', '_helper_live', '_helper_match', '_helper_tick', '_installation_begin', '_installation_cancel', '_installation_capture', '_installation_check', '_installation_drain', '_installation_due', '_installation_finish', '_installation_invalidate', '_installation_poll', '_installation_retry', '_installation_tick', '_invalidate_helper', '_json_object', '_object', '_on_signal', '_owned_pidfd', '_reap', '_require_directory_custody', '_require_helper_generation', '_require_installation', '_rotate', '_signal_descendants', '_signal_group', '_start_tick', '_state_owner', '_stop_tick', '_terminate', '_watchdog', 'accept', 'byte_patterns', 'check', 'clean', 'close', 'command', 'core_service', 'emit', 'environment', 'exited', 'harden_root', 'heartbeat_fresh', 'listen', 'mask_chunk', 'mono_ns', 'patterns', 'peer_allowed', 'pipe', 'poll', 'read', 'ready', 'request_restart', 'serve', 'start', 'status', 'stop', 'take_fifo', 'take_root_key', 'target', 'tick', 'wall_ns', 'write'], 'lines': 2055}}

def parse_native_objects(text):
    """Pure DATA parser; no native authority, no duplicate/replayed result acceptance."""
    assert type(text) is str and len(text.encode("utf-8")) <= 16 * 1024**2
    def pairs(items):
        value = {}
        for key, item in items:
            if key in value:
                raise ValueError("DUPLICATE_NATIVE_METADATA")
            value[key] = item
        return value
    result = []
    gate_records = []
    for line in text.splitlines():
        if line.startswith("{"):
            value = json.loads(line, object_pairs_hook=pairs)
            assert type(value) is dict
            result.append(value)
        elif line.startswith("LINUX-GATE-RESULT "):
            gate_records.append(json.loads(line.removeprefix("LINUX-GATE-RESULT "), object_pairs_hook=pairs))
    assert len(gate_records) == 1 and type(gate_records[0]) is dict
    return result, gate_records[0]


def classify_diagnostic(objects, native, ownership, *, exit_code, timed_out, source_held, image_before, image_after, label):
    """Pure DATA only: diagnostic completeness never grants product/P0 acceptance."""
    allowed = {"ROOT_EXEC_PRECONDITIONS", "ROOT_EXEC_COMMAND", "ROOT_EXEC_PEER_FACTS", "ROOT_EXEC_FINAL", "ROOT_EXEC_PEER_DIAGNOSTIC", "ROOT_EXEC_OBSERVATION_RETURNED"}
    statuses = {name: [v for v in objects if type(v) is dict and v.get("status") == name] for name in allowed}
    result = dict(diagnostic_complete=False, resources_held=False, outcome="INCOMPLETE", preconditions=statuses["ROOT_EXEC_PRECONDITIONS"], commands=statuses["ROOT_EXEC_COMMAND"], peer_facts=statuses["ROOT_EXEC_PEER_FACTS"], finals=statuses["ROOT_EXEC_FINAL"], diagnostics=statuses["ROOT_EXEC_PEER_DIAGNOSTIC"], observations_returned=statuses["ROOT_EXEC_OBSERVATION_RETURNED"], qualified=False, phase_ready=False)
    def integer(value, minimum=0, maximum=2**63-1):
        assert type(value) is int and minimum <= value <= maximum
    def sequence(value, count):
        assert type(value) is list and len(value) == count
        for item in value:
            integer(item)
    def root(value):
        assert type(value) is dict and set(value) == {"pid", "uid4", "gid4", "caps", "nnp", "seccomp", "dumpable", "kernel_release"}
        integer(value["pid"], 1)
        sequence(value["uid4"], 4); sequence(value["gid4"], 4)
        assert value["uid4"] == value["gid4"] == [0]*4
        assert value["caps"] == {"CapEff": "00000000a80425fb", "CapPrm": "00000000a80425fb", "CapInh": "0000000000000000", "CapAmb": "0000000000000000", "CapBnd": "00000000a80425fb"}
        integer(value["nnp"], 0, 1); integer(value["seccomp"], 0, 2); integer(value["dumpable"], 0, 2)
        assert type(value["kernel_release"]) is str and re.fullmatch(r"[A-Za-z0-9._+-]{1,128}", value["kernel_release"])
    def fd_map(value):
        assert type(value) is dict and 3 <= len(value) <= 64
        for key, item in value.items():
            assert type(key) is str and re.fullmatch(r"(?:0|[1-9][0-9]{0,8})", key)
            sequence(item, 7)
    try:
        assert type(objects) is list and len(objects) <= 16
        assert all(type(v) is dict and v.get("status") in allowed for v in objects)
        for name in ("ROOT_EXEC_PRECONDITIONS", "ROOT_EXEC_COMMAND", "ROOT_EXEC_PEER_FACTS", "ROOT_EXEC_FINAL"):
            assert len(statuses[name]) == 1
        assert len(objects) == 5
        pre = statuses["ROOT_EXEC_PRECONDITIONS"][0]; command = statuses["ROOT_EXEC_COMMAND"][0]
        peer = statuses["ROOT_EXEC_PEER_FACTS"][0]; final = statuses["ROOT_EXEC_FINAL"][0]
        assert type(exit_code) is int and exit_code == 1 and timed_out is False and source_held is True
        assert image_before == image_after == IMAGE
        assert type(ownership) is dict
        for field in ("created", "started_immediately", "removed", "cleanup_completed"):
            assert ownership[field] is True
        assert ownership["foreign_touches"] == 0 and type(ownership["foreign_touches"]) is int
        assert ownership["same_official_slots"] == 6 and ownership["slot_wait_bound_s"] == 7200 and ownership["native_timeout_s"] == 300
        assert ownership["auto_remove"] is False and ownership["timed_out"] is False
        integer(ownership["remove_exit"], 0, 0); integer(ownership["attach_exit"], 1, 1)
        assert ownership["owner"] == label
        assert not {"timeout_observation", "after_owned_kill_inspect", "cleanup_error_type", "inspect_failure"} & set(ownership)
        assert type(ownership["owned_id"]) is str and re.fullmatch(r"[0-9a-f]{64}", ownership["owned_id"])
        assert re.fullmatch(r"trader-linux-slot-[0-5]", ownership["slot"])
        inspected = ownership["immediate_inspect"]
        assert type(inspected) is dict and set(inspected) == {"id", "name", "image", "state", "running", "exit_code", "oom", "user", "owner", "label", "step", "network", "memory", "privileged", "cap_add", "security_opt", "auto_remove", "mounts", "tmpfs", "configured_volumes", "readonly_rootfs", "optional_nulls_normalized"}
        assert inspected["id"] == ownership["owned_id"] and inspected["name"] == "/" + ownership["slot"]
        integer(inspected["exit_code"], 1, 1)
        assert inspected["image"] == IMAGE and inspected["state"] == "exited" and inspected["running"] is False and inspected["oom"] is False
        assert inspected["user"] == "0:0" and inspected["owner"] == inspected["label"] == label and inspected["step"] == "native-clock-exec-peer-diagnostic"
        assert inspected["network"] == "none" and type(inspected["memory"]) is int and inspected["memory"] == 4*1024**3
        assert inspected["privileged"] is inspected["auto_remove"] is inspected["readonly_rootfs"] is False
        assert inspected["cap_add"] in (None, []) and inspected["security_opt"] in (None, [])
        assert inspected["tmpfs"] == inspected["configured_volumes"] == {}
        assert type(inspected["optional_nulls_normalized"]) is list and len(set(inspected["optional_nulls_normalized"])) == len(inspected["optional_nulls_normalized"]) and set(inspected["optional_nulls_normalized"]) <= {"tmpfs", "configured_volumes"}
        assert type(inspected["mounts"]) is list and len(inspected["mounts"]) == 3
        assert sorted(inspected["mounts"], key=lambda v: v["destination"]) == [dict(destination="/clock-exec-frozen-manifest.json", type="bind", rw=False), dict(destination="/scratch", type="volume", rw=True), dict(destination="/src", type="bind", rw=False)]
        for mount in inspected["mounts"]:
            assert set(mount) == {"destination", "type", "rw"} and type(mount["rw"]) is bool
        result["resources_held"] = True
        assert type(native) is dict and native["python"] == "3.14.8" and native["machine"] == "x86_64"
        assert set(native["steps"]) == {"snapshot", "install", "run"}
        snapshot = native["steps"]["snapshot"]
        assert snapshot["exit"] == 0 and snapshot["files"] == 2022 and snapshot["skipped"] == 0
        integer(snapshot["exit"], 0, 0); integer(snapshot["files"], 2022, 2022); integer(snapshot["skipped"], 0, 0)
        integer(native["steps"]["install"]["exit"], 0, 0); integer(native["steps"]["run"]["exit"], 1, 1)
        assert set(pre) == {"status", "root", "head", "archive", "pins", "source_readonly", "protected_identity", "synthetic_peer", "provider_calls", "phase_ready"}
        root(pre["root"])
        assert pre["head"] == "a65a8706fd93253d5a132323507e38b3d9155056" and pre["archive"] == "9cc73ccfbf08a266051f5f56fa8f2dc70af4bb49ef1d81b8f5f08c5404b872b7" and pre["pins"] == PINS
        assert pre["source_readonly"] is pre["synthetic_peer"] is True and pre["provider_calls"] == 0 and pre["phase_ready"] is False
        protected = pre["protected_identity"]; sequence(protected, 9)
        assert stat.S_ISREG(protected[2]) and stat.S_IMODE(protected[2]) == 0o644 and protected[3:6] == [0, 0, 1] and protected[6] > 0
        assert set(command) == {"status", "service", "command_prefix", "interpreter", "program_sha256", "synthetic_metadata_program", "no_environment_output"}
        assert command["service"] == "attestd" and command["command_prefix"] == ["/usr/bin/setpriv", "--reuid=1120", "--regid=1120", "--groups=1110", "--no-new-privs", "--bounding-set=-all", "--inh-caps=-all", "--ambient-caps=-all", "--", "/usr/bin/prlimit", "--core=0", "--nproc=128", "--"]
        assert command["interpreter"] == "/opt/venv/bin/python" and command["program_sha256"] == "411f12523a254695e8221840e76c70e870ec80f5d1cff2778028de920126e174" and command["synthetic_metadata_program"] is command["no_environment_output"] is True
        assert set(peer) == {"status", "peer", "peer_pidfd", "metadata", "classification"}
        sequence(peer["peer"], 3); integer(peer["peer_pidfd"], 3)
        assert peer["peer"][0] > 0 and peer["peer"][1:] == [1120, 1120]
        assert peer["classification"] == "ACTUAL_SYNTHETIC_EXEC_PEER_DATA_NOT_PRODUCTION_AUTHORITY"
        data = peer["metadata"]
        assert type(data) is dict and set(data) == {"pid", "start_ticks", "uid4", "gid4", "caps", "nnp", "seccomp", "groups", "dumpable", "anchors", "features", "core_limits"}
        integer(data["pid"], 1); integer(data["start_ticks"], 1)
        assert data["pid"] == peer["peer"][0] and data["pid"] != pre["root"]["pid"]
        sequence(data["uid4"], 4); sequence(data["gid4"], 4)
        assert data["uid4"] == data["gid4"] == [1120]*4 and data["caps"] == {n:"0000000000000000" for n in ("CapEff", "CapPrm", "CapInh", "CapAmb", "CapBnd")}
        integer(data["nnp"], 1, 1); integer(data["seccomp"], 0, 2); integer(data["dumpable"], 0, 2)
        sequence(data["groups"], 1); sequence(data["core_limits"], 2)
        assert data["groups"] == [1110] and data["core_limits"] == [0, 0]
        assert type(data["anchors"]) is list and len(data["anchors"]) == 2
        for anchor in data["anchors"]:
            sequence(anchor, 6); assert anchor[1] > 0 and stat.S_ISDIR(anchor[2]) and anchor[5] > 0
        assert type(data["features"]) is list and len(data["features"]) == 3
        for index, feature in enumerate(data["features"]):
            assert feature is None or (type(feature) is str and re.fullmatch(r"time:\[[1-9][0-9]{0,19}\]" if index < 2 else r"[0-9a-f]{64}", feature))
        assert set(final) == {"status", "case", "observations_requested", "outcome", "original_observation_error_reraised", "peer_pid", "peer_wait_status", "child_normal_exit0", "children_after", "abstract_fixtures_after", "root_before", "root_after", "fd_before", "fd_after", "protected_before", "protected_after", "source_identity_held", "cleanup_complete", "cleanup_error_class", "qualified", "phase_ready", "provider_calls", "target_or_P0_acceptance"}
        assert final["case"] == "exec-peer" and type(final["observations_requested"]) is int and final["observations_requested"] == 1
        assert final["peer_pid"] == data["pid"] and type(final["peer_wait_status"]) is int and final["peer_wait_status"] == 0
        assert final["child_normal_exit0"] is final["source_identity_held"] is final["cleanup_complete"] is True and final["cleanup_error_class"] is None
        assert final["children_after"] == final["abstract_fixtures_after"] == []
        root(final["root_after"])
        assert final["root_before"] == final["root_after"] == pre["root"]
        fd_map(final["fd_before"]); fd_map(final["fd_after"])
        assert final["fd_before"] == final["fd_after"] and final["protected_before"] == final["protected_after"] == protected
        assert final["qualified"] is final["phase_ready"] is final["target_or_P0_acceptance"] is False and final["provider_calls"] == 0
        errors = statuses["ROOT_EXEC_PEER_DIAGNOSTIC"]; returned = statuses["ROOT_EXEC_OBSERVATION_RETURNED"]
        if final["outcome"] == "HELD":
            assert final["original_observation_error_reraised"] is True and len(errors) == 1 and not returned
            error = errors[0]
            assert set(error) == {"status", "case", "contexts", "truncated", "classification", "target_or_P0_acceptance"}
            assert error["case"] == "exec-peer" and error["classification"] == "DIAGNOSTIC_DATA_ONLY" and error["target_or_P0_acceptance"] is False and error["truncated"] is False
            assert type(error["contexts"]) is list and 1 <= len(error["contexts"]) <= 8 and len(json.dumps(error, ensure_ascii=True).encode("ascii")) <= 8192
            assert error["contexts"][0]["exception_class"] == "ClockProbeHeldError"
            frames = 0
            names = {"ClockProbeHeldError", "_ClockDomainError", "OSError", "PermissionError", "FileNotFoundError", "ProcessLookupError", "NotADirectoryError", "IsADirectoryError", "InterruptedError", "BlockingIOError", "ValueError", "RuntimeError", "TypeError", "AttributeError", "ImportError", "OverflowError", "AssertionError", "KeyboardInterrupt", "SystemExit", "TimeoutError"}
            for depth, context in enumerate(error["contexts"]):
                assert type(context) is dict and set(context) == {"exception_class", "errno", "frames", "depth"} and context["exception_class"] in names
                integer(context["depth"], depth, depth)
                assert context["errno"] is None or type(context["errno"]) is int
                assert type(context["frames"]) is list and len(context["frames"]) <= 8
                for frame in context["frames"]:
                    assert type(frame) is dict and set(frame) == {"source", "function", "line"}
                    source = CLOSED_SOURCES[frame["source"]]
                    assert frame["function"] in source["functions"]; integer(frame["line"], 1, source["lines"])
                frames += len(context["frames"])
            assert 0 < frames <= 24
        else:
            assert final["outcome"] == "RETURNED_DATA_ONLY" and final["original_observation_error_reraised"] is False and len(returned) == 1 and not errors
            row = returned[0]
            assert set(row) == {"status", "peer_pid", "peer_start_ticks", "domain", "target_or_P0_acceptance"}
            assert row["peer_pid"] == data["pid"] and row["peer_start_ticks"] == data["start_ticks"] and row["target_or_P0_acceptance"] is False
            assert type(row["domain"]) is str and re.fullmatch(r"(?:time:\[[1-9][0-9]{0,19}\]|kernel-global)", row["domain"])
        result.update(diagnostic_complete=True, outcome=final["outcome"])
    except (AssertionError, KeyError, TypeError, ValueError, AttributeError, OverflowError):
        pass
    return result


def main() -> int:
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--frozen',type=Path,required=True)
    parser.add_argument('--expected-head',required=True)
    parser.add_argument('--label',required=True)
    args=parser.parse_args()
    assert re.fullmatch('[A-Za-z0-9][A-Za-z0-9_.-]{0,79}',args.label)
    out=HERE/args.label;out.mkdir()
    receipt={'state':'PREPARING','qualified':False,'phase_ready':False,'case':'exec-peer','native_executed':False}
    path=out/'result.json'
    def save():path.write_text(json.dumps(receipt,indent=2)+'\n',encoding='utf-8',newline='\n')
    save()
    frozen=args.frozen.resolve(strict=True)
    assert CACHE.resolve() in frozen.parents and frozen==Path('C:/Users/NSDAA/CRYPTO/.cache/p6-full-closure/account-custody-v1/clock-probe-root-first/production-exec-peer-diagnostic-v1/a65-v5/frozen-a65-clean').resolve(strict=True)
    raw=(frozen/'manifest.json').read_bytes();manifest=json.loads(raw.decode('utf-8'))
    validate_source(frozen,manifest,args.expected_head)
    assert args.expected_head=='a65a8706fd93253d5a132323507e38b3d9155056' and manifest['file_count']==2022 and manifest['archive_sha256']=='9cc73ccfbf08a266051f5f56fa8f2dc70af4bb49ef1d81b8f5f08c5404b872b7'
    assert hashlib.sha256(raw).hexdigest()=='5bb095bf387d0fd8f097185b7fde020f8b50fd3604b4b5eb9d3e3c02ae36e247'
    instrumentation_paths=(Path(__file__),HERE/'container_driver.py',HERE/'peer_program.py',HERE/'classifier.py',HERE/'owned-root-inspector-v5-source.py')
    instrumentation_before={item.name:sha(item) for item in instrumentation_paths}
    assert (HERE/'container_driver.py').read_bytes()==CONTAINER_DRIVER.encode('utf-8')
    assert instrumentation_before['peer_program.py']=='411f12523a254695e8221840e76c70e870ec80f5d1cff2778028de920126e174'
    assert instrumentation_before['owned-root-inspector-v5-source.py']=='71c73a4e42111520269089d9447c4031f442bb5fa1c241d6d6374607a7c9ebf6'
    image_before=image_id();assert image_before==IMAGE
    assert sys.dont_write_bytecode is True
    spec=importlib.util.spec_from_file_location('p6_clock_exec_frozen_gate',frozen/'source/scripts/linux_gate.py')
    assert spec is not None and spec.loader is not None
    gate=importlib.util.module_from_spec(spec);sys.modules[spec.name]=gate;spec.loader.exec_module(gate)
    gate.validate_label(args.label)
    inner_command=gate.inner_command('run',rest=(gate.VENV_PYTHON,'-I','-B','-c',CONTAINER_DRIVER,'5bb095bf387d0fd8f097185b7fde020f8b50fd3604b4b5eb9d3e3c02ae36e247',args.expected_head,manifest['archive_sha256']))
    assert inner_command[:2]==(gate.VENV_PYTHON,'-I')
    inner_command=(*inner_command[:2],'-B',*inner_command[2:])
    container=gate.ContainerSpec(image=TAG,command=inner_command,user='0:0',network=False,mounts=(gate.source_mount(frozen/'source'),gate.Mount(target=gate.SCRATCH),gate.Mount(target=MANIFEST_TARGET,source=str(frozen/'manifest.json'),kind='bind',readonly=True)),labels=((gate.LABEL_KEY,'1'),(gate.LABEL_KEY+'.label',args.label),(gate.LABEL_KEY+'.step','native-clock-exec-peer-diagnostic'),('trader.root-audit.owner',args.label)))
    argv=gate.create_args(container,'trader-linux-slot-0');assert argv.count('--rm')==1;argv.remove('--rm')
    assert container.platform=='linux/amd64' and container.user=='0:0' and not container.network
    assert '--privileged' not in argv and '--cap-add' not in argv and '--security-opt' not in argv and argv[argv.index('--network')+1]=='none'
    receipt.update(state='RUNNING',head=args.expected_head,archive_sha256=manifest['archive_sha256'],manifest_sha256='5bb095bf387d0fd8f097185b7fde020f8b50fd3604b4b5eb9d3e3c02ae36e247',file_count=2022,image_before=image_before,runner_sha256=sha(Path(__file__)),docker_create_argv_template=argv,instrumentation_before=instrumentation_before,native_requested=True,native_executed=False);save()
    completed=None;ownership=None
    try:
        completed,ownership=run_owned_slot(container,out/'raw.log',300,gate,args.label,expected_step='native-clock-exec-peer-diagnostic')
    finally:
        own=out/'owned-container.json'
        if own.exists():receipt['owned_container']=json.loads(own.read_text(encoding='utf-8'))
        try:
            validate_source(frozen,manifest,args.expected_head);assert (frozen/'manifest.json').read_bytes()==raw
            receipt['source_zip_manifest_before_after_held']=True
        except BaseException:receipt['source_zip_manifest_before_after_held']=False
        try:
            receipt['instrumentation_after']={item.name:sha(item) for item in instrumentation_paths}
            receipt['instrumentation_before_after_held']=receipt['instrumentation_after']==instrumentation_before
        except BaseException:receipt['instrumentation_before_after_held']=False
        receipt['native_executed']=bool(receipt.get('owned_container',{}).get('started_immediately') is True)
        try:receipt['image_after']=image_id()
        except BaseException:receipt['image_after']=None
        if completed is None:receipt['state']='INTERRUPTED_OR_INFRA_PRESERVED'
        save()
    objects,strict_native=parse_native_objects((out/'raw.log').read_text(encoding='utf-8',errors='strict'))
    assert strict_native==completed.result
    classification=classify_diagnostic(objects,completed.result,ownership,exit_code=completed.exit_code,timed_out=completed.timed_out,source_held=(receipt['source_zip_manifest_before_after_held'] is True and receipt['instrumentation_before_after_held'] is True),image_before=image_before,image_after=receipt['image_after'],label=args.label)
    resource=classification['resources_held'];complete=classification['diagnostic_complete'];held=classification['outcome']=='HELD'
    pre=classification['preconditions'];commands=classification['commands'];peers=classification['peer_facts'];finals=classification['finals'];errors=classification['diagnostics'];returns=classification['observations_returned'];native=completed.result
    receipt.update(state=('DIAGNOSTIC_CAPTURED_HELD_NOT_ACCEPTANCE' if held else 'DIAGNOSTIC_CAPTURED_RETURNED_NOT_ACCEPTANCE') if complete else 'DIAGNOSTIC_INCOMPLETE_OR_UNEXPECTED_NOT_ACCEPTANCE',diagnostic_complete=complete,qualified=False,phase_ready=False,exit=completed.exit_code,timed_out=completed.timed_out,resources_held=resource,preconditions=pre,commands=commands,peer_facts=peers,finals=finals,diagnostics=errors,observations_returned=returns,native=native,log_sha256=sha(out/'raw.log'),owned_container_removed_immediately_before_host_hashes=bool(ownership and ownership['cleanup_completed']));save()
    print(json.dumps({k:receipt[k] for k in ['state','diagnostic_complete','qualified','exit','log_sha256']}),flush=True)
    return 1

if __name__=='__main__':
    try:raise SystemExit(main())
    except Exception as error:
        (HERE/'preflight-or-driver-failure.json').write_text(json.dumps({'state':'UNQUALIFIED_DRIVER_EXCEPTION','exception_class':type(error).__name__,'qualified':False,'phase_ready':False})+'\n',encoding='utf-8',newline='\n')
        raise SystemExit(1) from None
