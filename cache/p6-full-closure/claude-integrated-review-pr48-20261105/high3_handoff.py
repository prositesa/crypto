"""Narrow native flock custody handoff, cache only, Root2f0d3002 preclaimed."""
from pathlib import Path
import subprocess

root=Path('C:/Users/NSDAA/CRYPTO');out=Path(__file__).parent/'high3-repair'
rel='src/trader/execution/ejournal.py'
raw=subprocess.check_output(['git','show','4c1386f1:'+rel],cwd=root)
for group in ['originals','files']:
    p=out/group/rel;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(raw)
p=out/'files'/rel;s=p.read_text(encoding='utf-8')
anchor='class EmergencyJournal:'
new='''class JournalCustody:
    """One-use native directory/flock owner; no permission or caller-ready proof.

    Construction opens the existing private lock itself. Duplication preserves
    the same kernel open-file-description lock and verifies native inode custody.
    """

    def __init__(self, directory: Path, owner_uid: int) -> None:
        self._directory: StateDirectory | None = StateDirectory(directory, owner_uid)
        self._lock = -1
        try:
            self._lock = self._directory.acquire(".journal.lock", existing_only=True)
        except (OSError, SinkFailureError):
            self.close()
            raise

    @classmethod
    def duplicate(cls, source: StateDirectory, descriptor: int) -> JournalCustody:
        if type(source) is not StateDirectory or type(descriptor) is not int or descriptor < 0:
            raise SinkFailureError("JOURNAL_CUSTODY_REFUSED")
        source.file_check(".journal.lock", descriptor)
        fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
        owned = cls.__new__(cls)
        owned._directory, owned._lock = None, -1
        try:
            owned._directory = StateDirectory(source.path, source.owner_uid)
            if owned._directory.identity != source.identity:
                raise SinkFailureError("JOURNAL_CUSTODY_CHANGED")
            owned._lock = os.dup(descriptor)
            owned._directory.file_check(".journal.lock", owned._lock)
        except (OSError, SinkFailureError):
            owned.close()
            raise
        return owned

    def take(self, owner_uid: int) -> tuple[StateDirectory, int]:
        native, descriptor = self._directory, self._lock
        if native is None or descriptor < 0 or native.owner_uid != owner_uid:
            raise SinkFailureError("JOURNAL_CUSTODY_CONSUMED")
        native.file_check(".journal.lock", descriptor)
        fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
        self._directory, self._lock = None, -1
        return native, descriptor

    def close(self) -> None:
        native, descriptor = self._directory, self._lock
        self._directory, self._lock = None, -1
        try:
            if descriptor >= 0:
                os.close(descriptor)
        finally:
            if native is not None:
                native.close()


'''
assert s.count(anchor)==1;s=s.replace(anchor,new+anchor)
a=s.index('class EmergencyJournal:')
old='        directory: Path,';i=s.index(old,a);s=s[:i]+s[i:].replace(old,'        directory: Path | JournalCustody,',1)
old='''        self._directory = StateDirectory(directory, owner_uid)
        self._lock = self._file = -1'''
new='''        self._lock = self._file = -1
        if type(directory) is JournalCustody:
            self._directory, self._lock = directory.take(owner_uid)
        else:
            self._directory = StateDirectory(directory, owner_uid)'''
assert old in s;s=s.replace(old,new,1)
old='            self._lock = self._directory.acquire(".journal.lock", existing_only=existing_only)'
new='''            if self._lock < 0:
                self._lock = self._directory.acquire(".journal.lock", existing_only=existing_only)'''
assert old in s;s=s.replace(old,new,1);p.write_text(s,encoding='utf-8')

p=out/'files/src/trader/admin/audit/replay.py';s=p.read_text(encoding='utf-8')
s=s.replace('from trader.execution.ejournal import BOOT, MERGED_RESERVE_BYTES, MIB, StateDirectory','from trader.execution.ejournal import BOOT, MERGED_RESERVE_BYTES, MIB, EmergencyJournal, JournalCustody, StateDirectory')
# Undo the superseded extra mode parameter: a real native custody owner now
# obtains the existing lock itself and transfers it without a boolean assertion.
s=s.replace('        existing_only: bool = False,\n','')
s=s.replace('        if type(existing_only) is not bool:\n            raise ValueError("native archive open mode required")\n','')
a=s.index('class JournalArchive:');i=s.index('        directory: Path,',a);s=s[:i]+s[i:].replace('        directory: Path,','        directory: Path | JournalCustody,',1)
s=s.replace('''        self._root = StateDirectory(directory, owner_uid)
        self._archive'''.replace('+',''),'''        if type(directory) is JournalCustody:
            self._root, self._lock = directory.take(owner_uid)
        else:
            self._root, self._lock = StateDirectory(directory, owner_uid), -1
        directory = self._root.path
        self._archive'''.replace('+',''))
s=s.replace('        self._lock = -1\n        self._counter = 0','        self._counter = 0')
s=s.replace('            self._lock = self._root.acquire(".journal.lock", existing_only=existing_only)','            if self._lock < 0:\n                self._lock = self._root.acquire(".journal.lock")')
anchor='    def _check(\n'
method='''    def prepare_current(
        self, *, spare_files: int, validate_companions: Callable[[StateDirectory], None],
    ) -> EmergencyJournal:
        """Verify/recover and allocate while retaining the same kernel flock."""
        with self._mutex:
            self.recover_existing(
                spare_files=spare_files, validate_companions=validate_companions
            )
            custody = JournalCustody.duplicate(self._root, self._lock)
            try:
                return EmergencyJournal(
                    custody, self.current_boot_id, self.owner.clock,
                    owner_uid=self._root.owner_uid, prealloc_mb=self.capacity // MIB,
                    spare_files=spare_files,
                )
            finally:
                custody.close()

'''
assert s.count(anchor)==1;s=s.replace(anchor,method+anchor);p.write_text(s,encoding='utf-8')

p=out/'files/src/trader/sys/service/safety_boot.py';s=p.read_text(encoding='utf-8')
s=s.replace('MIB, EmergencyJournal, StateDirectory, _read_file','MIB, JournalCustody, StateDirectory, _read_file')
a=s.index('    with closing(\n        JournalArchive(');z=s.index('    if (\n        store.core_writer',a)
new='''    with closing(JournalCustody(directory, os.geteuid())) as custody:
        with closing(JournalArchive(
            custody, owner, owner_uid=os.geteuid(), prealloc_mb=limits[0],
            current_boot_id=boot, retain_days=retain_days, db_timeout_ms=limits[2],
        )) as archive:
            with closing(archive.prepare_current(
                spare_files=limits[1], validate_companions=companions,
            )):
                if kernel_boot_id() != boot:
                    raise SinkFailureError("BOOT_ID_CHANGED")
                with closing(StateDirectory(directory, os.geteuid())) as native:
                    if native.identity != identity:
                        raise SinkFailureError("BOOT_DIRECTORY_CHANGED")
                    companions(native)
'''
s=s[:a]+new+s[z:];p.write_text(s,encoding='utf-8')
print('seven-file native handoff authored')
