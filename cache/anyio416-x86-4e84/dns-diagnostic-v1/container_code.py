
import json, platform, socket, ssl, threading, time
from pathlib import Path
started = time.monotonic()
def emit(kind, **values):
    print(json.dumps({'kind':kind,'elapsed_seconds':round(time.monotonic()-started,3),**values},sort_keys=True),flush=True)
def resolve(host):
    box = {}
    def worker():
        try:
            box['addresses'] = sorted({item[4][0] for item in socket.getaddrinfo(host,443,type=socket.SOCK_STREAM)})
        except BaseException as e:
            box['error_type'] = type(e).__name__
            box['errno'] = getattr(e,'errno',None)
    thread = threading.Thread(target=worker,daemon=True)
    thread.start(); thread.join(8)
    emit('getaddrinfo',host=host,timed_out=thread.is_alive(),**box)
    return box.get('addresses',[]) if not thread.is_alive() else []
emit('platform',system=platform.system(),machine=platform.machine(),python=platform.python_version())
emit('resolver',lines=[line for line in Path('/etc/resolv.conf').read_text().splitlines() if line.startswith(('nameserver ','options '))])
for host in ('pypi.org','files.pythonhosted.org'):
    addresses = resolve(host)
    ipv4 = next((address for address in addresses if ':' not in address),None)
    if ipv4 is None:
        emit('https_head',host=host,status='NOT_ATTEMPTED_NO_IPV4'); continue
    try:
        with socket.create_connection((ipv4,443),timeout=5) as raw:
            with ssl.create_default_context().wrap_socket(raw,server_hostname=host) as tls:
                tls.settimeout(5)
                tls.sendall(('HEAD / HTTP/1.1\r\nHost: '+host+'\r\nConnection: close\r\n\r\n').encode('ascii'))
                data=tls.recv(4096)
                line=data.split(b'\r\n',1)[0].decode('ascii','replace')
                emit('https_head',host=host,ip=ipv4,status_line=line,tls_version=tls.version(),certificate_verified=True)
    except BaseException as e:
        emit('https_head',host=host,ip=ipv4,error_type=type(e).__name__,errno=getattr(e,'errno',None),verify_code=getattr(e,'verify_code',None))
emit('finished',scope='DNS_AND_TLS_HEAD_ONLY_NO_PACKAGE_RESOLUTION')
