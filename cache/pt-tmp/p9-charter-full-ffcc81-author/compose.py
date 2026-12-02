
import ast, difflib, functools, hashlib, json, pathlib, re, subprocess, tomllib

DONOR='42b48d359f6abe1a56161b8df9216d15efd1e907'
RECEIVER='ffcc81aa86440a8751a5852fe5de5e4670a42e75'
EARLIER='ecefe7c1acf95ac72872a85d6189a29c00a6ed34'
P8_CLAIM='c5577b6889731afca666e54388e8196eec78c44c'
SAFE='src/trader_safebox/'
IMAGE='deploy/router/supervisor_image.py'
PACKAGE='pyproject.toml'
ASSET=SAFE+'data/BRAIN_CHARTER_V1.txt'
MF=SAFE+'data/MANIFEST.toml'
CACHE=pathlib.Path('C:/Users/NSDAA/CRYPTO/.cache/integration/p7-components-20261201/charter-product-integration-ecefe7-proposal')
REVIEW=CACHE/'full-source-candidate-reviewed-final'/'integrated-independent-review.json'
P7MAN=CACHE/'full-source-candidate-reviewed-final'/'manifest.json'
def run(args,**kw):
 return subprocess.run(args,capture_output=True,check=True,**kw)
@functools.cache
def git(*args):
 return run(('git','--no-optional-locks',*args)).stdout
def pin(raw):
 if isinstance(raw,str):raw=raw.encode()
 return {'bytes':len(raw),'sha256':hashlib.sha256(raw).hexdigest()}

objects=subprocess.Popen(('git','--no-optional-locks','cat-file','--batch'),stdin=subprocess.PIPE,stdout=subprocess.PIPE)
@functools.cache
def get_object(ref,path):
 request=f'{ref}:{path}'.encode()
 objects.stdin.write(request+b'\n')
 objects.stdin.flush()
 header=objects.stdout.readline().rstrip()
 if header.endswith(b' missing'):
  return None
 sha,typ,length=header.split()
 assert typ==b'blob'
 raw=objects.stdout.read(int(length))
 assert objects.stdout.read(1)==b'\n'
 return sha.decode(),raw
def source(ref,path):
 return get_object(ref,path)[1].decode()
def exists(ref,path):
 return get_object(ref,path) is not None
def file_pin(ref,path):
 obj=get_object(ref,path)
 return pin(obj[1])|{'git_blob':obj[0]} if obj else 'ABSENT'
def edit(source,old,new):
 assert source.count(old)==1,old[:250]
 return source.replace(old,new,1)
def top(data,name):
 return next(n for n in ast.parse(data).body if getattr(n,'name',None)==name or (
    isinstance(n,ast.AnnAssign) and isinstance(n.target,ast.Name) and n.target.id==name))
def content(data,node):
 start=min(node.lineno,*([d.lineno for d in getattr(node,'decorator_list',())] or [node.lineno]))
 return ''.join(data.splitlines(keepends=True)[start-1:node.end_lineno])
def method(data,typ,name):
 return content(data,next(n for n in top(data,typ).body if getattr(n,'name',None)==name))
actual_head=git('rev-parse','HEAD').decode().strip()
assert pin(REVIEW.read_bytes())['sha256']=='8ac7eb7599035577654f49bc38091c29e2c5ef445cbd7ffb0cbf5da8be3cabaa'
assert pin(P7MAN.read_bytes())['sha256']=='77c199a2a32a77928d48c665b9d4ec79beada8f81bbcbd60d9586bfe9e1c708f'
changes={}
scopes={}
def add(path,after,role):
 before=source(RECEIVER,path) if exists(RECEIVER,path) else ''
 assert before!=after
 assertion_path=pathlib.Path(path)

 changes[path]=(before,after)
 scopes[path]=role

# Exact current publisher: preserve all callers, writer/withdraw/cap/owners and
# use the same serialization accepted by the receiver's existing Core port.
p9_image=source(RECEIVER,IMAGE)
p7_image=source(DONOR,IMAGE)
before_constants=content(p9_image,top(p9_image,'_CHANNEL_BYTES'))
producer=content(p7_image,top(p7_image,'_channel_bytes'))
constant_names=('_EXTENDED_CHANNEL_BYTES','_STATUS_CHANNEL_BYTES','_CHANNEL_BYTES','_LEGACY_CHANNEL_BYTES')
after_constants=''.join(content(p7_image,top(p7_image,n)) for n in constant_names)
image=edit(p9_image,before_constants,producer+'\n\n'+after_constants)
before_read=method(p9_image,'_ImageChannelPolicy','_read')
published_bytes='''                or raw
                not in (
                    _CHANNEL_BYTES,
                    _EXTENDED_CHANNEL_BYTES,
                    _STATUS_CHANNEL_BYTES,
                    _LEGACY_CHANNEL_BYTES,
                )
'''
after_read=edit(before_read,'                or raw != _CHANNEL_BYTES\n',published_bytes)
assert after_read==method(p7_image,'_ImageChannelPolicy','_read')
image=edit(image,before_read,after_read)
normalized=edit(image,producer+'\n\n'+after_constants,before_constants)
assert edit(normalized,after_read,before_read)==p9_image
add(IMAGE,image,'Exact held Root channel serializer and v1/v2/v3/v4 read evidence, preserving all original receiver publisher/withdraw/lifetime/install/privileged/model code.')

# Only existing verified store/data package changes whose dependencies already exist.
existing={
 SAFE+'consent/charter.py':'Original transactional seed, verified store history and closed read DTO handler. Callable binding intentionally absent until the actual confirmed-slot owner is composed.',
 SAFE+'consent/ceilings.py':'Original proper HUMAN charter limit and same-ledger existing CeilingsStore dependency.',
 SAFE+'consent/acts.py':'Original effective charter limit surfaced through existing consent facts.',
 SAFE+'approve/web.py':'Original numbers renderer uses actual effective ceiling and same existing approval route.',
 SAFE+'data/numbers.default.json':'Original tracked default sizing DATA parsed and owned by the existing closed ceiling shape.',
}
for name,role in existing.items():
 assert source(RECEIVER,name)==source(EARLIER,name),name
 add(name,source(DONOR,name),role)
