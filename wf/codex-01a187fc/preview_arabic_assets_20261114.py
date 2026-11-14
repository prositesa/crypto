"""Development-only fixed public assets; no product imports, API or live data."""
from pathlib import Path
from http.server import HTTPServer,BaseHTTPRequestHandler
from datetime import UTC,datetime
import hashlib,json,os,subprocess,time
R=Path('C:/Users/NSDAA/CRYPTO');W=R/'.claude/worktrees/p6-portal-arabic-assets';E=R/'.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1/portal-http-runtime-next-v1/early-arabic-assets-visual-qa-v1';E.mkdir(parents=True,exist_ok=True)
head=subprocess.run(['git','rev-parse','HEAD'],cwd=W,capture_output=True,encoding='utf-8',check=True).stdout.strip();assert head=='ed40b355f68e6dbd86b16f9f6e8aed76d2ab042b'
names={'/':('index.html','text/html; charset=utf-8'),'/static/index.html':('index.html','text/html; charset=utf-8'),'/static/app.css':('app.css','text/css; charset=utf-8'),'/static/app.js':('app.js','text/javascript; charset=utf-8'),'/static/fonts/ArabicSans.woff2':('fonts/ArabicSans.woff2','font/woff2')}
assets={};pins={}
for route,(name,mime) in names.items():
 path=W/'src/trader_dash/static'/name;assert path.resolve().is_relative_to(W.resolve()) and not path.is_symlink();raw=path.read_bytes();expected=subprocess.run(['git','show',head+':src/trader_dash/static/'+name],cwd=W,capture_output=True,check=True).stdout;assert raw==expected;assets[route]=(raw,mime);pins[name]=hashlib.sha256(raw).hexdigest()
stop=E/'STOP';assert not stop.exists()
class Handler(BaseHTTPRequestHandler):
 def log_message(self,*args):pass
 def do_GET(self):self.serve(False)
 def do_HEAD(self):self.serve(True)
 def do_POST(self):self.send_error(405)
 def serve(self,head_only):
  value=assets.get(self.path);status=200 if value else 503 if self.path.startswith('/api/') or self.path=='/healthz' else 404
  raw,mime=value if value else (b'', 'text/plain; charset=utf-8')
  self.send_response(status);self.send_header('Content-Type',mime);self.send_header('Content-Length',str(len(raw)));self.send_header('Cache-Control','no-store');self.send_header('X-Content-Type-Options','nosniff');self.send_header('Referrer-Policy','no-referrer');self.send_header('Content-Security-Policy',"default-src 'none'; script-src 'self'; style-src 'self'; font-src 'self'; img-src 'self'; connect-src 'self'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'");self.end_headers()
  if not head_only:self.wfile.write(raw)
server=HTTPServer(('127.0.0.1',0),Handler);server.timeout=1;url=f'http://127.0.0.1:{server.server_port}/';session={'at':datetime.now(UTC).isoformat(),'pid':os.getpid(),'url':url,'source_head':head,'source_sha256':pins,'scope':'STATIC_FIRST_PARTY_BROWSER_PREVIEW_ONLY_NO_PRODUCT_PYTHON_IMPORTS_NO_BACKEND_OR_LIVE_DATA','all_api_requests':'503_EMPTY_NO_CREDENTIAL_OR_ACCOUNT_WORK','not_acceptance':'No original HTTP/staticloader/auth/TLS/Core/native/default/phase acceptance; fake API success is never returned'};(E/'SESSION.json').write_text(json.dumps(session,indent=2)+'\n',encoding='utf-8',newline='\n');print(json.dumps(session),flush=True)
deadline=time.monotonic()+900
try:
 while not stop.exists() and time.monotonic()<deadline:server.handle_request()
finally:
 server.server_close();(E/'CLOSED.json').write_text(json.dumps({'at':datetime.now(UTC).isoformat(),'pid':os.getpid(),'closed':True},indent=2)+'\n',encoding='utf-8',newline='\n');print('STATIC_PREVIEW_CLOSED',flush=True)
