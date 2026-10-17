# Throwaway: browser-style preconnected TLS sockets (handshake done, no request yet), HTTP/1.0 default handler.
import os, sys, ssl, socket, time, subprocess
HERE = os.path.dirname(os.path.abspath(__file__))
SERVER = r'''
import sys, resource, ssl, http.server
lim = int(sys.argv[1]) * 1024 * 1024
resource.setrlimit(resource.RLIMIT_DATA, (lim, lim))
class H(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def do_GET(self):
        self.send_response(200); self.send_header("Content-Length", "2"); self.end_headers(); self.wfile.write(b"ok")
    do_POST = do_GET
cls = http.server.ThreadingHTTPServer if sys.argv[2] == "threading" else http.server.HTTPServer
class S(cls):
    def handle_error(self, request, addr):
        print("SERVER_ERROR", sys.exc_info()[0].__name__, sys.exc_info()[1], flush=True)
ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER); ctx.load_cert_chain(sys.argv[3], sys.argv[4])
srv = S(("127.0.0.1", 0), H); srv.socket = ctx.wrap_socket(srv.socket, server_side=True)
print("PORT", srv.server_address[1], flush=True); srv.serve_forever()
'''
mib, kind, n = sys.argv[1], sys.argv[2], int(sys.argv[3])
p = subprocess.Popen([sys.executable, "-I", "-c", SERVER, mib, kind, os.path.join(HERE, "c.pem"), os.path.join(HERE, "k.pem")], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
port = int(p.stdout.readline().split()[1])
cctx = ssl.create_default_context(cafile=os.path.join(HERE, "c.pem"))
socks = []
for i in range(n):
    try:
        socks.append(cctx.wrap_socket(socket.create_connection(("127.0.0.1", port), timeout=3), server_hostname="127.0.0.1"))
    except Exception as e:
        print(" preconnect", i, "failed", type(e).__name__)
time.sleep(0.3)
try:
    s = cctx.wrap_socket(socket.create_connection(("127.0.0.1", port), timeout=3), server_hostname="127.0.0.1")
    s.sendall(b"POST /stop HTTP/1.1\r\nHost: x\r\nContent-Length: 0\r\n\r\n"); r = s.recv(100)
    res = "OK" if b" 200 " in r else "FAIL " + repr(r)
except Exception as e:
    res = "FAIL " + type(e).__name__ + " " + str(e)
print(f"{kind} RLIMIT_DATA={mib}MiB HTTP/1.0 handler, {n} preconnected idle sockets: STOP {res}")
p.terminate(); out = p.stdout.read(); errs = [l for l in out.splitlines() if "RuntimeError" in l]
if errs: print("  ", len(errs), errs[0])