assert not exists(RECEIVER,ASSET)
add(ASSET,source(DONOR,ASSET),'Original tracked public build asset, no deployed bootstrap or supplied Charter bytes.')
asset_pin=pin(changes[ASSET][1])
assert asset_pin['sha256']=='c4e1528cdb376dbd4e7a38babfde900193109b7e6a22e1bf2d6ed34b8bf01fd8'
p9_package=source(RECEIVER,PACKAGE)
package=edit(p9_package,'  "data/MANIFEST.toml",\n','  "data/BRAIN_CHARTER_V1.txt",\n  "data/MANIFEST.toml",\n')
assert edit(package,'  "data/BRAIN_CHARTER_V1.txt",\n','')==p9_package
add(PACKAGE,package,'Single package-data row for the original asset; no new dependency/version/source override.')


import builtins
import symtable
import sys
from concurrent.futures import ThreadPoolExecutor

def func(data,*names):
 node=index(data).get(names[0])
 if node is None:raise StopIteration(names[0])
 for name in names[1:]:
  node=next(n for n in node.body if getattr(n,'name',None)==name or (
      isinstance(n,(ast.Assign,ast.AnnAssign)) and any(getattr(t,'id',None)==name
      for t in (n.targets if isinstance(n,ast.Assign) else [n.target]))))
 return content(data,node)
def asdonor(path,*symbols):
 d=source(DONOR,path).splitlines(keepends=True)
 return '\n\n'.join(func(''.join(d),*name.split('.')).rstrip() for name in symbols)+'\n'
def graft(data,donor,*symbols,before_symbol=None):
 for sym in symbols:
  old=None
  try: old=func(data,*sym.split('.'))
  except StopIteration: pass
  new=func(donor,*sym.split('.'))
  if old is not None:
   data=edit(data,old,new)
  elif '.' in sym:
   parent,member=sym.split('.',1)
   pos=func(data,parent)
   data=edit(data,pos,pos.rstrip()+'\n\n'+new)
  elif before_symbol:
   old=func(data,before_symbol)
   data=edit(data,old,new+'\n\n'+old)
  else:
   assert not re.search(r'(?m)^if __name__',data),sym
   data=data.rstrip()+'\n\n\n'+new
 return data
def after_imports(target,text):
 top_level=ast.parse(target).body
 imports=[n for n in top_level if isinstance(n,(ast.Import,ast.ImportFrom))]
 assert imports
 current=content(target,imports[-1])
 return edit(target,current,current+text)
def add_binding(target,expression):
 line=expression.rstrip()+'\n'
 return target if line in target else after_imports(target,line)
def module(source_path):
 return source(RECEIVER,source_path),source(DONOR,source_path)
def index(data):
 ret={}
 for n in ast.parse(data).body:
  if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef)): ret[n.name]=n
  elif isinstance(n,ast.Assign):ret.update({t.id:n for t in n.targets if isinstance(t,ast.Name)})
  elif isinstance(n,ast.AnnAssign) and isinstance(n.target,ast.Name):ret[n.target.id]=n
  elif isinstance(n,ast.TypeAlias):ret[n.name.id]=n
 return ret
def uses(node):
 return {n.id for n in ast.walk(node) if isinstance(n,ast.Name) and isinstance(n.ctx,ast.Load)}
def include_direct_missing(p9,p7,seeds):
 # Only top-level definitions physically absent in ffcc and demanded by a named
 # original owner. Recursively resolve actual references; never replace another owner.
 before=index(p9); donor=index(p7); required=set(seeds)
 while True:
  out=required|{v for name in required for v in uses(donor[name]) if v in donor and v not in before}
  if out==required:break
  required=out
 return [key for key in donor if key in required]
def fill_imports(target,donor,file):
 # Add only unresolved global names from true donor import declarations, never
 # attach a different module/authority to a name. For type contexts keep import mode.
 compiled=symtable.symtable(target,file,'exec')
 declared={s.get_name() for s in compiled.get_symbols() if s.is_imported() or s.is_assigned() or s.is_namespace()}
 def needed(scope):
  return ({s.get_name() for s in scope.get_symbols() if s.is_global() and s.is_referenced()}
          | set().union(*(needed(c) for c in scope.get_children())))
 names=needed(compiled)-declared-set(dir(builtins))-{'__name__','__file__','__package__','__spec__','__doc__','__builtins__'}
 imports=ast.parse(donor).body
 additions=[]
 for n in imports:
  if not isinstance(n,(ast.Import,ast.ImportFrom)): continue
  selected=[i for i in n.names if (i.asname or i.name.split('.')[0]) in names]
  if not selected: continue
  if isinstance(n,ast.Import): expr=ast.unparse(ast.Import(names=selected))
  else: expr=ast.unparse(ast.ImportFrom(module=n.module,level=n.level,names=selected))
  additions.append(expr)
 if additions:
  target=after_imports(target,''.join(f'{expr}\n' for expr in additions))
 return target,additions
def preserve(data,before,names):
 for name in names:
  assert func(data,*name.split('.'))==func(before,*name.split('.')),name
def write_named(path,body,role,donor=None):
 if donor is not None:
  body,added=fill_imports(body,donor,path)
  original_imports[path]=added
 add(path,body,role)
original_imports={}
I='deploy/router/'
B='scripts/deploy/'
frozen_foundations=[
 I+'sbox_release.py',SAFE+'vault/init_owner.py',SAFE+'vault/state_binding.py',
 SAFE+'attestd/confirmed_slot.py',SAFE+'consent/confirmed_charter.py',SAFE+'attestd/start_health.py',
 SAFE+'attestd/export_owner.py',SAFE+'attestd/root_publish.py',
 SAFE+'vault/tls_ca.py',SAFE+'vault/tls_owner.py',
 I+'safebox_web.py',I+'safebox_tls.py',I+'sbox_tls_control.py',I+'sbox_health.py',
]
for path in frozen_foundations:
 assert not exists(RECEIVER,path),path
 add(path,source(DONOR,path),'New original source module; receiver path absent. Exact donor bytes.')
