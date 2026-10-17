# Throwaway refuter test for PC2-05. No network beyond 127.0.0.1.
# usage: sbweb_sim.py <rlimit_data_MiB> <proto 1.0|1.1> <stack_kib or 0> <n_idle_conns> [imports]
import os, sys, ssl, socket, time, subprocess, resource, json, threading

HERE = os.path.dirname(os.path.abspath(__file__))

SERVER = r'''
import os, sys, resource, ssl, threading, json, http.server, socketserver
lim = int(sys.argv[1]) * 1024 * 1024
resource.setrlimit(resource.RLIMIT_DATA, (lim, lim))
proto, stack_kib, extra = sys.argv[2], int(sys.argv[3]), sys.argv[4]
if extra == "heavy":
    import sqlite3, hashlib
    import cryptography.hazmat.primitives.asymmetric.ed25519 as ed
    buf = bytearray(8 * 1024 * 1024)  # one 8 MiB hashing chunk held
if stack_kib:
    threading.stack_size(stack_kib * 1024)
class H(http.server.BaseHTTPRequestHandler):
    protocol_version = "HTTP/" + proto
    def log_message(self, *a): pass
    def do_GET(self):
        b = b"ok"
        self.send_response(200); self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)
    do_POST = do_GET
ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER); ctx.load_cert_chain(sys.argv[5], sys.argv[6])
class S(http.server.ThreadingHTTPServer):
    def handle_error(self, request, addr):
        e = sys.exc_info()[1]
        print("SERVER_ERROR", type(e).__name__, e, flush=True)
srv = S(("127.0.0.1", 0), H)
srv.socket = ctx.wrap_socket(srv.socket, server_side=True)
def vm():
    return {l.split(':')[0]: l.split(':')[1].strip() for l in open('/proc/self/status') if l.startswith(('VmData','VmRSS'))}
print("PORT", srv.server_address[1], json.dumps(vm()), flush=True)
def rep():
    import time
    while True:
        time.sleep(1); print("VM", threading.active_count(), json.dumps(vm()), flush=True)
srv.serve_forever()
'''

def main():
    mib, proto, stack_kib, n_idle = sys.argv[1], sys.argv[2], sys.argv[3], int(sys.argv[4])
    extra = sys.argv[5] if len(sys.argv) > 5 else "light"
    p = subprocess.Popen([sys.executable, "-I", "-c", SERVER, mib, proto, stack_kib, extra,
                          os.path.join(HERE, "c.pem"), os.path.join(HERE, "k.pem")],
                         stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    line = p.stdout.readline().split()
    port = int(line[1]); print("server start", " ".join(line[2:]))
    cctx = ssl.create_default_context(cafile=os.path.join(HERE, "c.pem"))
    def req(s, method="GET", path="/"):
        s.sendall(f"{method} {path} HTTP/1.1\r\nHost: 127.0.0.1\r\nContent-Length: 0\r\n\r\n".encode())
        return s.recv(4096)
    socks, ok_idle, fail_idle = [], 0, 0
    for i in range(n_idle):
        try:
            s = cctx.wrap_socket(socket.create_connection(("127.0.0.1", port), timeout=3), server_hostname="127.0.0.1")
            r = req(s)
            if r.startswith(b"HTTP/1.") and b" 200 " in r: ok_idle += 1
            else: fail_idle += 1
            socks.append(s)  # keep open (keep-alive) without closing
        except Exception as e:
            fail_idle += 1
    time.sleep(0.3)
    # now a "STOP" press on a fresh connection
    try:
        s = cctx.wrap_socket(socket.create_connection(("127.0.0.1", port), timeout=3), server_hostname="127.0.0.1")
        r = req(s, "POST", "/stop"); stop = "OK" if b" 200 " in r else "FAIL " + repr(r[:40])
    except Exception as e:
        stop = "FAIL " + type(e).__name__ + " " + str(e)
    print(f"RLIMIT_DATA={mib}MiB proto={proto} stack_kib={stack_kib} extra={extra} idle_conns={n_idle}: idle ok={ok_idle} fail={fail_idle}; STOP {stop}")
    for s in socks:
        try: s.close()
        except Exception: pass
    time.sleep(0.2); p.terminate()
    out = p.stdout.read()
    errs = [l for l in out.splitlines() if l.startswith("SERVER_ERROR")]
    if errs: print("  server errors:", len(errs), errs[0])

main()
