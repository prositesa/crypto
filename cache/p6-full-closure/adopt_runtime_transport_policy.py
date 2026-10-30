from pathlib import Path
import ast
import hashlib
import json
import subprocess
import tomllib

root=Path("C:/Users/NSDAA/CRYPTO")
repo=root/".claude/worktrees/wf_9d669769-6a3-9"
evidence=root/".cache/p6-full-closure/runtime-transport-policy-v1"
expected={
"deploy/router/brain_runtime_policy.py":"c28af2b0e0f974795c5618a970e28fdc495af64e0c8561b790926614e8cf6774",
"deploy/router/supervisor_image.py":"11d6625f01bfea1435bea6b82055d4c8bf74ca38f7271d5b2d4609e9e715b54c",
"tests/unit/deploy/test_brain_runtime_policy.py":"07ccdb4f3bdda8d081d66d647452e9be02cbb08a5e3b2b8a43abc415f3fee6dc",
"src/trader_safebox/attestd/transport_policy.py":"6569689054621ee8e5e4731a2253fb6b287de89645b69295f2763c17338a8d15",
"tests/safebox/attestd/test_transport_policy.py":"ce8803a8c824f1772a81b38b20e2bd83b15d2768bbd8dc9d55dddabcfca0072a",
}
for name,pin in expected.items():
    raw=(repo/name).read_bytes()
    assert b"\r\n" not in raw and hashlib.sha256(raw).hexdigest()==pin,name

manifest=repo/"src/trader_safebox/data/MANIFEST.toml"
old_manifest=manifest.read_text(encoding="utf-8")
new_manifest=old_manifest
for name in ("src/trader_safebox/attestd/transport_policy.py","tests/safebox/attestd/test_transport_policy.py"):
    assert f'path = "{name}"' not in new_manifest
    new_manifest+=f'\n[[file]]\npath = "{name}"\nkind = "FILE"\nsha256 = "{expected[name]}"\n'
before=tomllib.loads(old_manifest)
after=tomllib.loads(new_manifest)
assert after["file"][:-2]==before["file"]
assert {k:v for k,v in after.items() if k!="file"}=={k:v for k,v in before.items() if k!="file"}
manifest.write_text(new_manifest,encoding="utf-8",newline="\n")

docker=repo/"deploy/router/Dockerfile"
old_docker=docker.read_text(encoding="utf-8")
assert old_docker.count("COPY --chmod=0644 brain_startup.py /usr/local/lib/trader-vps/")==1
docker.write_text(old_docker.replace("COPY --chmod=0644 brain_startup.py /usr/local/lib/trader-vps/","COPY --chmod=0644 brain_startup.py brain_runtime_policy.py /usr/local/lib/trader-vps/"),encoding="utf-8",newline="\n")
ignore=repo/"deploy/router/.dockerignore"
old_ignore=ignore.read_text(encoding="utf-8")
assert "!brain_runtime_policy.py" not in old_ignore
ignore.write_text(old_ignore.replace("!brain_startup.py\n","!brain_startup.py\n!brain_runtime_policy.py\n",1),encoding="utf-8",newline="\n")

tool=repo/"scripts/deploy/build_image_context.py"
old_tool=tool.read_text(encoding="utf-8")
assert old_tool.count('    "brain_root_policy.py",\n')==1
new_tool=old_tool.replace('    "brain_root_policy.py",\n','    "brain_root_policy.py",\n    "brain_runtime_policy.py",\n',1)
old_nodes=ast.parse(old_tool).body
new_nodes=ast.parse(new_tool).body
assert len(old_nodes)==len(new_nodes)
for a,b in zip(old_nodes,new_nodes,strict=True):
    if isinstance(a,ast.AnnAssign) and isinstance(a.target,ast.Name) and a.target.id=="ROUTER_FILES":
        assert ast.literal_eval(b.value)==tuple(sorted((*ast.literal_eval(a.value),"brain_runtime_policy.py")))
    else:
        assert ast.dump(a,include_attributes=False)==ast.dump(b,include_attributes=False)
tool.write_text(new_tool,encoding="utf-8",newline="\n")

test=repo/"tests/unit/deploy/test_entrypoint_static.py"
old_test=test.read_text(encoding="utf-8")
assert old_test.count('        "brain_startup.py",\n')==1
new_test=old_test.replace('        "brain_startup.py",\n','        "brain_startup.py",\n        "brain_runtime_policy.py",\n',1)
for a,b in zip(ast.parse(old_test).body,ast.parse(new_test).body,strict=True):
    if isinstance(a,ast.FunctionDef) and a.name=="test_image_identities_groups_directory_modes_and_closed_build_context":
        continue
    assert ast.dump(a,include_attributes=False)==ast.dump(b,include_attributes=False)