for path,why in [
 (SAFE+'gate/admission.py','Actual owner frame/cancel and peer lifetime additions.'),
 (SAFE+'gate/attest.py','Actual bound same-ledger attestation store/Receiver and retirement.'),
 (SAFE+'gate/verbs.py','Original dynamic normal Charter/store status only.'),
]:
 p9,p7=module(path)
 assert p9==source(EARLIER,path)
 add(path,p7,why)

path=SAFE+'gate/rootsock.py'
p9,p7=module(path)
p=edit(p9,func(p9,'serve_root_import'),asdonor(path,'RootDescriptorOwner','serve_root_owned','serve_root_init')+'\n\n'+func(p9,'serve_root_import'))
preserve(p,p9,('serve_root','serve_table','serve_root_import'))
write_named(path,p,'Exact closed Root owner extensions sharing existing descriptor transport. Legacy V4 import route kept byte-for-byte.',p7)
path=SAFE+'gate/conn.py'
p9,p7=module(path)
extra=''.join(func(p7,n) for n in ('_ROOT_IMPORT_VERB','_ROOT_INIT_VERB','_ROOT_DESCRIPTOR_VERBS','_ROOT_DESCRIPTOR_OPERATIONS'))
p=edit(p9,func(p9,'_ROOT_IMPORT_DESCRIPTORS'),func(p9,'_ROOT_IMPORT_DESCRIPTORS')+extra)
p=graft(p,p7,'_read_body','_ImportFrameReader','read_import_request')
write_named(path,p,'Closed held native descriptor family; original import descriptor default and framing remain.',p7)
path=SAFE+'data/peers.toml'
p9,p7=module(path)
p=edit(p9,'  "init", "restore", "vault", "vault.import_legacy",\n',
    '  "init", "restore", "vault", "vault.import_legacy",\n  "release.health", "release.export", "approval.initialize", "charter.confirm",\n')
assert p==p7
add(path,p,'Only original finite Root admitted verb rows; exact existing UID/caps retained.')
peer_sha=pin(p)['sha256']
path=SAFE+'gate/peers.py'
p9,p7=module(path)
add(path,edit(p9,func(p9,'_MATRIX_SHA256'),f'_MATRIX_SHA256 = "{peer_sha}"\n'),'Raw current actual peer matrix digest; no donor stale hash.')
path=SAFE+'gate/peerauth.py'
p9,p7=module(path)
p=graft(p9,p7,'_parse_pins','parse_held_pins',before_symbol='load_pins')
write_named(path,p,'Original bounded held pins parser and its exact existing parser extension, current peer auth callers preserved.',p7)
path=SAFE+'ledger.py'
p9,p7=module(path)
p=graft(p9,p7,'_COLUMNS',before_symbol='LedgerRow' if 'class LedgerRow' in p9 else 'Ledger')
p=graft(p,p7,'LedgerRow','_connect_existing',before_symbol='Ledger')
p=graft(p,p7,'_verify_connection','Ledger.__init__','Ledger._append','Ledger.verify','Ledger.first_row')
cls9,cls_new=func(p9,'LedgerKind'),func(p7,'LedgerKind')
for key in ('SBOX_INIT','SBOX_EXPORT_RESERVED'):
 line=func(p7,'LedgerKind',key)
 cls9=cls9.rstrip()+'\n'+line
p=edit(p,func(p,'LedgerKind'),cls9)
write_named(path,p,'Exact scoped existing-only/open verified first row/SBOX_INIT and export reservation preservation, without unrelated ledger facts.',p7)
path=SAFE+'gate/portal.py'
p9,p7=module(path)
targets=include_direct_missing(p9,p7,('_csr_key','build_leaf','PortalLeaf'))
p=graft(p9,p7,*targets,before_symbol='PortalLeaf')
portal_types="""if TYPE_CHECKING:
    from cryptography.x509 import ExtensionType

    from trader_safebox.mail.queue import Outbox
"""
p=add_binding(p,'from typing import TYPE_CHECKING')
p=after_imports(p,'\n'+portal_types)
write_named(path,p,'Actual bound native TLS issuer/outbox/public CA and shared current portal handler compatibility.',p7)

# Entry point intentionally changes only the separately named original normal
# SafeBox bootstrap functions and metadata range. Preserve module's main guard.
path=SAFE+'bootstrap.py'
p9,p7=module(path)
p=graft(p9,p7,'_metadata_slots','_bound','_start','_close_owners',before_symbol='main')
p=graft(p,p7,'_native_process','main')
for k in ('_METADATA_FDS','_METADATA_MODE','_METADATA_OWNER','_FDS'):
 if k in index(p7) and k not in index(p):p=graft(p,p7,k,before_symbol='_native_process')
for line in (
 'from trader_safebox.vault.init_owner import BoundState',
 'from trader_safebox.vault.filekeys import FileKeys',
 'from trader_safebox.vault.vaultkey import KeyIntake',
): p=add_binding(p,line)
write_named(path,p,'Real owned metadata FD4/5/6 verification and bound-versus-maintenance entry using original exact legacy key source.',p7)


path=SAFE+'sbx.py'
p9,p7=module(path)
p=p9
cls=func(p,'Seams')
# Add fields to the existing receiver declaration; do not replace the class.
new_fields=''.join(func(p7,'Seams',field) for field in ('portal_issuer','portal_public_ca','bound_state','tls_owner'))
p=edit(p,cls,cls.rstrip()+'\n\n'+new_fields)
p=graft(p,p7,'_RunRetention',before_symbol='serve')
p=graft(p,p7,'serve','_verbs','_side_listeners','_run')
for name in ('_WebStores','_web_stores','_unique','_refused_args','_root_table','_web_handler'):
 p=graft(p,p7,name,before_symbol='_side_listeners')
for name in ('_served_web_stores','_stop_run','_listeners'):
 p=graft(p,p7,name,before_symbol='_run')
# Optional native explicit Root init/TLS is added without dropping the existing
# separately admitted P9 import-only lineage/entry point.
p=graft(p,p7,'serve_unrestored','_unrestored_main','bootstrap_maintenance')
m=func(p,'serve_unrestored')
m=edit(m,'    if import_owner is not None and (type(import_owner) is not ImportOwner or init_owner is None):\n',
    '    if import_owner is not None and type(import_owner) is not ImportOwner:\n')
m=edit(m,'        if init_owner is not None:\n            listener.start_root_maintenance(',
    '        if init_owner is not None or import_owner is not None:\n            listener.start_root_maintenance(')
