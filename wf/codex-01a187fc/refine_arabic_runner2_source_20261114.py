from pathlib import Path
r=Path("C:/Users/NSDAA/CRYPTO");w=r/".claude/worktrees/p6-portal-arabic-assets"
e=r/".cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1/portal-http-runtime-next-v1/packaged-assets-author-v1/actual-pregate-runner2-repair-v1"
p=w/"tests/unit/dash/test_assets.py";raw=p.read_bytes();(e/"STATIC001_SOURCE.py").write_bytes(raw)
s=raw.decode("utf-8");start=s.index("\n\ndef _asset_command(");stop=s.index("\n    after_failure = _fd_state()\n    healthy = assets.PortalAssets().select",start)
helper=s[start:stop];s=s[:start]+s[stop:];s=s.rstrip()+"\n"+helper+"\n"
old='''        if not select.select([pidfd], [], [], timeout_s)[0]:
            raise subprocess.TimeoutExpired(command, timeout_s)
        status = os.waitid(os.P_PID, child.pid, os.WEXITED | os.WNOWAIT)
        if status is None or status.si_pid != child.pid:
            raise RuntimeError("ASSET_RUNNER_TERMINAL_UNCONFIRMED")
        code = status.si_status if status.si_code == os.CLD_EXITED else -status.si_status
        if code:
            raise subprocess.CalledProcessError(code, command)
'''
assert s.count(old)==1;s=s.replace(old,"        code = terminal(child, pidfd)\n")
needle='''    try:
        stdout = stdout_path.open("wb")'''
replacement='''    def terminal(child: subprocess.Popen[bytes], pidfd: int) -> int:
        if not select.select([pidfd], [], [], timeout_s)[0]:
            raise subprocess.TimeoutExpired(command, timeout_s)
        status = os.waitid(os.P_PID, child.pid, os.WEXITED | os.WNOWAIT)
        if status is None or status.si_pid != child.pid:
            raise RuntimeError("ASSET_RUNNER_TERMINAL_UNCONFIRMED")
        observed = status.si_status if status.si_code == os.CLD_EXITED else -status.si_status
        if observed:
            raise subprocess.CalledProcessError(observed, command)
        return observed

    try:
        stdout = stdout_path.open("wb")'''
assert s.count(needle)==1;s=s.replace(needle,replacement)
p.write_bytes(s.encode("utf-8"))

