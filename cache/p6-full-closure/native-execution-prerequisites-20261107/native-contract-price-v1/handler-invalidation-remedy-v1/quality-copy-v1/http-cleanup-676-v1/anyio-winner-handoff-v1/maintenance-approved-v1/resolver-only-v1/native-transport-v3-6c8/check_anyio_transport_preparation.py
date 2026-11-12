"""Meaningful local model/refusal checks only; no SSH, child process, signals or native claim."""
from __future__ import annotations
import ast
import base64
import copy
from contextlib import ExitStack
from dataclasses import fields, replace
import hashlib
import io
import json
from pathlib import Path
import stat
import sys
from types import ModuleType, SimpleNamespace
import unittest
from unittest.mock import patch

R = Path("C:/Users/NSDAA/CRYPTO")
REL = ".cache/p6-full-closure/native-execution-prerequisites-20261107/native-contract-price-v1/handler-invalidation-remedy-v1/quality-copy-v1/http-cleanup-676-v1/anyio-winner-handoff-v1/maintenance-approved-v1/resolver-only-v1/native-transport-v3-6c8"
B = Path("\\\\?\\"+str(R/REL))
OUTPUT = B/"eof-repair-v1"
def raw(name): return (B/name).read_bytes()
def sha(value): return hashlib.sha256(value).hexdigest()
def load(name):
    module = ModuleType("_local_anyio_model_"+name.replace(".","_"))
    module.__file__ = str(R/REL/name)
    exec(compile(raw(name),module.__file__,"exec"),module.__dict__)
    return module
N=load("native_maintenance_DRAFT.py")
H=load("transport_host_DRAFT.py")

def valid(files=False,dirs=True):
    # Synthetic IDs are local fixtures only, never written to executable native envelopes.
    return {"format":"anyio.native-envelope.v1","source_head":N.HEAD,"data_id":N.DATA_ID,
            "image_id":"a"*64,"image_receipt_sha256":"b"*64,
            "runs_id":[66304,100,1000,1000,0o700],
            "runner_lock_id":[66304,101,stat.S_IFREG|0o600,1000,1000,1,0,1,1],
            "directories":{n:[66304,200+i,1000,1000,0o700] for i,n in enumerate(N.DIRS)} if dirs else {},
            "files":{n:[66304,300+i,stat.S_IFREG|0o644,1000,1000,1,r["bytes"],1,1]
                     for i,(n,r) in enumerate(N.ASSETS.items())} if files else {}}

def info(row):
    return SimpleNamespace(st_dev=row[0],st_ino=row[1],st_mode=row[2],st_uid=row[3],st_gid=row[4],
                           st_nlink=row[5],st_size=row[6],st_mtime_ns=row[7],st_ctime_ns=row[8])

def pipe(fd):
    return SimpleNamespace(fileno=lambda:fd,close=lambda:None)