p=edit(p,func(p,'serve_unrestored'),m)
p=graft(p,p7,'_serve_main','bootstrap_bound',before_symbol='main')
preserve(p,p9,('_guard_shell','bind_guard','compose_consent','_consent_tick','default_seams','main'))
write_named(path,p,'One actual bound SafeBox run and same-ledger confirmed-charter owner. Keep existing financial/Guard/maintenance CLI/probe path.',p7)

path=I+'safebox_state.py'
p9,p7=module(path)
seeds=('run_init','open_init_metadata','publish_init_pins')
needed=include_direct_missing(p9,p7,seeds)
# Only held init metadata helpers inside existing owner, no unrelated P9
# public pair/deploy/service paths. Share existing V4 helper signatures unless
# an actual imported call uses the original explicit new keyword.
anchor='main' if 'main' in index(p9) else next(k for k,v in reversed(list(index(p9).items())) if isinstance(v,ast.FunctionDef))
p=graft(p9,p7,*needed,before_symbol=anchor)
p=graft(p,p7,'_exchange')
write_named(path,p,'Original closed explicit native init and finalized held metadata owner; current unrelated V4 code remains.',p7)

path=B+'build_sbox_bootstrap.py'
p9,p7=module(path)
p=graft(p9,p7,*include_direct_missing(p9,p7,('release_distribution',)),before_symbol='distribution')
preserve(p,p9,('distribution',))
write_named(path,p,'Add exact deterministic original public signed-input SafeBox source archive builder, preserve bootstrap wheel.',p7)
path=B+'build_image_context.py'
p9,p7=module(path)
p=func(p9,'context_files')
p=edit(p,'    bootstrap, census = distribution(held_source)\n',
    '    bootstrap, census = distribution(held_source)\n    archive, manifest, identity = release_distribution(held_source, source_head)\n')
old='    output["sbox-bootstrap/source.json"] = census\n'
p=edit(p,old,old+'''    output["sbox-bootstrap/release.tar"] = archive
    output["sbox-bootstrap/MANIFEST.toml"] = manifest
    output["sbox-bootstrap/release.json"] = identity
''')
p=edit(p9,func(p9,'context_files'),p)
new_router=['safebox_web.py','safebox_tls.py','sbox_release.py','sbox_tls_control.py','sbox_health.py']
before_node=next(n for n in ast.parse(p9).body if isinstance(n,ast.AnnAssign) and getattr(n.target,'id',None)=='ROUTER_FILES')
before_literal=ast.literal_eval(before_node.value)
for n in new_router: assert n not in before_literal
anchor=func(p,'ROUTER_FILES')
rep=anchor[:anchor.rindex(')')]+''.join(f'    "{n}",\n' for n in new_router)+anchor[anchor.rindex(')'):]
p=edit(p,anchor,rep)
write_named(path,p,'Add original public exact SafeBox image distribution and helper names to existing locked builder. No default image/version/registry/lock change.',p7)
path=I+'Dockerfile'
p9,p7=module(path)
p=edit(p9,'COPY --chmod=0644 safebox_state.py /usr/local/lib/trader-vps/\n',
 '''COPY --chmod=0644 safebox_state.py safebox_tls.py safebox_web.py sbox_release.py sbox_tls_control.py /usr/local/lib/trader-vps/
''')
for before,added in [
 ('COPY --chmod=0444 sbox-bootstrap/source.json /opt/sbox-bootstrap/source.json\n',
  'COPY --chown=0:0 --chmod=0444 sbox-bootstrap/release.tar sbox-bootstrap/MANIFEST.toml sbox-bootstrap/release.json /opt/sbox-bootstrap/\n'),
 ('COPY --chmod=0700 wrappers.sh /usr/local/sbin/trader-vault\n',
  'COPY --chmod=0700 wrappers.sh /usr/local/sbin/trader-safebox\nCOPY --chmod=0755 sbox_health.py /usr/local/bin/trader-sbox-health\n')
]:
 assert all(line in p7 for line in added.splitlines())
 p=edit(p,before,before+added)
add(path,p,'Install exact original SafeBox owner/helper and packaged public proof assets into existing IMAGE build. Preserve UID/base/ARM/locks.')
path=I+'.dockerignore'
p9,p7=module(path)
additions=['safebox_web.py','safebox_tls.py','sbox_release.py','sbox_tls_control.py','sbox_health.py','sbox-bootstrap/release.tar','sbox-bootstrap/MANIFEST.toml','sbox-bootstrap/release.json']
assert all('!'+x in p7 and '!'+x not in p9 for x in additions)
add(path,p9.rstrip()+'\n'+''.join('!'+x+'\n' for x in additions),'Only explicit trusted SafeBox filenames and generated public assets.')
path=I+'wrappers.sh'
p9,p7=module(path)
line=next(l for l in p7.splitlines(keepends=True) if 'trader-safebox)' in l)
prior=next(l for l in p9.splitlines(keepends=True) if 'trader-vault)' in l)
add(path,edit(p9,prior,prior+line),'Add original explicit user-owned trader-safebox setup dispatch. Existing V4 wrapper preserved.')
path=I+'health.sh'
p9,p7=module(path)
start=p7.index('# ROLE=sbox:')
end=p7.index('\nfi',start)+3
insert=p7[start:end]+'\n'
ctx='\n'.join(p9.splitlines()[-2:])+'\n'
add(path,edit(p9,ctx,insert+ctx),'Actual original role guarded SafeBox health dispatch, leave existing branches.')