test.write_text(new_test,encoding="utf-8",newline="\n")

readme=repo/"deploy/router/README.md"
text=readme.read_text(encoding="utf-8")
marker="## IMAGE transport policy (implementation waits)"
assert marker not in text
text+="""
## IMAGE transport policy (implementation waits)

The root IMAGE publishes `brain.runtime-policy.v1` at the fixed
`/run/brain/runtime-policy.json` before the attestd listener or children start.
It is root:root 0444, single-link, under root:root 0711. SSH-only HELD startup
does not publish it. Existing different or unsafe DATA is refused and preserved.
The runner receives its five required flags from the same immutable policy;
the VERSION wrapper forwards its three explicit budgets. SafeBox reads only the
fixed protected file and projects its two attestd budgets, without importing
IMAGE code or accepting a path, environment value or RPC policy.

These are ROOT engineering implementation choices, not new user decisions:
core frame 5000ms (existing source value), whole attest exchange 300000ms,
cancel wait 30000ms, control queue 32, startup observation age 300000ms,
attestd frame 5000ms, helper cleanup wait 120000ms, VERSION result 10000ms,
VERSION handoff frame 5000ms and VERSION cleanup wait 120000ms. Wait expiry
does not certify completed cleanup; missing real evidence stays HELD.

HUMAN call counts, model selection, cadence, C9 role limits, UID/sandbox policy
and sign-in TTL are unchanged. The local 600s plan versus current CALL path
ceiling of 300s remains explicit unqualified scope debt. Policy DATA alone
supplies no charter, account binding, attestation ACK or READY. Actual model
selection/helper readiness and RuntimeInputs composition remain required.
"""
readme.write_text(text,encoding="utf-8",newline="\n")

checks=[]
for args in (("check","--no-cache"),("format","--check")):
    command=[str(root/".venv/Scripts/python.exe"),"-m","ruff",*args,tool.relative_to(repo).as_posix(),test.relative_to(repo).as_posix()]
    done=subprocess.run(command,cwd=repo,text=True,encoding="utf-8",capture_output=True,check=False)
    checks.append({"argv":command,"exit":done.returncode,"stdout":done.stdout,"stderr":done.stderr})
    (evidence/"root-glue-static.json").write_text(json.dumps(checks,indent=2)+"\n",encoding="utf-8",newline="\n")
    if done.returncode:
        print(done.stdout,done.stderr)
        raise SystemExit(done.returncode)

