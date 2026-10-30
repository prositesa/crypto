from pathlib import Path
import subprocess

root=Path("C:/Users/NSDAA/CRYPTO")
repo=root/".claude/worktrees/wf_9d669769-6a3-9"
path=repo/"docs/HANDOFF.md"
lines=path.read_text(encoding="utf-8").splitlines()
ix=next(i for i,line in enumerate(lines) if line.startswith("- **P6 integrated startup CURRENT CLAIM"))
lines[ix]+=" BEFOREWORK signedownerCACHE-ONLYprogram-wheel-v1qualificationscope: buildactualpurePythonprojectwheelOFFLINEfromNEWcleanverifiedZIPfc826/1891/d096daed (notactiveworkingtree), usingexistingpinnedbuildtools/no-index/no-isolation/nodeps; no install/runtime/ARMexecution/provider/credentialaccess. VerifyactualwheelRECORD/metadata/py3-none-anycompatibilityusingexistingL10TargetARM+inspect_wheel, andexactallcommittedstoremigrationsSQLbytehashes+requiredharnessmodules; no schema/version/range guesses. Sourcefilesbeforeafterheld, generatedbuildoutputsseparateexplicit, onlycacheartifactsofexistingcanonicalproject. Ifmissingbuildtools reportlockedtoolgapwithoutfloatingdownload. ROOTretainscode/Git/gates/release; actualwheelDATA doesnotqualifyLinux runtime/C1/ARM/phase. FuturepolicySB2newsourcewillneedchangedinputwheelrefresh, notretroactiveacceptance."
row="| P6 program wheel packaging input qualification | ROOT01a187fc / win-naji; signedownerCACHE-only | CLAIMactualofflinepurePythonwheelDATAfromcleanfc826snapshot; inspectRECORD/actualpackageSQLbytes/harnessclosure/TargetARMmetadata, noinstall/emulation/runtime/schema-rangeguess/productionacceptance. Existingbuildtoolsonly, sourceheld/cacheinsidecanonicalCRYPTO. Programrelease/target/fullphaseOPEN. |"
assert not any(line.startswith("| P6 program wheel packaging input qualification |") for line in lines)
ix=next(i for i,line in enumerate(lines) if line.startswith("| P6 IMAGE transport policy and trusted startup budgets |"))
lines.insert(ix+1,row)
path.write_text("\n".join(lines)+"\n",encoding="utf-8",newline="\n")
for argv in (["git","add","docs/HANDOFF.md"],["git","commit","-m","docs(p6): claim actual program wheel packaging qualification"],["git","push","origin","claude/p6-attestd-runkinds"]):
    subprocess.run(argv,cwd=repo,check=True)
