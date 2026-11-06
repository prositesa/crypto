import json,os,platform,subprocess,sys
assert os.getresuid()==(1000,1000,1000)
assert sys.version_info[:3]==(3,14,8) and platform.machine()=="x86_64"
SCENARIO='import errno,fcntl,json,os,sys\nCASE=__CASE__\nRECEIVER=\'import errno,json,os,stat\\ntry:\\n    value=os.fstat(3)\\nexcept OSError as error:\\n    assert error.errno==errno.EBADF\\n    result={"fd3_survived":False,"fifo":False,"inheritable":None}\\nelse:\\n    assert stat.S_ISFIFO(value.st_mode)\\n    result={"fd3_survived":True,"fifo":True,"inheritable":os.get_inheritable(3)}\\nprint(json.dumps(result),flush=True)\\n\'\ntry:\n    os.fstat(3)\nexcept OSError as error:\n    assert error.errno==errno.EBADF\nelse:\n    raise AssertionError("unexpected owned-boundary FD3 occupied")\nguard=-1\nif CASE=="above":\n    guard=os.open("/dev/null",os.O_RDONLY|os.O_CLOEXEC)\n    assert guard==3\nreader,writer=os.pipe()\nassert reader==(4 if CASE=="above" else 3)\nbefore={"case":CASE,"reader":reader,"initial_inheritable":os.get_inheritable(reader),"initial_fdflags":fcntl.fcntl(reader,fcntl.F_GETFD)}\nassert before["initial_inheritable"] is False\nos.dup2(reader,3,inheritable=True)\nif CASE=="same-fixed":\n    os.set_inheritable(3,True)\nif reader!=3:\n    os.close(reader)\n    guard=-1  # dup2 consumed the owned guard\'s descriptor incarnation.\nos.close(writer)\nbefore.update(fd3_inheritable=os.get_inheritable(3),fd3_flags=fcntl.fcntl(3,fcntl.F_GETFD))\nprint(json.dumps(before),flush=True)\nos.execve(sys.executable,(sys.executable,"-I","-B","-c",RECEIVER),{"PATH":"/usr/local/bin:/usr/bin:/bin","HOME":"/tmp"})\n'
observations=[]
for case in ("same","same-fixed","above"):
    done=subprocess.run((sys.executable,"-I","-B","-c",SCENARIO.replace("__CASE__",repr(case))),
        capture_output=True,text=True,check=True,timeout=5,
        env={"PATH":"/usr/local/bin:/usr/bin:/bin","HOME":"/tmp"})
    assert done.stderr==""
    lines=[json.loads(line) for line in done.stdout.splitlines()]
    assert len(lines)==2
    before,after=lines
    expected=case!="same"
    assert before["case"]==case and before["reader"]==(4 if case=="above" else 3)
    assert before["initial_inheritable"] is False and before["initial_fdflags"]==1
    assert before["fd3_inheritable"] is expected and before["fd3_flags"]==(0 if expected else 1)
    assert after=={"fd3_survived":expected,"fifo":expected,"inheritable":True if expected else None}
    observations.append({"before":before,"after_exec":after})
print(json.dumps({"status":"FD3_EXEC_STDLIB_DIAGNOSTIC_ONLY","uid":list(os.getresuid()),
    "python":".".join(str(n) for n in sys.version_info[:3]),"observations":observations,
    "actual_role_reader_observed":False}),flush=True)