path=I+'supervisor.py'
p9,p7=module(path)
p=p9
# Keep current process and provider ownership. Add metadata as an optional
# fork lane alongside the original key/readiness pipes, in the same owner.
m=func(p9,'_child_exec')
m=edit(m,'    argv: tuple[str, ...], cwd: Path, env: Mapping[str, str], fds: tuple[int, ...]\n',
 '''    argv: tuple[str, ...],
    cwd: Path,
    env: Mapping[str, str],
    fds: tuple[int, ...],
    metadata: tuple[int, ...] = (),
''')
m=edit(m,'        else:\n            with suppress(OSError):\n                os.close(HELPER_READY_FD)\n',
 '''        elif metadata:
            for held, slot in zip(metadata, SBOX_METADATA_FDS, strict=True):
                os.dup2(held, slot, inheritable=True)
        else:
            with suppress(OSError):
                os.close(HELPER_READY_FD)
''')
m=edit(m,'            if descriptor > KEY_FD and not (readiness >= 0 and descriptor == HELPER_READY_FD):\n',
 '''            if descriptor <= KEY_FD:
                continue
            if readiness >= 0 and descriptor == HELPER_READY_FD:
                continue
            if metadata and descriptor in SBOX_METADATA_FDS:
                continue
'''.rstrip()+'\n')
m=edit(m,'                continue\n                with suppress(OSError):\n                    os.close(descriptor)\n',
 '''                continue
            with suppress(OSError):
                os.close(descriptor)
''')
p=edit(p,func(p9,'_child_exec'),m)
m=func(p9,'_fork_exec')
m=edit(m,'    helper_group: _HelperGroup | None = None,\n','    helper_group: _HelperGroup | None = None,\n    metadata: tuple[int, ...] = (),\n')
m=edit(m,'    reader, writer = os.pipe2(os.O_CLOEXEC)\n',
 '''    if type(metadata) is not tuple or (
        metadata and (ready_fd is not None or len(metadata) != len(SBOX_METADATA_FDS))
    ):
        raise SupervisorError("sbox metadata descriptors refused")
    reader, writer = os.pipe2(os.O_CLOEXEC)
''')
m=edit(m,'        _require_helper_waiter(helper_group)\n',
 '''        held: list[int] = []
        for descriptor in metadata:
            duplicate = fcntl.fcntl(descriptor, fcntl.F_DUPFD_CLOEXEC, _SAFE_FD)
            opened.append(duplicate)
            held.append(duplicate)
        _require_helper_waiter(helper_group)
''')
m=edit(m,'            _child_exec(argv, cwd, env, tuple(safe))\n','            _child_exec(argv, cwd, env, tuple(safe), tuple(held))\n')
# Retire every duplicated metadata FD before giving Child custody to Caller.
m=edit(m,'        opened.remove(reader)\n',
 '''        for descriptor in held:
            opened.remove(descriptor)
            os.close(descriptor)
        opened.remove(reader)
''')
m=edit(m,'def _fork_exec(', 'def _fork_exec(  # noqa: C901, PLR0912, PLR0913 -- Original single fork/FD owner plus one closed SafeBox metadata lane.')
p=edit(p,func(p9,'_fork_exec'),m)
p=graft(p,p7,'SBOX_METADATA_FDS',before_symbol='_child_exec')
p=graft(p,p7,*include_direct_missing(p,p7,('run_sbox_bootstrap',)),before_symbol='run_sbox_bootstrap')
assert func(p,'ServiceSpec')==func(p9,'ServiceSpec')
write_named(path,p,'Add only actual SafeBox selected-slot activation and metadata descriptors on existing Root child and PID/FD ownership. Keep ServiceSpec/provider/default path.',p7)

p9,p7=module(IMAGE)
base_img=changes[IMAGE][1]
p=graft(base_img,p7,'_serve_sbox')
for name in ('SboxInitModule','_sbox_live_role','_sbox_init_pins','_sbox_init','SBOX_HEALTH','_sbox_health','_health'):
 p=graft(p,p7,name,before_symbol='_serve_sbox')
k=func(p,'Kernel')
field=func(p7,'Kernel','run_sbox_bootstrap')
p=edit(p,k,edit(k,func(p,'Kernel','run_sbox_bootstrap'),field))
# Only native setup/init/TLS/approval authority of same calibrated owner.
# P9 existing generic wrapper is intentionally retained exactly after new branch.
m=func(p,'_wrapper')
m=edit(m,'Literal["vault", "ctl"]','Literal["vault", "ctl", "safebox"]')
donor_wrap=func(p7,'_wrapper')
a=donor_wrap.index('    if kind == "safebox":')
b=donor_wrap.index('    if kind == "vault"',a)
new_branch=donor_wrap[a:b]
pair='''        if arguments and arguments[0] == "pair":
            return _sbox_pair(arguments)
'''
assert pair in new_branch
new_branch=edit(new_branch,pair,'')
old_wrap=func(p,'_wrapper')
lineidx=m.index('\n')+1
if m[:lineidx].rstrip().endswith('-> int:'):
 m=m[:lineidx]+new_branch+m[lineidx:]
else:
 end=m.index(') -> int:\n')+len(') -> int:\n')
 m=m[:end]+new_branch+m[end:]
p=edit(p,old_wrap,m)
p=edit(p,func(p,'_WRAPPERS'),func(p7,'_WRAPPERS'))
m=func(p,'main')
m=edit(m,'''            if words == ("--health",):
                _require_live_role(k, "vps")
                liveness(k)
                return 0
''','''            if words in {("--health",), ("--health-sbox",)}:
                return _health(k, words)
''')
p=edit(p,func(p,'main'),m)
for name in ['_ImageChannelPolicy.publish','_ImageChannelPolicy._withdraw','_ImageChannelPolicy.close']:
 preserve(p,base_img,(name,))
changes.pop(IMAGE)
write_named(IMAGE,p,'Released channel-byte hunks plus exact separately held SafeBox startup/init/health entry. Protected P8 publisher and installer/core/P10 fields untouched.',p7)

# Native WebOwner uses the separately installed original uid1012, not an
# arbitrary replacement or any change to provider/P10 identities.
path=I+'Dockerfile'
before,now=changes[path]
source_docker=source(DONOR,path)
sbweb=''.join(x for x in source_docker.splitlines(keepends=True) if 'sbweb' in x)
assert len(sbweb.splitlines())==3 and not any('sbweb' in x for x in now.splitlines())
line=next((x for x in now.splitlines(keepends=True) if "trader-safe-box" in x and "groupadd" in x),None)
if line is None:
 line=next(x for x in now.splitlines(keepends=True) if "usermod --password" in x and "sbox" in x)
changes[path]=(before,edit(now,line,line+sbweb))


