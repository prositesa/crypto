from pathlib import Path
import hashlib
import json
import runpy

ROOT=Path('C:/Users/NSDAA/CRYPTO');HERE=Path(__file__).resolve().parent
SOURCE=ROOT/'.claude/worktrees/p6-attestd-runkinds/src/trader/sys/service/brain_installation.py'
data=SOURCE.read_bytes()
proof={'state':'ROOT_BOUNDED_DESIGN_ACK_NATIVE_UNRUN','owner':'UID harness, same leased account_control.py; no extra path','source_path':'src/trader/sys/service/brain_installation.py','source_sha256':hashlib.sha256(data).hexdigest(),
 'exact_closure':'Complete transitive native _clock_* closure lines351-767 with24 constants, _ClockDomainError/_ClockNativeCall/_MOUNT_FIELDS10, actual openat2/fstatfs/proc/selfPID/status/mount/ns anchors/offset parsing and before-after guarded feature snapshots. Author must mechanically prove AST/constant dependency completeness and preserve every guard; no partial triple-absence helper.',
 'authority':'Actual native local measurement only; all-absent feature tuple can mean kernel-global ONLY after guarded native context proof. Supplied DTO, missing path alone, uname/version, bool/default/desired namespace never qualify. Require exact original Core request boot/domain/deadline and existing Clock.',
 'architecture':'Actual source scope.py146-153 restricts ctypes for Phase3 prefixes; harness is not included, ctypes stdlib accepted. No rules/grants/import exceptions or Core import authorized. Full architecture/native/mutations remain UNRUN.',
 'required_proof':'Whole existing new operation-control tests retain all cases, add actual native current domain and meaningful pure/guard mutants; qualify target native global route separately. No ARM emulation/native acceptance from static clones.',
 'retained_lookup':'RETAINED_IDENTICAL/UNKNOWN never reuses RUN. No lookup-only ABI yet; explicit recovery producer debt until actual Root retained API/guards are reviewed.'}
out=HERE/'ROOT_HARNESS_NATIVE_CLOCK_PREFLIGHT.json';assert not out.exists();out.write_text(json.dumps(proof,indent=2)+'\n',encoding='utf-8')
api=runpy.run_path(str(ROOT/'.cache/continuation-20261024/record_terminal_20261105.py'));update,checked=api['update'],api['checked']
lines=(ROOT/'docs/HANDOFF.md').read_text(encoding='utf-8').splitlines()
prefix='- **P6 genuine HUMAN account LOGOUT/REMOVE producer CLAIM';line=next(x for x in lines if x.startswith(prefix))
line+=(' Root ACK exact complete existing Core native-clock closure mirrored independently inside SAME UID-owned account_control.py: all guarded proc/openat2/fstatfs/mount/selfPID/status/ns/beforeafter checks and24constants retained, no Core import/rule/grantchange/plainabsencefallback. '
 'Architecture preflight existingPhase3-onlyctypes ban does not coverharness; actual fullarchitecture/native target/mutations remainOPEN. Proof ROOT_HARNESS_NATIVE_CLOCK_PREFLIGHT.json. '
 'RETAINED_IDENTICAL/UNKNOWN never resendsRUN; metadata-only retained completion lookup is explicit unresolvedproducer until actual Root durable API/guards reviewed.')
rowprefix='| P6 genuine HUMAN LOGOUT/REMOVE producer |';row=next(x for x in lines if x.startswith(rowprefix))
row=row[:-2]+' Native guarded clock closure mirror ACK within existingfile, no grants/fallback; retained metadata lookup OPEN/no RUN replay. |'
update(ROOT,checked(ROOT,'git','rev-parse','HEAD'),'docs: bind harness deadlines to guarded native clock measurement',[(prefix,line),(rowprefix,row)],
 '- ROOT مهلة الخروج ستُربط بقياس الساعة المحلي المحمي الموجود في المشروع، مع حفظ ضوابطه. غياب ملفات النظام وحده لا يُحسب إثباتًا؛ الفحص الفعلي ومسار استعادة النتيجة المحفوظة ما زالا مفتوحين.')
