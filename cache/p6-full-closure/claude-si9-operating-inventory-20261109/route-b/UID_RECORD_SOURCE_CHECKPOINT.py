from pathlib import Path

w = Path("C:/Users/NSDAA/CRYPTO/.claude/worktrees/wf_b4e3c3ee-52a-1")
p = w / "docs/HANDOFF.md"
lines = p.read_text(encoding="utf-8").splitlines()
prefix = "ANSWER 2026-11-10 UID/uid_peer_causal_repair /win-naji: EXPLICIT RouteB SOURCE WIP successor"
hits = [i for i, line in enumerate(lines) if line.startswith(prefix)]
assert len(hits) == 1
lines[hits[0]] = "ANSWER 2026-11-10 UID/uid_peer_causal_repair /win-naji: EXPLICIT RouteB SOURCE WIP successor of74fd/ea52/fb91, notREADY. Trackedstatic4GREEN; newparser/Q3 DATA29/FakeOs3zeroeffect+healthy/report3/hashmutant3/jobguard6 HOST only. Measured affectedoldDATA diagnostic6 repaired with EXACT stronger RootACK/stagedKIT causes (payloads/RED assertions held), and exact6newlaptop roles in nativeclosedcensus; affectedoriginalDATA functions/mutants nowreturnwithoutfailures. Child6/file-replacement UNRUN. NativeAST0f9fc394/135held. Source/alloldinverse freeze pending currentcheckpoint. Cache-driver actualoriginalreportgrammar/judges implemented; next pureHOST two-pass DATA qualification uses this OWN cleanW temporarily DETACHED at SAME exactcommit then reattaches unchanged branch, no newW/branch/memory/identity monkeypatch. Root/fb91receiptWs untouched. Driverfullqualification/finalpacket/integratedreview/nativeRoot/release OPEN. E11KITf2d1306/39905e97 finalrebind onlyafterimmutableSource; no native/image/gate/router/useract or whole-containerexit claim. Historical actualREDs/oldproofs retained."
rows = [i for i, line in enumerate(lines) if line.startswith("| P6 SI9 authenticated initialization and recovery |")]
assert len(rows) == 1
lines[rows[0]] = "| P6 SI9 authenticated initialization and recovery | Root coordinator; UID/uid_peer_causal_repair RouteB source-driver /win-naji; E11 KIT /Recon review | EXPLICIT SourceWIP: static4GREEN; parser/Q3 DATA29/FakeOs3/healthy/report3/hashmutant3/jobguard6 HOST only, affectedoldDATA exact-oracle fixes returned. Child6/file-replacement UNRUN. Next actualsame-commit detached HOSTdriverDATA check then SAMEbranch; Root/frozen receiptWs untouched. Driverqualification/finalreview/nativeRoot/release OPEN; no READY/replay. |"
p.write_text("\n".join(lines) + "\n", encoding="utf-8")
