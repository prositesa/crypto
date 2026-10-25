from pathlib import Path
import hashlib,json,subprocess
root=Path(r"C:/Users/NSDAA/CRYPTO");linux=Path(r"C:/Users/NSDAA/.codex/worktrees/linux-runtime-reconciliation/CRYPTO");p5=root/".claude/worktrees/codex-p5-e1-vocabulary"
base=root/".cache/continuation-20261024/linux-runtime-reconciliation/l6-924-followup-claim"
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
security="docs/SECURITY.md";extended={"docs/GLOSSARY.md":[381,401,1113,1161],security:[251]}
record={"status":"CLAIM_EXTENDED_SOURCE_AFTER_SYNC","base_claim_sha256":"c7ca2a7a3721e7991a4cd432659eebe2ad0a7af7b8da8bf8b4a9fe5d4006a604","owner":"ROOT","new_path":security,"preimage_sha256":sha(linux/security),"target_marker_lines":extended,"scope":"Remove only five PR17 Historicalplatform markers misclassifying statistical/timewindows asWindowsOS; rest text/numbers/authority/ban/auth rules unchanged, no reinstatement of independently superseded rules.","total_paths":6,"ROOT_paths":5,"handoff_paper_path":1}
p=base/"scope-extension.json";assert not p.exists();p.write_text(json.dumps(record,indent=2)+"\n",encoding="utf-8")
updates=[]
for number,t in enumerate((linux,root,p5)):
    p=t/"docs/HANDOFF.md";raw=p.read_bytes();text=raw.decode("utf-8");(base/(str(number)+".HANDOFF.before-extension.md")).write_bytes(raw)
    text=text.replace("- **924 follow-up exact5 paths CLAIMED:**","- **924 follow-up exact6 paths CLAIMED:**")
    text=text.replace("  ROOT owns SBfixture/vectorUTF8/GLownercell/commandsCLIPBOARD_NOTE; handoff owns only","  ROOT owns SBfixture/vectorUTF8/GLOSSARY+SECURITYmarkers/commandsCLIPBOARD_NOTE; handoff owns only")
    text=text.replace("  test_paper_engine_end_to_end.py failure-only originalassert diagnostic. Source AFTERsync.","  test_paper_engine_end_to_end.py failure-only originalassert diagnostic. Source AFTERsync.\n  Follow-up scope-extension.json adds SECURITY and exactly5misclassifiedtimewindows marker\n  removals (GL381/401/1113/1161, SECURITY251), preserving all following text/numbers/authority.\n  Other genuine platform-history markers stay; this does not reinstate separately superseded rules.")
    text=text.replace("sixdeterministic","sixdeterministic")
    text=text.replace("| CLAIMED exact4 SBfixture/vectorUTF8/GLOSSARYowner/commandsCLIPBOARD_NOTE", "| CLAIMED exact5 SBfixture/vectorUTF8/GLOSSARY+SECURITYfalsemarkers/commandsCLIPBOARD_NOTE")
    assert p.read_bytes()==raw;p.write_text(text,encoding="utf-8",newline="\n")
    for args in [("diff","--check","--","docs/HANDOFF.md"),("add","--","docs/HANDOFF.md"),("commit","-m","docs: bound false platform-marker repair to five time-window passages")]:
        subprocess.run(["git","-c","core.fsmonitor=false",*args],cwd=t,check=True)
    branch=subprocess.check_output(["git","branch","--show-current"],cwd=t,text=True).strip();head=subprocess.check_output(["git","rev-parse","HEAD"],cwd=t,text=True).strip();updates.append({"branch":branch,"head":head})
    subprocess.run(["git","-c","core.fsmonitor=false","push","origin",branch],cwd=t,check=True)
(base/"extension-commits.json").write_text(json.dumps({"updates":updates,"extension_sha256":sha(base/"scope-extension.json")},indent=2)+"\n",encoding="utf-8")
print(json.dumps({"updates":updates,"extension_sha256":sha(base/"scope-extension.json"),**record}),flush=True)