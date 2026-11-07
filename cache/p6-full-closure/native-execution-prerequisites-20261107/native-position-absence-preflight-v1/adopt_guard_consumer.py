import hashlib,json,subprocess
from pathlib import Path
W=Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/p5-native-reconciliation-runtime');C=Path(__file__).parent
p=W/'src/trader/sys/service/recon_runtime.py';before=p.read_bytes();expected=json.loads((C/'PROJECTION_AND_BATCH_WIP_PROOF.json').read_text(encoding='utf-8'))['files']['src/trader/sys/service/recon_runtime.py'];assert hashlib.sha256(before).hexdigest()==expected
assert subprocess.check_output(['git','status','--porcelain'],cwd=W,text=True).strip()==''
out=C/'guard-owner-consumer-v1';out.mkdir(exist_ok=True);(out/'recon_runtime_before.py').write_bytes(before)
s=before.decode('utf-8')
def replace(old,new):
 global s
 assert s.count(old)==1,old[:80]
 s=s.replace(old,new)
replace('from trader.execution.engine import ExecEngine\n','from trader.execution.engine import ExecEngine\nfrom trader.execution.guard import Guard, GuardBatchCoordinator, GuardWorkSnapshot\n')
replace('from trader.sys.service.oms_runtime import AsyncOmsRuntime\n','from trader.sys.service.entry_admission import NativeEntryAdmission, _NativeStartupFence\nfrom trader.sys.service.guard_group import GuardGroup\nfrom trader.sys.service.oms_runtime import AsyncOmsRuntime\n')
replace('from trader.sys.venues.registry import RetainedAccountReader\nfrom trader.sys.venues.start import ReconStartLane\n','from trader.sys.venues.registry import RetainedAccountReader, VenueBundle, VenueRegistry\nfrom trader.sys.venues.start import ReconStartLane, VenueStart\n')
types='''@dataclass(frozen=True, slots=True, eq=False)
class _NativeGuardBinding:
    """Actual consumed owners; metadata alone grants no restoration."""

    owner: object
    registry: VenueRegistry
    startup: VenueStart
    bundle: VenueBundle
    lanes: object
    group: GuardGroup
    children: tuple[tuple[VenueScope, Guard], ...]
    coordinator: GuardBatchCoordinator
    coordinator_bindings: object
    coordinator_lock: object
    guard_states: tuple[tuple[object, ...], ...]
    routes: tuple[tuple[VenueScope, RepairExecutor, Guard, ProtectionDesk, object], ...]


'''
replace('@dataclass(frozen=True, slots=True, eq=False)\nclass _NativeCapturedPass:',types+'@dataclass(frozen=True, slots=True, eq=False)\nclass _NativeCapturedPass:')
replace('    retained_account: object\n    projection: _NativeProjectionCapture | None','    retained_account: object\n    guard_binding: _NativeGuardBinding\n    guards: tuple[tuple[VenueScope, GuardWorkSnapshot], ...]\n    projection: _NativeProjectionCapture | None')
replace('        self._captured_pass: _NativeCapturedPass | None = None\n','        self._captured_pass: _NativeCapturedPass | None = None\n        self._guard_binding: _NativeGuardBinding | None = None\n')
needle='''            or not native_method_matches(
                self._prepare_native_projection,
                self,
                NativeLocalStateSource._prepare_native_projection,
            )'''
replace(needle,needle+'''
            or not native_method_matches(
                self._capture_guard_binding, self, NativeLocalStateSource._capture_guard_binding
            )
            or not native_method_matches(self._guard_work, self, NativeLocalStateSource._guard_work)''')
replace('        self._desks_frozen = True\n        self._settings, self._report_wait_ms = settings, wait','        self._desks_frozen = True\n        if self._execution is not None:\n            self._guard_binding = self._capture_guard_binding()\n        self._settings, self._report_wait_ms = settings, wait')
replace('        projection = None\n        if read.full:\n','        guards = self._guard_work()\n        guard_binding = self._guard_binding\n        if guard_binding is None:\n            raise NativeReconHeldError("RECON_ACTUAL_GUARD_CENSUS_UNAVAILABLE")\n        projection = None\n        if read.full:\n')
replace('            observation.retained_account,\n            projection,','            observation.retained_account,\n            guard_binding,\n            guards,\n            projection,')
methods=(C/'guard_consumer_methods.txt').read_text(encoding='utf-8')
replace('    def retire_pass(self) -> None:\n',methods+'\n\n    def retire_pass(self) -> None:\n')
p.write_text(s,encoding='utf-8')
print('Guard owner consumer adopted as source WIP; no native/source acceptance')
