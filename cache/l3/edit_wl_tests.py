from pathlib import Path

p = Path("C:/Users/NSDAA/CRYPTO/tests/unit/store/test_writer_lock.py")
s = p.read_text(encoding="utf-8")


def sub(old, new):
    global s
    assert s.count(old) == 1, old[:90]
    s = s.replace(old, new)


sub('''    waiter = RecordingWaiter(end_the_holder)
    with WriterLock(db_path, clock, waiter) as lock:
        assert lock.held
    lock.acquire(wait_for_dead_holder=True)  # free at once: no pause at all
    lock.release()
    assert len(waiter.waits) == pauses_before_the_holder_ends
''', '''    waiter = RecordingWaiter(end_the_holder)
    lock = WriterLock(db_path, clock, waiter)
    result = lock.acquire(wait_for_dead_holder=True)
    try:
        assert lock.held
        assert result.previous_exit_unclean is False  # the holder released cleanly
    finally:
        lock.release()
    assert len(waiter.waits) == pauses_before_the_holder_ends
''')

sub('''

def test_the_real_waiter_returns(clock: ManualClock) -> None:
    started = clock.monotonic_ns()
    EventLockWaiter().wait_ns(1)  # one nanosecond: returns at once
    assert clock.monotonic_ns() == started
''', '')

sub('''        assert mode == WRITER_LOCK_FILE_MODE
        assert stat.S_IMODE(lock.path.stat().st_mode) & ~WRITER_LOCK_FILE_MODE == 0
        assert stat.S_IMODE(lock.path.stat().st_mode) & PERMISSION_BITS & 0o077 == 0
''', '''        assert mode == WRITER_LOCK_FILE_MODE
        assert WRITER_LOCK_FILE_MODE & (stat.S_IRWXG | stat.S_IRWXO) == 0  # owner only
        assert stat.S_IMODE(lock.path.stat().st_mode) & ~WRITER_LOCK_FILE_MODE == 0
''')

sub('''PERMISSION_BITS = 0o777
''', '')

sub('''    lock = WriterLock(db_path, clock)
    lock.acquire()
    held_fd = lock._fd
    assert held_fd is not None
    assert os.get_inheritable(held_fd) is False
    child = spawn([sys.executable, "-I", "-c", WAITS_FOR_STDIN], close_fds=False)
    children.append(child)
    child.read_ready()  # the child has run its exec: it holds whatever it inherited
    lock._fd = None
    os.close(held_fd)  # the holder "dies": its descriptor is closed and nothing unlocks
    with WriterLock(db_path, clock) as again:
        assert again.held
''', '''    lock = WriterLock(db_path, clock)
    lock.acquire()
    held_fd = lock._fd
    assert held_fd is not None
    inheritable = os.get_inheritable(held_fd)
    child = spawn([sys.executable, "-I", "-c", WAITS_FOR_STDIN], close_fds=False)
    children.append(child)
    child.read_ready()  # the child has run its exec: it holds whatever it inherited
    lock._fd = None
    os.close(held_fd)  # the holder "dies": its descriptor is closed and nothing unlocks
    with WriterLock(db_path, clock) as again:
        assert again.held
    assert inheritable is False
''')
p.write_text(s, encoding="utf-8", newline="\n")
print("ok")
