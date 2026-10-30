import json
import os
import select
import signal
import socket
import struct
import sys
import tempfile
from pathlib import Path

assert sys.platform == 'linux' and os.getuid() == 0
assert os.uname().machine == 'x86_64'
results = []
with tempfile.TemporaryDirectory(prefix='p6-peer-probe-') as temporary:
    parent = Path(temporary)
    parent.chmod(0o711)
    for mode in ('root-listen', 'child-first-listen', 'child-relisten'):
        address = str(parent / (mode + '.sock'))
        listener = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        listener.bind(address)
        os.chmod(address, 0o666)
        if mode != 'child-first-listen':
            listener.listen(4)
        read_fd, write_fd = os.pipe2(os.O_CLOEXEC)
        child = os.fork()
        if child == 0:
            os.close(read_fd)
            os.setgroups([])
            os.setresgid(1120, 1120, 1120)
            os.setresuid(1120, 1120, 1120)
            try:
                if mode != 'root-listen':
                    listener.listen(4)
                os.write(write_fd, b'R')
                os.close(write_fd)
                listener.settimeout(5)
                stream, _ = listener.accept()
                with stream:
                    stream.sendall(b'1120 process accepted')
                listener.close()
            except BaseException:
                os._exit(1)
            os._exit(0)
        os.close(write_fd)
        try:
            assert select.select([read_fd], [], [], 5)[0]
            assert os.read(read_fd, 1) == b'R'
            with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as client:
                client.settimeout(5)
                client.connect(address)
                peer = struct.unpack('3i', client.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, 12))
                assert client.recv(128) == b'1120 process accepted'
            _, status = os.waitpid(child, 0)
            child = 0
            assert status == 0
            results.append({'mode':mode, 'peer_pid':peer[0], 'peer_uid':peer[1], 'peer_gid':peer[2]})
        finally:
            if child:
                os.kill(child, signal.SIGKILL)
                os.waitpid(child, 0)
            os.close(read_fd)
            listener.close()
            Path(address).unlink()
print(json.dumps({'python':sys.version.split()[0], 'machine':os.uname().machine, 'actual_kernel_results':results}), flush=True)
