"""Preserve the real whole-pre-gate refusal and commit only its measured static repairs."""
from pathlib import Path
import subprocess

root=Path(__file__).resolve().parents[2]
repo=root/'.cache/market-data-recorder-20261124'
path=repo/'docs/HANDOFF.md'
before=path.read_bytes()
text=before.decode()
old='Next one coherent shared fullpreGate/x86/native A/B and independent integrated delta review; officialdeploy only afterwards.'
new='Independent business-source review e7bCLOSED0. Actual fullPG e7b RED beforeanytest: Ruff3, Mypy6/3files and5 lesson6 captured-subprocess waits; frozen/clean/archive969e9816 preserved/removed. Root fixed arraytyping atsameonce-only boundary, realWS stopfixture/unreachablecode anddirectos monkeypatch; Ruff3+strictMypy3 GREEN. One common owned-session subprocess helper/adoption inprogress underpublic_history; thenchanged-source fullqualification anddelta review. Officialdeploy onlyafterGREEN.'
assert text.count(old)==1 and path.read_bytes()==before
path.write_text(text.replace(old,new),encoding='utf-8',newline='')
path=repo/'docs/spec/mistakes-ledger.md'
text=path.read_text(encoding='utf-8')
text+='\n\n### Component runtime positives did not substitute for the shared whole pre-gate (Root,2026-11-24)\n\nExact e7b finalData fullPG refused beforelaunch:3Ruff findings,6strictMypy errors across3files, and5new captured-pipe subprocess.run(timeout) calls. Original archive969e9816/cleanbeforeafter/frozenremoval preserved; no whole runtime was claimed. Moving the external trade-array check from its called validator to the actual caller narrows the held list once without cast/Any/ignore; rowvalidation andsameTypeError remain. The run-stop regression now uses a real loopbackWS instead of an unreachable asynccontextmanager yield. Test monkeypatch targets the already imported os module directly, rather than relying on a non-exported imported name. Composite assertions are split. Root measured Ruff3 andstrictMypy3GREEN; these are staticpreparation only. A single shared owned-session test runner will replace all5captured-pipe calls; neither start_new_session alone nor a guard exemption fixes grandchildren retaining pipes. Full shared qualification remains mandatory on the changed coherent source.\n'
path.write_text(text,encoding='utf-8',newline='')
def git(*args):
    return subprocess.run(['git','-C',str(repo),*args],capture_output=True,text=True,check=True).stdout.strip()
git('add','scripts/public_deribit_recorder.py','tests/unit/scaffold/test_public_deribit_recorder.py','tests/unit/scaffold/test_public_market_history.py','docs/HANDOFF.md','docs/spec/mistakes-ledger.md')
git('diff','--cached','--check')
git('commit','-m','fix(data): retain typed external boundary and valid stop fixture')
print(git('rev-parse','HEAD'),flush=True)
git('push','origin','codex/market-data-recorder-20261124')
raise SystemExit(subprocess.run(['C:/Python314/python.exe','-I','-X','utf8','C:/Users/NSDAA/CRYPTO/_wf/claude-85437152/qualify.py',str(repo),'DIAG-DATA-STATIC-FIX-B','--leg','B','--diagnostic','--','tests/unit/scaffold/test_public_deribit_recorder.py::test_malformed_and_wrong_channel_frames_do_not_kill_following_valid_trade','tests/unit/scaffold/test_public_deribit_recorder.py::test_run_stop_drains_new_rows_behind_a_frozen_lost_ack_batch'],cwd=repo).returncode)