link_result=json.loads((root/".cache/p6-full-closure/core-link-idle-v1/native-repair/P6-CORE-LINK-IDLE-REPAIR-fc8-v2-result.json").read_text(encoding="utf-8"))
assert link_result["qualified"] and link_result["summary"]["steps"]["pytest-B"]["report"]["outcomes"]=={"passed":8}
wheel=json.loads((root/".cache/p6-full-closure/program-wheel-v1/result.json").read_text(encoding="utf-8"))
handoff=repo/"docs/HANDOFF.md"
lines=handoff.read_text(encoding="utf-8").splitlines()
ix=next(i for i,line in enumerate(lines) if line.startswith("- **P6 integrated startup CURRENT CLAIM"))
lines[ix]+=" IR08actualrepairFIRSTB8PASS0other/fc826/1891/ZIPd096/sourcef75/test36ba/raw404ccf1fa11033c9ac91d5f2e4d7fc5e7762c4f812c960c9f7c1434fa9e5560a, source/ZIP/image/Pythonheld; original1FAILadf9andhostONLYunsupported[id]preflightpreserved (normalized5functionsexhaustSAME8literalcaseunion/no product/testchange/noLinuxonhosterror). SamebatchreviewIR08dispositionpending. Actualpureprogramwheelfc82687f4f607/fullRECORD+all4SQL89630bytes+24harness+521source/typedpass, noinstall/ARM/runtime; order-onlyRequiresPythonwitnessfailurepreservedthenSAMEwheelqualifiedbyexactspecifiertermset(no rebuild/waiver). NewSBpolicy1source+1testchangesfuturepayload, oldwheelboundedonly."
lines[ix]+=" ADOPTEDtransportpolicy5 exactImagec28af2b0/supervisor11d6625f/test07cc +SB65696890/testce8803a8; workerstrictstaticGREEN/sourceprovenanceheld. Actual5runnerargs/rootDATApublishbeforelistenerchildren/VERSION3wrapper+fixedprotectedO_PATHSBloadtwo budgets implemented; oldimage-testwholebytesheld, noRuntimeInputsactivation/fakeports. ROOTMFONLY2FILErows/alloldrows+pins+lockunchanged; DockerCOPYnewmodule/closedallowlist16routerfiles+oneexpectedallowentry/READMEengineeringchoices, toolallotherASTexact. NativeauthoredImage35+oldaffected1, SB133 +ROOTImage12in6cases +SB21UNRUN, plusaffectedcontext68/newMF/import/scopechecksNEXT. Actualnew22fileARMcontextneedsnewsourcequalificationafterthiscopiedmodulechange; no old21artifactaslatestclaim."
first=next(i for i,line in enumerate(lines) if line.startswith("- 2026-10-30:"))
lines[first]="- 2026-10-30: نجح إصلاح خمول الاتصال في٨فحوص. حُفظ منتج سياسة التشغيل وقارئSafeBoxوالتغليف المحدد؛ فحوص المصدر ناجحة، والفحص التشغيلي لشواهدهما الجديدة هو التالي. مخرجات الحزمة الحالية مؤهلة للتغليف فقط؛ المرحلة كاملة وقبولARMوالنشر مفتوحة."
ix=next(i for i,line in enumerate(lines) if line.startswith("| P6 Core link idle and frame deadline semantics |"))
lines[ix]="| P6 Core link idle and frame deadline semantics | ROOT01a187fc / win-naji; integratedPR48 | IR08baseline1FAILadf92c09 ->sourcef75/test36baheld ->actualB8PASS404ccf1f/fc826/1891/ZIPd096; aggregateEOFpartial/cancel/lengthpreserved/connectouterASTheld. Host[id]preflightneverlaunchedLinux, exact5functionsSAME8caseunionqualified. SAMEreviewpending, actualUID1001silentHELLOUNRUN; no timeout/wire/budgetinflation. |"
ix=next(i for i,line in enumerate(lines) if line.startswith("| P6 IMAGE transport policy and trusted startup budgets |"))
lines[ix]="| P6 IMAGE transport policy and trusted startup budgets | ROOT01a187fc / win-naji; integratedPR48 | Source5 exactImagec28/supervisor11d6/test07cc/SB6569/testce88 strictstaticGREEN. Actual5runnerflags/rootprotectedDATA/VERSIONwrapper+SBfixedO_PATHtwo-budgetreader; noports/READY/HUMAN/C9change. MF2FILEonly/oldpinsheld, DockerCOPYnewmodule/routerallowlist16+closedtestupdated. NativeImage35+old1/SB133/ROOTImage12+SB21+affectedcontext/MF/import/scopeUNRUNnext; local600/current300gapOPEN. |"
ix=next(i for i,line in enumerate(lines) if line.startswith("| P6 program wheel packaging input qualification |"))
lines[ix]="| P6 program wheel packaging input qualification | ROOT01a187fc / win-naji; CACHEqualifiedfc826 | ActualOFFLINEwheel87f4f607/540members/fullRECORD+4SQL89630bytes+24harness+521requiredsourcepy/typed/source1891held, resultdf82955f; noinstall/runtime/ARM. RequiresPythonorder-onlywitnessfailurepreserved/exacttermsetSAMEwheelqualified/no rebuild/relaxation. CurrentnewSB2requirespayloadrefresh; programrelease/target/phaseOPEN. |"
handoff.write_text("\n".join(lines)+"\n",encoding="utf-8",newline="\n")

glue=[manifest,docker,ignore,tool,test,readme]
(evidence/"root-adoption.json").write_text(json.dumps({"worker_source":expected,"root_glue_sha256":{p.relative_to(repo).as_posix():hashlib.sha256(p.read_bytes()).hexdigest() for p in glue},"old_manifest_rows_pins_locks_exact":True,"new_manifest_FILE_only":2,"router_allowlist":16,"root_other_context_tool_AST_exact":True,"native_status":"UNRUN","new_context_status":"UNRUN","image_build_status":"UNRUN","link_repair_actual8qualified":True,"program_wheel_fc826_bounded_metadata_only":True},indent=2)+"\n",encoding="utf-8",newline="\n")
for argv in (["git","add",*expected,*[p.relative_to(repo).as_posix() for p in glue],"docs/HANDOFF.md"],["git","commit","-m","feat(p6): wire trusted IMAGE transport policy and SafeBox startup budgets"],["git","push","origin","claude/p6-attestd-runkinds"]):
    subprocess.run(argv,cwd=repo,check=True)
