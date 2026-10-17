# Throwaway: one TCP connect with no ClientHello against ThreadingHTTPServer with a wrapped listening socket.
import os, sys, ssl, socket, time, subprocess
HERE = os.path.dirname(os.path.abspath(__file__))
SERVER = r'''
import sys, ssl, http.server
class H(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def do_POST(self):
        self.send_response(200); self.send_header("Content-Length", "2"); self.end_headers(); self.wfile.write(b"ok")
ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER); ctx.load_cert_chain(sys.argv[1], sys.argv[2])
srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H); srv.socket = ctx.wrap_socket(srv.socket, server_side=True)
print("PORT", srv.server_address[1], flush=True); srv.serve_forever()
'''
p = subprocess.Popen([sys.executable, "-I", "-c", SERVER, os.path.join(HERE, "c.pem"), os.path.join(HERE, "k.pem")], stdout=subprocess.PIPE, text=True)
port = int(p.stdout.readline().split()[1])
raw = socket.create_connection(("127.0.0.1", port))  # TCP only, never sends a ClientHello
time.sleep(0.2)
cctx = ssl.create_default_context(cafile=os.path.join(HERE, "c.pem"))
t0 = time.time()
try:
    s = cctx.wrap_socket(socket.create_connection(("127.0.0.1", port), timeout=5), server_hostname="127.0.0.1")
    s.sendall(b"POST /stop HTTP/1.1\r\nHost: x\r\nContent-Length: 0\r\n\r\n"); r = s.recv(100)
    print("STOP", "OK" if b" 200 " in r else r, round(time.time() - t0, 2), "s")
except Exception as e:
    print("ThreadingHTTPServer, one stalled TCP connect: STOP FAIL", type(e).__name__, e, "after", round(time.time() - t0, 2), "s")
p.terminate()