class Checks(unittest.TestCase):
    def setUp(self):
        # Linux constant values only for explicit mocked OS boundaries; this does not make
        # Windows a native carrier and never permits real Linux open/signal operations.
        for name,value in {"O_NOFOLLOW":0x20000,"O_CLOEXEC":0x80000,"O_NONBLOCK":0x800,"O_DIRECTORY":0x10000}.items():
            self.enterContext(patch.object(N.os,name,value,create=True))
        self.enterContext(patch.object(N.signal,"SIGKILL",9,create=True))

    def test_exact_after_subset(self):
        original={n.name:ast.dump(n,include_attributes=False) for n in ast.parse(raw("native_maintenance_DRAFT.py")).body if isinstance(n,ast.FunctionDef)}
        subset={n.name:ast.dump(n,include_attributes=False) for n in ast.parse(raw("after_file_DRAFT.py")).body if isinstance(n,ast.FunctionDef)}
        self.assertEqual(len(subset)-1,15)
        for name,node in subset.items():
            if name != "main": self.assertEqual(node,original[name],name)
        self.assertLess(len(raw("after_file_DRAFT.py")),24000)

    def test_envelope_positive_and_bootstrap(self):
        for value,dirs in [(valid(),True),(valid(files=True),True),(valid(dirs=False),False)]:
            self.assertEqual(N.envelope(json.dumps(value),dirs),value)

    def test_envelope_hostile_inputs(self):
        samples=[]
        for key,bad in [("source_head","bad"),("data_id",[66304,2,1000,1000,488]),("image_id",None),
                        ("image_id","0"*64),("image_id","G"*64),("image_receipt_sha256",""),
                        ("runs_id",[66304,1,1000,1000,0o777]),("runner_lock_id",[66304,1,stat.S_IFLNK|0o600,1000,1000,1,0,1,1]),
                        ("runner_lock_id",[66304,1,stat.S_IFREG|0o600,1000,1000,1,4,1,1]),
                        ("files",{"../foreign":[1]*9}),("files",{"requirements.lock":[1]*9}),
                        ("directories",{}),("format","unknown")]:
            row=valid();row[key]=bad;samples.append(row)
        row=valid();row["extra"]=True;samples.append(row)
        row=valid();row["directories"]["tmp"]=row["directories"][""];samples.append(row)
        row=valid();row["directories"]["tmp"][0]=1;samples.append(row)
        row=valid(files=True);row["files"]["requirements.lock"][2]=stat.S_IFREG|0o666;samples.append(row)
        row=valid(files=True);row["files"]["requirements.lock"][5]=2;samples.append(row)
        for index,row in enumerate(samples):
            with self.subTest(index=index),self.assertRaises(ValueError): N.envelope(json.dumps(row),True)
        with self.assertRaises(ValueError):N.envelope(" "*32769,True)

    def test_invalid_asset_refuses_before_open(self):
        with patch.object(N.os,"open",side_effect=AssertionError("NO_IO")):
            for name in ["../requirements.lock","/data/foo","inputs/scripts/lock.py","deploy/router/bootstrap.toml",None]:
                with self.subTest(name=name),self.assertRaises(ValueError):N.file_check(valid(),{},name)

    def test_file_check_first_id_original_id_and_mismatch(self):
        name="requirements.lock"; payload=(B/"inputs"/name).read_bytes();value=valid(files=True)
        record=value["files"][name];metadata=info(record)
        opened={"inputs":40};closed=[]
        with patch.object(N.os,"open",return_value=50),patch.object(N.os,"fstat",return_value=metadata),patch.object(N.os,"stat",return_value=metadata),patch.object(N,"absent"),patch.object(N.os,"close",side_effect=closed.append):
            with patch.object(N.os,"read",side_effect=[payload,b""]):
                self.assertEqual(N.file_check(value,opened,name),record)
            fresh=valid()
            with patch.object(N.os,"read",side_effect=[payload,b""]):
                self.assertEqual(N.file_check(fresh,opened,name),record)
            bad=copy.deepcopy(value);bad["files"][name][1]+=1
            with patch.object(N.os,"read",side_effect=AssertionError("NO_READ_BEFORE_ORIGINAL_JOIN")),self.assertRaisesRegex(ValueError,"ORIGINAL_INSTALLED_FILE_CHANGED"):
                N.file_check(bad,opened,name)
        self.assertEqual(closed,[50,50,50])

    def test_file_check_rejects_symlink_multiple_links_and_changed_named_file(self):
        name="requirements.lock"; value=valid(files=True);record=value["files"][name]
        for index,bad in [(2,stat.S_IFLNK|0o644),(5,2),(4,0),(6,record[6]+1)]:
            row=record.copy();row[index]=bad
            with self.subTest(index=index),patch.object(N.os,"open",return_value=50),patch.object(N.os,"fstat",return_value=info(row)),patch.object(N.os,"close"),patch.object(N.os,"read",side_effect=AssertionError("NO_READ")),self.assertRaisesRegex(ValueError,"EXACT_INSTALLED_FILE_REQUIRED"):
                N.file_check(value,{"inputs":40},name)
        row=record.copy();row[1]+=1
        with patch.object(N.os,"open",return_value=50),patch.object(N.os,"fstat",return_value=info(record)),patch.object(N.os,"stat",return_value=info(row)),patch.object(N.os,"close"),patch.object(N.os,"read",side_effect=[(B/"inputs"/name).read_bytes(),b""]),self.assertRaisesRegex(ValueError,"INSTALLED_FILE_CHANGED_DURING_READ"):
            N.file_check(value,{"inputs":40},name)

    def test_unknown_namespace_stops_cleanup_before_unlink(self):
        value=valid(files=True);opened={n:i for i,n in enumerate(N.DIRS)}
        with patch.object(N,"names",return_value=["unknown"]),patch.object(N.os,"unlink",side_effect=AssertionError("NO_DELETE")),self.assertRaisesRegex(ValueError,"UNKNOWN_OR_MISSING_NAMESPACE_HOLD"):
            N.cleanup(value,90,opened,{"removed_files":[],"removed_directories":[]})
        with patch.object(N.os,"unlink",side_effect=AssertionError("NO_DELETE")),self.assertRaisesRegex(ValueError,"ALL_ORIGINAL_FILE_IDS_REQUIRED"):
            N.cleanup(valid(),90,opened,{})

    def test_census_tmp_and_sidecars_are_not_owned(self):
        opened={n:i for i,n in enumerate(N.DIRS)};byfd={i:[] for i in opened.values()}
        for n in N.DIRS[1:]:
            parent,_,leaf=n.rpartition("/");byfd[opened[parent]].append(leaf)
        for n in N.ASSETS:
            parent,_,leaf=("inputs/"+n).rpartition("/");byfd[opened[parent]].append(leaf)
        with patch.object(N,"names",side_effect=lambda fd:sorted(byfd[fd])):
            N.census(opened,N.ASSETS)
            for dirname,leaf in [("tmp","unowned-pip-dir"),("inputs","requirements.lock.sync-prev"),("inputs","foreign")]:
                byfd[opened[dirname]].append(leaf)
                with self.subTest(leaf=leaf),self.assertRaisesRegex(ValueError,"UNKNOWN_OR_MISSING_NAMESPACE_HOLD"):N.census(opened,N.ASSETS)
                byfd[opened[dirname]].remove(leaf)

    def test_cleanup_does_not_unlink_changed_original(self):
        value=valid(files=True);name=next(reversed(N.ASSETS));row=value["files"][name].copy();row[1]+=1
        opened={n:i for i,n in enumerate(N.DIRS)}
        with patch.object(N,"census"),patch.object(N,"file_check"),patch.object(N,"dirs_current"),patch.object(N.os,"stat",return_value=info(row)),patch.object(N.os,"unlink",side_effect=AssertionError("NO_DELETE")),self.assertRaisesRegex(ValueError,"ORIGINAL_FILE_CHANGED_BEFORE_UNLINK"):
            N.cleanup(value,90,opened,{"removed_files":[],"removed_directories":[]})

    def test_observer_original_done_failure_exception_and_wrong_argv(self):
        with H.original_cli(H.pinned(H.CLI,H.CLI_SHA)) as cli:
            for code in [0,1,42]:
                done=cli.Done(code,b"original\x00out",b"original\xfferr");calls=[]
                def original(argv,**kwargs): calls.append((argv,kwargs));return done
                observer=H.AfterObserver(original,{("ssh","exact"):"requirements.lock"})
                argv=["ssh","exact"];kwargs={"timeout":120,"env":{"SAFE":"same-object"}}
                self.assertIs(observer(argv,**kwargs),done);self.assertIs(calls[0][0],argv)
                self.assertIs(calls[0][1]["env"],kwargs["env"]);self.assertEqual(len(calls),1)
                self.assertIs(observer.events[0][1],done)
                self.assertIs(observer(["ssh","other"],**kwargs),done);self.assertEqual(len(observer.events),1)
            failure=RuntimeError("original exception");calls=[]
            def fails(argv,**kwargs):calls.append(argv);raise failure
            observer=H.AfterObserver(fails,{("exact",):"requirements.lock"})
            try:observer(["exact"])
            except RuntimeError as actual:self.assertIs(actual,failure)
            else:self.fail("exception lost")
            self.assertEqual(len(calls),1);self.assertIs(observer.events[0][2],failure)
            try:observer(["other"])
            except RuntimeError as actual:self.assertIs(actual,failure)
            self.assertEqual(len(observer.events),1)

    def test_frozen_context_all_other_identities_held(self):
        with H.original_cli(H.pinned(H.CLI,H.CLI_SHA)) as cli:
            original=lambda argv,**kwargs:None
            ctx=cli.Context(R,R/".git",R/".git",R,"test",original,{},"Windows","sha1")
            observer=H.AfterObserver(original,{})
            current=replace(ctx,runner=observer)
            self.assertIs(ctx.runner,original);self.assertIs(current.runner,observer)
            for field in fields(ctx):
                if field.name != "runner":self.assertIs(getattr(ctx,field.name),getattr(current,field.name),field.name)

    def test_first_after_ids_cannot_be_freshly_adopted_or_duplicated(self):
        with H.original_cli(H.pinned(H.CLI,H.CLI_SHA)) as cli:
            fixture=valid(files=True);observer=H.AfterObserver(None,{})
            for name,row in fixture["files"].items():
                document={"format":"anyio.after-file.v1","source_head":N.HEAD,"name":name,"id":row,"sha256":N.ASSETS[name]["sha256"],"data_after":N.DATA_ID}
                observer.events.append((name,cli.Done(0,json.dumps(document).encode()),None))
            self.assertEqual(H.joined_envelope(N,valid(),observer),fixture)
            with self.assertRaisesRegex(ValueError,"ORIGINAL_FIRST_DEPLOY_ENVELOPE_REQUIRED"):H.joined_envelope(N,fixture,observer)
            observer.events[-1]=observer.events[0]
            with self.assertRaisesRegex(ValueError,"ORIGINAL_AFTER_FAILURE"):H.joined_envelope(N,valid(),observer)

    def test_manifest_exact_original_parser_and_windows_command_bound(self):
        after=raw("after_file_DRAFT.py").decode();candidate=H.manifest_candidate(N,after,valid())
        with H.original_cli(H.pinned(H.CLI,H.CLI_SHA)) as cli:
            parsed=cli.parse_manifest(candidate,R)
            self.assertEqual(parsed.refused,());self.assertEqual(len(parsed.entries),10)
            self.assertEqual(parsed.host,"trader@172.31.0.3");self.assertFalse(parsed.auto_deploy)
            for entry in parsed.entries:
                self.assertEqual(entry.after[:4],("python3","-I","-B","-c"))
                self.assertIsNone(entry.restart)
                argv=cli.ssh_argv(parsed,Path("C:/Users/NSDAA"),cli.quote_argv(entry.after),"C:/Windows/System32/OpenSSH/ssh.exe")
                import subprocess
                self.assertLess(len(subprocess.list2cmdline(argv)),30000)

    def test_root_release_refuses_wrong_action_binding_window(self):
        ack={"format":"root.anyio-native-maintenance-release.v1","action":"DEPLOY_TEN_INPUTS","source_head":N.HEAD,"one_attempt":True,"host":"trader@172.31.0.3:22","adapter_sha256":"a"*64,"binding_sha256":"b"*64,"native_window":"ROOT_EXCLUSIVE_NO_SI9_OPERATION_OVERLAP"}
        H.validate_ack(ack,"b"*64,"DEPLOY_TEN_INPUTS","a"*64)
        for key,bad in [("action","CLEANUP"),("one_attempt",False),("source_head","old"),("host","trader@172.31.0.2:22"),("binding_sha256","c"*64),("native_window","busy")]:
            wrong={**ack,key:bad}
            with self.subTest(key=key),self.assertRaises(ValueError):H.validate_ack(wrong,"b"*64,"DEPLOY_TEN_INPUTS","a"*64)

    def test_bounded_drain_keeps_exact_prefix_and_never_signals_or_reaps(self):
        process=SimpleNamespace(stdout=pipe(10),stderr=pipe(11))
        buffers={"stdout":bytearray(),"stderr":bytearray()}
        with patch.object(N,"LIMIT",4),patch.object(N.time,"monotonic",side_effect=[0,0,0]),patch.object(N.select,"select",return_value=([10],[],[])),patch.object(N.os,"read",return_value=b"abcdef"),patch.object(N.os,"killpg",side_effect=AssertionError("NO_SIGNAL"),create=True):
            self.assertEqual(N.drain_owned(process,12,600,buffers),(False,False))
        self.assertEqual(bytes(buffers["stdout"]),b"abcd");self.assertTrue(buffers["overflow"])

    def test_retire_requires_verified_original_unreaped_session(self):
        process=SimpleNamespace(pid=42,returncode=None)
        with patch.object(N.os,"killpg",side_effect=AssertionError("NO_SIGNAL"),create=True):
            for state in [{},{"session_verified":True,"pid":41,"pgid":41}]:
                with self.subTest(state=state),self.assertRaisesRegex(ValueError,"ORIGINAL_VERIFIED_SESSION_REQUIRED"):
                    N.retire_owned(process,12,{"stdout":bytearray(),"stderr":bytearray()},state)
        process.returncode=0;state={"session_verified":True,"pid":42,"pgid":42}
        with patch.object(N.os,"killpg",side_effect=AssertionError("NO_SIGNAL"),create=True),self.assertRaisesRegex(ValueError,"LEADER_REAPED_BEFORE_GROUP_RETIREMENT"):
            N.retire_owned(process,12,{},state)

    def test_owned_retire_signals_only_original_group_then_reaps(self):
        calls=[];process=SimpleNamespace(pid=42,returncode=None)
        def wait(timeout):self.assertEqual(timeout,0);calls.append("wait");process.returncode=-15;return -15
        process.wait=wait;state={"session_verified":True,"pid":42,"pgid":42}
        with patch.object(N,"process_members",side_effect=[[42],[],[],[]]),patch.object(N.os,"killpg",side_effect=lambda pid,sig:calls.append((pid,sig)),create=True),patch.object(N.select,"select",return_value=([12],[],[])):
            N.retire_owned(process,12,{},state)
        self.assertEqual(calls,[(42,N.signal.SIGTERM),"wait"]);self.assertTrue(state["reaped"]);self.assertTrue(state["group_empty"])

    def test_existing_runner_lock_open_is_nonblocking_and_never_created_or_written(self):
        value=valid();fds=[];calls=[];lockinfo=info(value["runner_lock_id"])
        runinfo=SimpleNamespace(st_dev=66304,st_ino=100,st_uid=1000,st_gid=1000,st_mode=stat.S_IFDIR|0o700)
        module=ModuleType("fcntl");module.LOCK_EX=2;module.LOCK_NB=4
        module.flock=lambda fd,flags:calls.append(("flock",fd,flags))
        def opened(name,flags,**kwargs):calls.append(("open",name,flags,kwargs));return 50 if name==".runner.lock" else 40
        with patch.dict(sys.modules,{"fcntl":module}),patch.object(N.os,"open",side_effect=opened),patch.object(N.os,"fstat",side_effect=lambda fd:lockinfo if fd==50 else runinfo),patch.object(N.os,"stat",side_effect=lambda name,**kw:lockinfo if name==".runner.lock" else runinfo),patch.object(N.os,"pread",return_value=b"",create=True):
            self.assertEqual(N.runner_lock(value,fds),50)
        lockcall=calls[1];self.assertEqual(lockcall[1],".runner.lock")
        self.assertTrue(lockcall[2]&N.os.O_NONBLOCK);self.assertTrue(lockcall[2]&N.os.O_NOFOLLOW)
        self.assertFalse(lockcall[2]&(N.os.O_CREAT|N.os.O_TRUNC|N.os.O_WRONLY|N.os.O_RDWR))
        self.assertEqual(calls[2],("flock",50,6));self.assertEqual(fds,[40,50])

    def _original_resolution_capture(self, *, pipes_eof, exit_code):
        # Model only the OS/filesystem boundaries. Keep original run, resolve_owned and
        # retire_owned so report status and cleanup admission follow the real helper path.
        joined=valid(files=True);calls=[]
        process=SimpleNamespace(pid=42,returncode=None)
        process.stdout=SimpleNamespace(fileno=lambda:10,close=lambda:calls.append(("close","stdout")))
        process.stderr=SimpleNamespace(fileno=lambda:11,close=lambda:calls.append(("close","stderr")))
        def wait(timeout):
            self.assertEqual(timeout,0);calls.append(("wait",timeout))
            process.returncode=exit_code
            return exit_code
        process.wait=wait
        def drain(actual,pidfd,seconds,buffers):
            self.assertIs(actual,process);self.assertEqual(pidfd,12)
            if not buffers["stdout"]:
                buffers["stdout"].extend(b"original stdout")
                buffers["stderr"].extend(b"original stderr")
            calls.append(("drain",seconds,pipes_eof))
            return pipes_eof,pipes_eof
        with ExitStack() as stack:
            for owner,name,kwargs in [
                (N,"header",{"return_value":{"model_only":True}}),
                (N,"open_dirs",{"return_value":(90,{n:100+i for i,n in enumerate(N.DIRS)})}),
                (N,"census",{}),
                (N,"file_check",{"side_effect":lambda value,opened,name:value["files"][name]}),
                (N,"runner_lock",{"return_value":13}),
                (N,"dirs_current",{}),
                (N.subprocess,"Popen",{"return_value":process}),
                (N.os,"pidfd_open",{"return_value":12,"create":True}),
                (N.os,"getpgid",{"return_value":42,"create":True}),
                (N.os,"getsid",{"return_value":42,"create":True}),
                (N,"process_members",{"return_value":[]}),
                (N.select,"select",{"return_value":([12],[],[])}),
                (N.os,"killpg",{"side_effect":AssertionError("NO_REAL_SIGNAL"),"create":True}),
                (N.os,"close",{"side_effect":lambda fd:calls.append(("close_fd",fd))}),
                (N,"drain_owned",{"side_effect":drain}),
            ]:
                stack.enter_context(patch.object(owner,name,**kwargs))
            report=N.run("resolve",json.dumps(joined))
        self.assertEqual(report["status"],"PARTIAL_HOLD")
        self.assertEqual(report["failure_word"],"ORIGINAL_RESOLUTION_FAILED")
        self.assertTrue(report["resolver"]["session_verified"])
        self.assertTrue(report["resolver"]["reaped"])
        self.assertTrue(report["resolver"]["group_empty"])
        self.assertEqual(report["resolver"]["exit"],exit_code)
        self.assertEqual(calls.count(("wait",0)),1)
        self.assertEqual(calls[-3:],[("close","stdout"),("close","stderr"),("close_fd",12)])
        for stream,payload in [("stdout",b"original stdout"),("stderr",b"original stderr")]:
            self.assertEqual(base64.b64decode(report["resolver"][stream+"_b64"]),payload)
            self.assertEqual(report["resolver"][stream+"_sha256"],sha(payload))
        return joined,report,calls

    def test_original_resolution_missing_eof_holds_and_refuses_cleanup(self):
        joined,report,calls=self._original_resolution_capture(pipes_eof=False,exit_code=0)
        self.assertEqual([c for c in calls if c[0]=="drain"],[("drain",600,False),("drain",5,False)])
        self.assertTrue(report["resolver"]["retirement_attempted"])
        with self.assertRaisesRegex(ValueError,"OWN_RESOLVER_PIPE_EOF_REQUIRED"):
            H.validate_cleanup_capture(N,joined,json.dumps(report).encode())
        self.assertIs(report["resolver"]["pipes_eof"],False)

    def test_cleanup_requires_archived_original_resolver_reaped_and_exact_bytes(self):
        joined,report,calls=self._original_resolution_capture(pipes_eof=True,exit_code=1)
        self.assertEqual([c for c in calls if c[0]=="drain"],[("drain",600,True)])
        self.assertIs(report["resolver"]["pipes_eof"],True)
        encoded=json.dumps(report).encode();self.assertEqual(H.validate_cleanup_capture(N,joined,encoded),sha(encoded))
        # Fully drained failed resolution may be cleaned; it is never promoted to success.
        self.assertEqual(report["status"],"PARTIAL_HOLD")
        for key,bad in [("reaped",False),("group_empty",False),("pid",41),("stdout_sha256","f"*64),
                        ("pipes_eof",False),("pipes_eof",None),("pipes_eof",1)]:
            wrong=copy.deepcopy(report);wrong["resolver"][key]=bad
            with self.subTest(key=key,bad=bad),self.assertRaises(ValueError):H.validate_cleanup_capture(N,joined,json.dumps(wrong).encode())
        wrong=copy.deepcopy(report);del wrong["resolver"]["pipes_eof"]
        with self.assertRaisesRegex(ValueError,"OWN_RESOLVER_PIPE_EOF_REQUIRED"):
            H.validate_cleanup_capture(N,joined,json.dumps(wrong).encode())
        wrong=copy.deepcopy(report);wrong["files"]["requirements.lock"][1]+=1
        with self.assertRaisesRegex(ValueError,"ORIGINAL_RESOLVER_FILE_JOIN_REQUIRED"):H.validate_cleanup_capture(N,joined,json.dumps(wrong).encode())

