from importlib import metadata
import hashlib
import json
from pathlib import Path
import zipfile

O=Path('C:/Users/NSDAA/CRYPTO/.cache/integration/p6-phase-join-01a20b61/c314-clock-development-deps-v1')
names={'pydantic','pydantic-core','annotated-types','typing-extensions','typing-inspection'}
ds={d.metadata['Name'].lower().replace('_','-'):d.version for d in metadata.distributions()}
present={n:ds[n] for n in names if n in ds}
if present:
    raise RuntimeError('Preserve unexpected partial/concurrent package installation')
out=O/'REFUSAL-TERMINAL.json'
if out.exists():
    raise RuntimeError('Preserve terminal refusal')
proof={'status':'DEVELOPMENT_INSTALL_OS_PERMISSION_REFUSAL','exit':1,'error':'WinError5 Access denied C:/Python314/Lib/site-packages/typing_inspection','target_package_distribution_metadata_after':present,'product_imports_or_Windows_product_tests':False,'ACL_integrity_or_credentials_modified':False,'system_files_deleted_or_alternative_install_retry':False,'qualified_source_or_native_program_modified':False,'SSH_census_ACK_retire_or_acceptance':False,'global_filesystem_unchanged_claimed':False,'remaining':'No escalation/permission change. Preserve all shared system paths; evaluate P7 bounded native fact-time proposal through actual source/tool review and official affected Linux.'}
out.write_text(json.dumps(proof,indent=2)+'\n',encoding='utf-8')
files={p.name:p.read_bytes() for p in O.iterdir() if p.is_file()}
archive=O/'C314-DEVELOPMENT-DEPENDENCY-REFUSAL.zip'
with zipfile.ZipFile(archive,'x',compression=zipfile.ZIP_DEFLATED) as z:
    for n,b in sorted(files.items()):z.writestr(n,b)
with zipfile.ZipFile(archive) as z:
    if z.testzip() is not None or set(z.namelist())!=set(files) or any(z.read(n)!=b for n,b in files.items()):
        raise RuntimeError('Archive byte/CRC mismatch')
print(json.dumps({'terminal_sha256':hashlib.sha256(out.read_bytes()).hexdigest(),'archive_sha256':hashlib.sha256(archive.read_bytes()).hexdigest(),'byte_crc_members':len(files),'state':proof['status']}))
