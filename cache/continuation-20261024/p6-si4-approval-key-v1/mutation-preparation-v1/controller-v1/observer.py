"""Observe only public phase/type/source identity. No args, locals or payload logging."""

from pathlib import Path

import hashlib,json,os,sys,traceback

import pytest

sys.dont_write_bytecode=True

STATE={"collected":[],"node_origins":{},"phases":[]};TRIAL=None;COMMON=None;OUT=None



def pytest_addoption(parser):

 parser.addoption("--si5-trial");parser.addoption("--si5-trial-sha")

def pytest_configure(config):

 global TRIAL,COMMON,OUT

 path=Path(config.getoption("si5_trial"));data=path.read_bytes()

 if hashlib.sha256(data).hexdigest()!=config.getoption("si5_trial_sha"):raise ValueError("exact trial input differs")

 TRIAL=json.loads(data.decode("utf-8"));OUT=path.parent/"observation.json";control=Path("/si5-control");common=control/"common.py"

 if common.is_symlink()or not common.is_file()or hashlib.sha256(common.read_bytes()).hexdigest()!="4714ecac9edf167b3f70d4b92a44d2a462a3d50f95ce2546a5c965a3426e3d59":raise ValueError("helper pin differs before import")

 import importlib.util

 spec=importlib.util.spec_from_file_location("si5_mutation_common",common);COMMON=importlib.util.module_from_spec(spec);sys.modules[spec.name]=COMMON;spec.loader.exec_module(COMMON)

 COMMON.controls(control,TRIAL["controls"]);COMMON.regular(Path("/si5-release.json"));COMMON.require(COMMON.sha(Path("/si5-release.json").read_bytes())==TRIAL["release_sha256"],"exact release bytes differ")

 COMMON.require(os.getresuid()==os.getresgid()==(1000,1000,1000)and os.getgroups()==[],"actual pytest worker must have permanently dropped IDs/groups")

 STATE["actual_worker_uid_gid_groups"]={"uid":os.getresuid(),"gid":os.getresgid(),"groups":os.getgroups()}



def identity():

 c=COMMON;t=TRIAL;control=Path("/si5-control");policy=c.load(control/"policy.json");m,dirs=c.archive_identity(Path("/si5-archive"),policy);c.controls(control,t["controls"])

 c.require(c.sha(Path("/si5-release.json").read_bytes())==t["release_sha256"],"release changed")

 for name in policy["consumed_SOURCE_controls"]:c.target(Path("/src"),name,m["files"][name])

 if t["item"]:c.target(Path("/src"),t["item"]["path"],t["item"]["payload_sha256"])

 actual,actualdirs=c.inventory(Path("/work"),t["pruned"]);c.require(actual==t["expected_files"]and actualdirs==dirs,"all actual WORK files/types/directories differ")

 return m,dirs



def pytest_sessionstart(session):

 del session

 identity();STATE["WORK_before_collection_exact"]=True



def pytest_collection_finish(session):

 work=Path("/work").resolve();root=Path(session.config.rootpath).resolve();ini=Path(session.config.inipath).resolve()

 STATE["pytest_root"]=root.relative_to(work).as_posix();STATE["pytest_config"]={"path":ini.relative_to(work).as_posix(),"sha256":COMMON.sha(ini.read_bytes())}

 STATE["collected"]=[item.nodeid for item in session.items]

 for item in session.items:

  path=Path(item.path).resolve();COMMON.require(item.nodeid not in STATE["node_origins"],"duplicate collected node")

  STATE["node_origins"][item.nodeid]={"path":path.relative_to(work).as_posix(),"sha256":COMMON.sha(path.read_bytes())}



@pytest.hookimpl(hookwrapper=True)

def pytest_runtest_makereport(item,call):

 outcome=yield;report=outcome.get_result();exc=call.excinfo.value if call.excinfo is not None else None

 predicate="AssertionError"if type(exc)is AssertionError else("Failed: DID NOT RAISE"if isinstance(exc,pytest.fail.Exception)and str(exc).startswith("DID NOT RAISE")else None)

 frames=[]

 if call.excinfo is not None:

  for entry in call.excinfo.traceback:

   path=Path(str(entry.path)).resolve()

   if path.is_relative_to(Path("/work")):

    relative=path.relative_to(Path("/work")).as_posix()

    if relative.startswith(("tests/","src/")):frames.append({"path":relative,"function":entry.name,"line":entry.lineno+1,"sha256":COMMON.sha(path.read_bytes())})

 STATE["phases"].append({"id":item.nodeid,"phase":report.when,"outcome":report.outcome,"predicate":predicate,"exception_type":type(exc).__name__ if exc is not None else None,"exception_fqcn":type(exc).__module__+"."+type(exc).__qualname__ if exc is not None else None,"project_frames":frames})



def pytest_sessionfinish(session,exitstatus):

 del session

 if COMMON is None or TRIAL is None:return

 error=None

 try:

  identity();STATE["WORK_expected_before_and_after_tests"]=STATE.get("WORK_before_collection_exact",False);STATE["source_ZIP_controls_release_exact"]=True

 except BaseException as e:error=e;STATE["identity_error_type"]=type(e).__name__

 finally:

  try:

   c=COMMON;policy=c.load(Path("/si5-control/policy.json"));m,dirs=c.archive_identity(Path("/si5-archive"),policy)

   if TRIAL["item"]:

    import zipfile

    name=TRIAL["item"]["path"]

    with zipfile.ZipFile("/si5-archive/source.zip")as z:original=z.read(name)

    c.require(c.sha(original)==m["files"][name],"original restore bytes differ");target=Path("/work")/name;c.regular(target);target.write_bytes(original)

   actual,actualdirs=c.inventory(Path("/work"),TRIAL["pruned"]);c.require(actual==m["files"]and actualdirs==dirs,"native WORK final pristine restore differs")

   STATE["WORK_final_pristine_restored"]=True;c.controls(Path("/si5-control"),TRIAL["controls"]);c.require(c.sha(Path("/si5-release.json").read_bytes())==TRIAL["release_sha256"],"release final drift")

  except BaseException as e:

   error=e;STATE["restore_error_type"]=type(e).__name__

  STATE["exit_status"]=int(exitstatus);COMMON.write(OUT,STATE)

 if error is not None:raise error