path=SAFE+'gate/server.py'
p9,p7=module(path)
p=p9
m=func(p,'Listener','__init__')
m=edit(m,'        self._live: dict[AcceptedConnection, threading.Thread] = {}\n',
 '''        self._live: dict[AcceptedConnection, threading.Thread] = {}
        self._pending_hello: dict[threading.Thread, socket.socket] = {}
        self._bound_path: tuple[int, int] | None = None
        self._clock = clock
''')
p=edit(p,func(p,'Listener','__init__'),m)
m=func(p,'Listener','start')
m=edit(m,'''        self._thread = threading.Thread(
            target=self._accept_loop, name=f"sbox-accept-{self._name}", daemon=True
        )
        self._thread.start()
''','''        try:
            self._remember_bound_path()
            self._thread = threading.Thread(
                target=self._accept_loop, name=f"sbox-accept-{self._name}", daemon=True
            )
            self._thread.start()
        except BaseException as primary:
            try:
                self.stop()
            except BaseException as cleanup:  # noqa: BLE001 -- Keep real startup and independent retirement errors.
                raise BaseExceptionGroup("local listener startup and retirement", [primary, cleanup]) from None
            raise
''')
m += '''

    def _remember_bound_path(self) -> None:
        if self._address.startswith("\\0"):
            return
        node = Path(self._address).stat(follow_symlinks=False)
        if not stat.S_ISSOCK(node.st_mode) or node.st_uid != os.geteuid():
            raise ServerError("local listener bind identity refused")
        self._bound_path = (node.st_dev, node.st_ino)
'''
p=edit(p,func(p,'Listener','start'),m)
m=func(p,'Listener','start_root_maintenance')
m=edit(m,'        self, clock: Clock, *, import_owner: ImportOwner | None = None\n',
 '''        self,
        clock: Clock,
        *,
        import_owner: ImportOwner | None = None,
        init_owner: InitOwner | None = None,
        tls_owner: TlsInitOwner | None = None,
''')
m=edit(m,'            serve_root_import,\n','            serve_root_import,\n            serve_root_init,\n')
m=edit(m,'        if self._socket is not None:\n','''        if init_owner is not None and type(init_owner) is not InitOwner:
            raise ServerError("maintenance init owner refused")
        if tls_owner is not None and (type(tls_owner) is not TlsInitOwner or init_owner is None):
            raise ServerError("maintenance TLS owner refused")
        if self._socket is not None:
''')
m=edit(m,'''        self._handler = (
            serve_root({}, clock)
            if import_owner is None
            else serve_root_import(import_owner.handle, clock)
        )
''','''        if init_owner is not None:
            self._handler = serve_root_init(
                init_owner.handle,
                clock,
                importer=None if import_owner is None else import_owner.handle,
                tls_initializer=None if tls_owner is None else tls_owner.handle,
            )
        else:
            self._handler = (
                serve_root({}, clock)
                if import_owner is None
                else serve_root_import(import_owner.handle, clock)
            )
''')
p=edit(p,func(p,'Listener','start_root_maintenance'),m)
m=func(p,'Listener','_accept_loop')
m=edit(m,'            if self._admission.mode == "key":\n',
    '            if self._stopping.is_set():\n                raw.close()\n                return\n            if self._admission.mode == "key":\n')
p=edit(p,func(p,'Listener','_accept_loop'),m)
m=func(p,'Listener','_handshake')
m=edit(m,'''            try:
                lease = self._admission.accept(raw)
            except AdmissionError:
                self.refusals.note(-1)
                return
            finally:
                self._handshakes.release()
            self._spawn(lease)

        threading.Thread(target=run, name=f"sbox-hello-{self._name}", daemon=True).start()
''','''            try:
                try:
                    lease = self._admission.accept(raw)
                except AdmissionError:
                    self.refusals.note(-1)
                    return
                self._spawn(lease)
            finally:
                self._handshakes.release()
                with self._lock:
                    self._pending_hello.pop(thread, None)

        thread = threading.Thread(target=run, name=f"sbox-hello-{self._name}", daemon=True)
        with self._lock:
            stopping = self._stopping.is_set()
            if not stopping:
                self._pending_hello[thread] = raw
        if stopping:
            self._handshakes.release()
            raw.close()
            return
        try:
            thread.start()
        except BaseException:
            with self._lock:
                self._pending_hello.pop(thread, None)
            self._handshakes.release()
            raw.close()
            raise
''')
p=edit(p,func(p,'Listener','_handshake'),m)
m=func(p,'Listener','_spawn')
m=edit(m,'''        with self._lock:
            self._live[lease] = thread
        thread.start()
''','''        with self._lock:
            stopping = self._stopping.is_set()
            if not stopping:
                self._live[lease] = thread
        if stopping:
            lease.close()
            return
        try:
            thread.start()
        except BaseException:
            with self._lock:
                self._live.pop(lease, None)
            lease.close()
            raise
''')
p=edit(p,func(p,'Listener','_spawn'),m)
m=func(p,'Listener','_stop_root_maintenance')
p=edit(p,m,'''    def _stop_root_maintenance(self, owner: _MaintenanceRootOwner) -> None:
        self._quiesce()
        try:
            self.refusals.flush(force=True)
        finally:
            owner.close()
''')
m=func(p,'Listener','stop')
p=edit(p,m,'''    def _quiesce(self) -> None:
        """Retire this actual accept/hello/worker set before closing stores."""
        with self._lock:
            self._stopping.set()
            listener, accept = self._socket, self._thread
            pending = tuple(self._pending_hello.items())
            live = tuple(self._live.items())
        failures: list[BaseException] = []
        if listener is not None:
            try:
                listener.close()
            except BaseException as error:  # noqa: BLE001 -- Signal independently retained leases.
                failures.append(error)
        for _, raw in pending:
            with suppress(OSError):
                raw.shutdown(socket.SHUT_RDWR)
        for lease, _ in live:
            try:
                lease.shutdown()
            except BaseException as error:  # noqa: BLE001 -- Retain errors and continue other owners.
                failures.append(error)
        deadline = self._clock.monotonic_ns() + int(THREAD_JOIN_S * 1_000_000_000)
        self._join_local(accept, self._remaining_join(deadline), failures)
        for thread, _ in pending:
            self._join_local(thread, self._remaining_join(deadline), failures)
        for _, thread in live:
            self._join_local(thread, THREAD_JOIN_S, failures)
        with self._lock:
            remaining = bool(self._pending_hello or self._live)
        if remaining and not failures:
            failures.append(ServerError("local listener ownership still active"))
        if failures:
            raise BaseExceptionGroup("local listener retirement unconfirmed", failures)

    def _remaining_join(self, deadline: int) -> float:
        return max(0.0, (deadline - self._clock.monotonic_ns()) / 1_000_000_000)

    @staticmethod
    def _join_local(
        thread: threading.Thread | None, wait: float, failures: list[BaseException]
    ) -> None:
        if thread is None:
            return
        if thread.ident is not None:
            thread.join(wait)
        if thread.is_alive():
            failures.append(ServerError("local listener thread retirement unconfirmed"))

    def local_health(self) -> dict[str, str | int]:
        """Report actual listening FD and pathname identity for this bound run."""
        with self._lock:
            listener, thread, held_path = self._socket, self._thread, self._bound_path
            stopped = self._stopping.is_set()
        if stopped or listener is None or thread is None or held_path is None or not thread.is_alive():
            raise ServerError("local listener unavailable")
        fd = listener.fileno()
        fd_info = os.fstat(fd)
        path_info = Path(self._address).stat(follow_symlinks=False)
        observing = listener.getsockname() == self._address and listener.getsockopt(
            socket.SOL_SOCKET, socket.SO_ACCEPTCONN
        ) == 1
        with self._lock:
            current = (
                self._socket is listener
                and self._thread is thread
                and not self._stopping.is_set()
                and thread.is_alive()
                and listener.fileno() == fd
            )
        if (
            not observing or not current
            or not stat.S_ISSOCK(fd_info.st_mode)
            or not stat.S_ISSOCK(path_info.st_mode)
            or path_info.st_uid != os.geteuid()
            or (path_info.st_dev, path_info.st_ino) != held_path
        ):
            raise ServerError("local listener identity differs")
        return {
            "name": self._name,
            "path": self._address,
            "fd_device": fd_info.st_dev,
            "fd_inode": fd_info.st_ino,
            "path_device": path_info.st_dev,
            "path_inode": path_info.st_ino,
            "uid": path_info.st_uid,
            "mode": stat.S_IMODE(path_info.st_mode),
        }

    def stop(self) -> None:
        owner = getattr(self, "_maintenance_owner", None)
        if isinstance(owner, _MaintenanceRootOwner):
            self._stop_root_maintenance(owner)
            return
        self._quiesce()
        self.refusals.flush(force=True)
        if self._bound_path is not None:
            path = Path(self._address)
            try:
                node = path.stat(follow_symlinks=False)
            except FileNotFoundError:
                return
            if not stat.S_ISSOCK(node.st_mode) or (node.st_dev, node.st_ino) != self._bound_path:
                raise ServerError("local listener path custody changed")
            path.unlink()
''')
p=add_binding(p,'from contextlib import suppress')
assert all(func(p,x)==func(p9,x) for x in ('serve_gate','_bind'))
write_named(path,p,'Original native listener health and bounded physical owner quiescence (same accept/hello/live timings and existing real guards).',p7)


