# 1) 100 orphans: each child forks a grandchild that exits after 1 s, child exits at once,
#    so the grandchild is re-parented to PID 1 and becomes a zombie that only PID 1 can reap.
# 2) a non-reaping parent with 20 dead children (zombies owned by that parent), alive 8 s.
import os, time, sys
for _ in range(100):
    pid = os.fork()
    if pid == 0:
        if os.fork() == 0:
            time.sleep(1); os._exit(0)
        os._exit(0)
    os.waitpid(pid, 0)
if os.fork() == 0:
    os.setsid()
    for _ in range(20):
        if os.fork() == 0:
            os._exit(0)
    time.sleep(8)
    os._exit(0)
print("spawned")
