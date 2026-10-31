"""Frozen metadata-only synthetic peer; no authority/credential/provider operation."""
import ctypes
import hashlib
import json
import os
import re
import resource
import socket
import stat
import struct
import sys

CAP=4096

def identity(info):
    return [info.st_dev,info.st_ino,info.st_mode,info.st_uid,info.st_gid,info.st_nlink]

def feature(directory,name,link):
    flags=(os.O_PATH if link else os.O_RDONLY|os.O_NONBLOCK)|os.O_NOFOLLOW|os.O_CLOEXEC
    try: fd=os.open(name,flags,dir_fd=directory)
    except FileNotFoundError: return None
    try:
        before=identity(os.fstat(fd))
        if link:
            assert stat.S_ISLNK(os.fstat(fd).st_mode)
            value=os.readlink('',dir_fd=fd)
            assert re.fullmatch(r'time:\[[1-9][0-9]{0,19}\]',value)
        else:
            assert stat.S_ISREG(os.fstat(fd).st_mode)
            data=os.read(fd,513)
            assert len(data)<=512 and not os.read(fd,1)
            value=hashlib.sha256(data).hexdigest()
        assert identity(os.fstat(fd))==before
        return value
    finally: os.close(fd)

def facts():
    pid=os.getpid()
    fields={x.split(':',1)[0]:x.split(':',1)[1].strip() for x in open('/proc/self/status',encoding='ascii').read().splitlines() if ':' in x}
    uid=[int(x) for x in fields['Uid'].split()];gid=[int(x) for x in fields['Gid'].split()]
    caps={n:fields[n] for n in ('CapEff','CapPrm','CapInh','CapAmb','CapBnd')}
    assert uid==gid==[1120]*4 and os.getresuid()==os.getresgid()==(1120,)*3
    assert all(re.fullmatch('[0-9a-f]{16}',v) and int(v,16)==0 for v in caps.values())
    assert fields['NoNewPrivs']=='1' and sorted(os.getgroups())==[1110]
    libc=ctypes.CDLL(None,use_errno=True)
    libc.prctl.argtypes=[ctypes.c_int,ctypes.c_ulong,ctypes.c_ulong,ctypes.c_ulong,ctypes.c_ulong]
    libc.prctl.restype=ctypes.c_int
    dumpable=libc.prctl(3,0,0,0,0)  # GET only; no credential or dumpable setter.
    assert dumpable in (0,1,2)
    flags=os.O_PATH|os.O_DIRECTORY|os.O_NOFOLLOW|os.O_CLOEXEC
    process=os.open('/proc/'+str(pid),flags)
    try:
        ns=os.open('ns',flags,dir_fd=process)
        try:
            anchors=[identity(os.fstat(process)),identity(os.fstat(ns))]
            features=[feature(ns,'time',True),feature(ns,'time_for_children',True),feature(process,'timens_offsets',False)]
            statfd=os.open('stat',os.O_RDONLY|os.O_NOFOLLOW|os.O_CLOEXEC,dir_fd=process)
            try: raw=os.read(statfd,4097);assert len(raw)<=4096 and not os.read(statfd,1)
            finally:os.close(statfd)
            assert raw.startswith(str(pid).encode()+b' (')
            ticks=int(raw.rsplit(b') ',1)[1].split()[19]);assert ticks>0
            assert anchors==[identity(os.fstat(process)),identity(os.fstat(ns))]
            assert anchors==[identity(os.stat('/proc/'+str(pid),follow_symlinks=False)),identity(os.stat('ns',dir_fd=process,follow_symlinks=False))]
            core=resource.getrlimit(resource.RLIMIT_CORE);assert core==(0,0)
            return {'pid':pid,'start_ticks':ticks,'uid4':uid,'gid4':gid,'caps':caps,'nnp':int(fields['NoNewPrivs']),'seccomp':int(fields['Seccomp']),'groups':sorted(os.getgroups()),'dumpable':dumpable,'anchors':anchors,'features':features,'core_limits':list(core)}
        finally:os.close(ns)
    finally:os.close(process)

assert len(sys.argv)==3 and re.fullmatch('@brain-clock-exec-peer-fixture-[1-9][0-9]*',sys.argv[1])
root_pid=int(sys.argv[2]);assert root_pid>0
with socket.socket(socket.AF_UNIX,socket.SOCK_STREAM) as channel:
    channel.settimeout(10)
    channel.connect('\0'+sys.argv[1][1:])
    server=struct.unpack('3i',channel.getsockopt(socket.SOL_SOCKET,socket.SO_PEERCRED,12))
    assert server==(root_pid,0,0)
    value=facts();assert facts()==value
    raw=json.dumps(value,sort_keys=True,separators=(',',':'),ensure_ascii=True).encode('ascii')
    assert len(raw)<=CAP
    channel.sendall(struct.pack('!I',len(raw))+raw)
    assert channel.recv(1)==b'x'
