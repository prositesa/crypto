# Proves that the kernel enforces trader's process limit. RLIMIT_NPROC counts every task of the
# uid in the whole kernel, including ones this container cannot see (on Docker Desktop: the WSL
# distros' uid 1000), so the SOFT limit is raised in steps of 50 until one fork works, then the
# program forks until the kernel refuses. The hard limit stays as the image set it.
import os, resource, signal, time
soft, hard = resource.getrlimit(resource.RLIMIT_NPROC)
children, error, used = [], "none", None
def spawn():
    pid = os.fork()
    if pid == 0:
        time.sleep(30); os._exit(0)
    children.append(pid)
for limit in range(50, hard + 1, 50):
    resource.setrlimit(resource.RLIMIT_NPROC, (limit, hard))
    try:
        spawn()
    except BlockingIOError:
        continue
    used = limit
    break
try:
    while used is not None and len(children) < 500:
        spawn()
except OSError as exc:
    error = type(exc).__name__ + " errno " + str(exc.errno)
for pid in children:
    os.kill(pid, signal.SIGKILL); os.waitpid(pid, 0)
print(f"hard={hard} soft_used={used} forks_ok={len(children)} error={error}")