# Include two already-consumed explicit existing router helper filenames that
# current Docker COPY uses but current ignore rules would otherwise reject.
ignore=I+'.dockerignore'
orig,now=changes[ignore]
for f in ('safebox_state.py','brain_account_operations.py'):
 if '\n!'+f+'\n' not in now:
  assert '\n!'+f+'\n' in source(DONOR,ignore)
  now+='!'+f+'\n'
changes[ignore]=(orig,now)
with open(__file__,'rb') as f:authoring_sha=pin(f.read())

# Source-only compile and lint. Original new foundation source keeps exact
# author bytes. Temp copies are excluded, no imports or package startup.
temp=pathlib.Path(__file__).resolve().parent
assert temp.parent.name=='pt-tmp' and temp.parent.parent.name=='.cache'
source_temp=temp/'exact-projection'
source_temp.mkdir(exist_ok=True)
ruff='C:/Users/NSDAA/CRYPTO/.venv/Scripts/ruff.exe'
config=temp/'pyproject.toml'
config.write_bytes(source(RECEIVER,PACKAGE).encode())
source_receiver_files=git('ls-tree','-r','--name-only',RECEIVER).decode().splitlines()
source_donor_files=git('ls-tree','-r','--name-only',DONOR).decode().splitlines()
products=set(source_receiver_files)|set(changes)
def paths_of(module):
 target=module.replace('.','/')
 return [p for p in ('src/'+target+'.py','src/'+target+'/__init__.py',target+'.py',target+'/__init__.py') if p in products]
def candidate(path):
 return changes[path][1] if path in changes else source(RECEIVER,path)
def static_check(item):
 path,(before,after)=item
 issues=[]
 if path.endswith('.py'):
  compile(after,path,'exec')
  rows=ast.dump(ast.parse(after))
  if path not in frozen_foundations:
   args=(ruff,'check','--config',str(config),'--select','I001','--fix','--no-cache','--stdin-filename',path,'-')
   result=run(args,input=after.encode())
   after=result.stdout.decode()
   args=(ruff,'format','--config',str(config),'--no-cache','--stdin-filename',path,'-')
   after=run(args,input=after.encode()).stdout.decode()
   # Formatting and import order only. All actual definitions/body AST remain.
   def executable(data):
    tree=ast.parse(data)
    tree.body=[n for n in tree.body if not isinstance(n,(ast.Import,ast.ImportFrom))]
    return ast.dump(tree)
   assert executable(item[1][1])==executable(after),path
  lint=subprocess.run((ruff,'check','--config',str(config),'--no-cache','--stdin-filename',path,'-'),input=after.encode(),capture_output=True)
  if lint.returncode: issues.append(lint.stdout.decode()+lint.stderr.decode())
  fmt=subprocess.run((ruff,'format','--check','--config',str(config),'--no-cache','--stdin-filename',path,'-'),input=after.encode(),capture_output=True)
  if fmt.returncode:issues.append('ruff format: '+fmt.stderr.decode())
 elif path.endswith('.toml'):tomllib.loads(after)
 elif path.endswith('.json'):json.loads(after)
 return path,(before,after),issues

