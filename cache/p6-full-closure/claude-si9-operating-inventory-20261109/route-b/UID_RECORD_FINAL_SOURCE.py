from pathlib import Path

w = Path("C:/Users/NSDAA/CRYPTO/.claude/worktrees/wf_b4e3c3ee-52a-1")
p = w / "docs/HANDOFF.md"
lines = p.read_text(encoding="utf-8").splitlines()
prefix = "ANSWER 2026-11-10 UID/uid_peer_causal_repair /win-naji: EXPLICIT RouteB SOURCE WIP successor"
hits = [i for i, line in enumerate(lines) if line.startswith(prefix)]
assert len(hits) == 1
lines[hits[0]] = "ANSWER 2026-11-10 UID/uid_peer_causal_repair /win-naji: FINAL RouteB SOURCE freeze6377513f9cfb01ed9f6e9f0861bfb78b6c4af045/tree83b251b4 (pushed), source-only notREADY. Packet B/route-b/UID_ROUTE_B_FINAL_SOURCE_PACKET.json SHA93d30d18; immutable Gitblob archive UID_FROZEN_6377513f9 (NOTcheckout) +fulltrackedmanifest; tablesf2ddf439/final14/stage1only01/probe0d9974cd. Static4GREEN/nativeAST0f9fc394/135; all545oldnodes present506exact39declaredchanges. Parser/Q3 DATA29/FakeOs3zeroeffect+healthy/report3/hashmutant3/jobguard6 HOST only, affectedoldDATA payloads+exactstronger causal findings held. Actualclean Source637 authorW temporarily DETACHED for realdriver identity and two-pass modeledDATA GREEN/9actualmutants refused/nonGREEN, then SAMEbranch reattached unchanged/clean; Root accepts chronology, no separatecopy claimed/identitymonkeypatch. Child6/file1 UNRUN. Driver standalone repository-wideRuff17script-policy findings onignoredartifact retained/notclaimedGREEN. Root/Recon sent immutable source+driver packet for SAMEintegratedreview; E11 alone rebinds actualKIT. Source authorW now HELD/no moreSourceedits untilRootdisposition; this nextcarrier isHF/docs-only. Oldfailures/oldexpectations/proofs/pendingfb91receipts preserved; no native/PG/image/router/useract/protectedwindow/whole-containerexit claim. Officialgates/actualRootACK/finalKIT/cleanup and fullP6 remainOPEN."
rows = [i for i, line in enumerate(lines) if line.startswith("| P6 SI9 authenticated initialization and recovery |")]
assert len(rows) == 1
lines[rows[0]] = "| P6 SI9 authenticated initialization and recovery | Root coordinator; UID/uid_peer_causal_repair RouteB source-driver /win-naji; E11 KIT /Recon review | SOURCE637frozen packet93d30d18/tablesf2ddf439, static4GREEN; realidentity two-pass driver modeledDATA+9mutants, no native. Source545old506exact39declaredchanges; child6/file1UNRUN. Source-held; E11exactKITrebind/ReconSAMEreview/Rootgates+ACK+cleanup remainOPEN. Driver ignoredartifact script-policy17Ruff findings retained. No READY/replay/window. |"
summary = [i for i, line in enumerate(lines) if line.startswith("- استُلم RouteB من تسليم كلاودي الكامل؛")]
assert len(summary) == 1
lines[summary[0]] = "- سُلّمت حزمة مصدر RouteB الثابتة ونجحت فحوصه الساكنة؛ نجح المنفذ بمرحلتيه على بيانات نموذجية ورفض تسع طفرات مع تحقق هوية المصدر. المراجعة واعتماد KIT والفحص الفعلي ودين التنظيف باقية؛ لا نجاح فعلي أو قبول مرحلة ولا إجراء على الراوتر."
p.write_text("\n".join(lines) + "\n", encoding="utf-8")
