import http.client, traceback
from tests.contract.transport.fake_server import LoopbackServer, respond
srv = LoopbackServer(respond()).start()
c = http.client.HTTPConnection("127.0.0.1", srv.port, timeout=3)
c.connect()
sock = c.sock
c.putrequest("GET", "/x", skip_accept_encoding=True)
c.putheader("Connection", "close")
c.endheaders()
sock.settimeout(1.0)
r = c.getresponse()
print(r.status, c.sock, sock)
try:
    sock.settimeout(1.0)
    print("settimeout ok")
except Exception:
    traceback.print_exc()
try:
    print(r.read1(100))
except Exception:
    traceback.print_exc()
srv.stop()