if __name__ == "__main__":
    selected=sys.argv[1:]
    assert not selected or len(selected)==len(set(selected)) and all(n.startswith("test_") and n in Checks.__dict__ for n in selected)
    suite=unittest.TestSuite(Checks(n) for n in selected) if selected else unittest.defaultTestLoader.loadTestsFromTestCase(Checks)
    stream=io.StringIO();result=unittest.TextTestRunner(stream=stream,verbosity=2).run(suite)
    output=stream.getvalue();print(output)
    proof={"format":"anyio.transport-local-controls.v1","status":"PASS_PREPARATION_ONLY" if result.wasSuccessful() else "FAIL_PREPARATION_ONLY",
           "tests_run":result.testsRun,"failures":len(result.failures),"errors":len(result.errors),
           "native_sha256":sha(raw("native_maintenance_DRAFT.py")),"after_sha256":sha(raw("after_file_DRAFT.py")),"host_sha256":sha(raw("transport_host_DRAFT.py")),
           "checker_sha256":sha(Path(__file__).read_bytes()),
           "selected":selected,
           "scope":"Local stdlib/model/refusal controls only; no actual remote/native/runtime acceptance, no real subprocess/signal.","remote_operations":0}
    stamp=("LOCAL_CONTROLS_REPAIRED" if selected else "LOCAL_CONTROLS") if result.wasSuccessful() else "LOCAL_CONTROLS_FAILED"
    log_path=OUTPUT/(stamp+".log")
    with log_path.open("x",encoding="utf-8",newline="") as target:target.write(output)
    stored_log=log_path.read_bytes()
    assert stored_log==output.encode("utf-8"), "EXACT_PERSISTED_LOG_BYTES_REQUIRED"
    proof["log_sha256"]=sha(stored_log)
    with (OUTPUT/(stamp+".json")).open("x",encoding="utf-8") as target:json.dump(proof,target,indent=2)
    raise SystemExit(0 if result.wasSuccessful() else 1)