with ThreadPoolExecutor(max_workers=4) as pool:
 linted=list(pool.map(static_check,changes.items()))
warnings={}
for path,result,issues in linted:
 changes[path]=result
 if issues:warnings[path]=issues
print('Static paths',len(changes),'Ruff findings',len(warnings),flush=True)
for path,reason in warnings.items():print(path,reason,flush=True)

# Tree consistency proof uses only actual assembly code module imports, no
# module execution, protected bytes, daemon state or unapproved dependencies.
import_problems=[]
for path,(before,after) in changes.items():
 if not path.endswith('.py'):continue
 root=ast.parse(after)
 for node in ast.walk(root):
  if isinstance(node,ast.ImportFrom) and node.module and node.level==0 and node.module.startswith(('trader_', 'trader.', 'scripts.', 'deploy.')):
   module_paths=paths_of(node.module)
   if not module_paths and not all(paths_of(node.module+'.'+n.name) for n in node.names):
    import_problems.append({'origin':path,'line':node.lineno,'missing_module':node.module})
   if module_paths and not any(part in node.module for part in ('._','types')):
    # Simple original declaration availability sanity check where the provider
    # module has a known explicit module symbol; distinguish module imports.
    module_path=module_paths[0]
    modsrc=candidate(module_path)
    declared=set()
    for defn in ast.walk(ast.parse(modsrc)):
     if isinstance(defn,(ast.Import,ast.ImportFrom)):declared|={n.asname or n.name.split('.')[0] for n in defn.names}
     if isinstance(defn,(ast.ClassDef,ast.FunctionDef,ast.AsyncFunctionDef)):declared.add(defn.name)
     if isinstance(defn,ast.Name) and isinstance(defn.ctx,ast.Store):declared.add(defn.id)
    for requested in node.names:
     if requested.name=='*' or requested.name in declared or paths_of(node.module+'.'+requested.name):continue
     import_problems.append({'origin':path,'line':node.lineno,'dep':module_path,'missing_symbol':requested.name})
print('Static imports',import_problems,flush=True)

# P9 owns actual manifest; provide explicit candidate rows against original
# receiver values. Temporary release-source manifest is verified separately.
old_mf=tomllib.loads(source(RECEIVER,MF))['file']
mfbase={r['path']:r for r in old_mf}
proposed_rows={}
for path,(before,after) in changes.items():
 if path.startswith(SAFE):
  known=mfbase.get(path)
  if known is not None:
   assert known['kind']=='FILE' and known['sha256']==pin(before)['sha256'],path
  proposed_rows[path]={'old_current_sha256':None if known is None else known['sha256'],
   'candidate_sha256':pin(after)['sha256'],'kind':'FILE'}
assert MF not in changes
for held in ['src/trader/adapters/base/sbox_verbs.py','src/trader/sys/service/sbox_channel.py','src/trader/sys/service/execution_bootstrap.py','src/trader/sys/service/app.py','src/trader/agent/brain/runtime.py','src/trader_harness/supervisor/invocation.py','src/trader_domain/brain_wire.py','src/trader_domain/brain_records.py','src/trader_safebox/attestd/spawn_profile.py','src/trader_safebox/attestd/data/deciders.toml']:
 assert held not in changes
parts=[]
for path,(before,after) in sorted(changes.items()):
 parts.append(f'diff --git a/{path} b/{path}\n')
 if not before:parts.append('new file mode 100644\n')
 parts+=difflib.unified_diff(before.splitlines(keepends=True),after.splitlines(keepends=True),fromfile='a/'+path if before else '/dev/null',tofile='b/'+path)
 dest=source_temp/path
 dest.parent.mkdir(parents=True,exist_ok=True)
 if before:dest.write_bytes(before.encode())
patch=''.join(parts).encode()
# Never use live recipient index for a patch preimage. Exact cache regular files
# receive apply-check only. Run outside Git project traversal.
import os
readonly_apply_env=os.environ.copy()
readonly_apply_env['GIT_CEILING_DIRECTORIES']=str(temp.parent)
apply=subprocess.run(('git','--no-optional-locks','apply','--check','-'),cwd=source_temp,input=patch,capture_output=True,env=readonly_apply_env)
for path,(before,after) in changes.items():
 dest=source_temp/path
 if before:assert dest.read_bytes()==before.encode()
 dest.parent.mkdir(parents=True,exist_ok=True)
 dest.write_bytes(after.encode())
proof={
 'candidate':'P9 complete source-only native Root/SafeBox producer proposal under extra owner lease precondition.',
 'receiver':RECEIVER,'actual_live_recipient_at_compose':actual_head,'donor':DONOR,
 'p7_donor_C0':pin(REVIEW.read_bytes()),'author_cache_script':authoring_sha,
 'source_patch':pin(patch),
 'apply_check':{'code':apply.returncode,'stderr':apply.stderr.decode().splitlines()[:30]},
 'import_symbol_observations':import_problems,'ruff_findings':warnings,
 'candidate_current_manifest_rows_owner_must_merge':proposed_rows,
 'held':'No source/Git writes to actual P9 branch. P8 protected release publisher/V4 and P10 provider ServiceSpec untouched; original operational activation timings remain None and require native measurement, no deployment/qualification.',
 'path_sources':{p:{'before':file_pin(RECEIVER,p),'candidate':pin(a),'donor':file_pin(DONOR,p),'role':scopes[p]} for p,(b,a) in changes.items()},
}
state=(json.dumps(proof,sort_keys=True,indent=2)+'\n').encode()
(temp/'static-draft.json').write_bytes(state)
(temp/'source-draft.patch').write_bytes(patch)
if warnings or import_problems or apply.returncode:
 print(json.dumps({'excluded_owned_draft':str(temp),'status':'Further static compatibility work required','candidate_files':len(changes),'apply_check':proof['apply_check'],'lint_files':len(warnings),'import_findings':len(import_problems)}),flush=True)
 sys.exit(1)
out=CACHE/'p9-single-native-charter-producer-complete-source'
out.mkdir(exist_ok=False)
for file,raw in [('source.patch',patch),('manifest.json',state)]:
 with (out/file).open('xb') as f:f.write(raw)
 print(file,pin(raw))
objects.stdin.close();assert objects.wait()==0

