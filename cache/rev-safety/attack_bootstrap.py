import sys
from trader.config.bootstrap import parse_bootstrap
from trader.config.errors import ConfigError

def doc(data=r"C:\TraderData\data", backups=r"C:\TraderData\backups", logs=r"C:\TraderData\logs",
        run=r"C:\TraderData\run", port="8765", kind="'named_pipe'", release="'0.1.0'", extra="", dash_extra=""):
    return f"""{extra}
[paths]
data_dir = '{data}'
backups_dir = '{backups}'
logs_dir = '{logs}'
run_dir = '{run}'
[dashboard]
port = {port}
{dash_extra}
[ipc]
kind = {kind}
[release]
current = {release}
"""

def try_(label, text):
    try:
        cfg = parse_bootstrap(text)
        print("ACCEPTED", label, "|", cfg.paths.data_dir, cfg.dashboard.port, cfg.ipc.kind, cfg.release.current)
    except ConfigError as e:
        print("refused ", label, "|", str(e)[:170])

try_("base", doc())
try_("port float 8765.0", doc(port="8765.0"))
try_("port bool", doc(port="true"))
try_("port string", doc(port='"8765"'))
try_("port hex", doc(port='0x2000'))
try_("port 1024", doc(port='1024'))
try_("port 65535", doc(port='65535'))
try_("port 65536", doc(port='65536'))
try_("port 0", doc(port='0'))
try_("kind upper", doc(kind="'NAMED_PIPE'"))
try_("kind tcp", doc(kind="'loopback_tcp'"))
try_("kind empty", doc(kind="''"))
try_("extra mode table", doc() + "\n[mode]\nlive = true\n")
try_("extra top key", doc(extra="live = true"))
try_("extra dashboard host", doc(dash_extra='host = "0.0.0.0"'))
try_("dotted key", doc(dash_extra='bind.host = "0.0.0.0"'))
try_("missing dashboard", doc().replace("[dashboard]\nport = 8765\n\n",""))
for label, p in {
 "root only": "C:\\",
 "ads": r"C:\TraderData\x::$DATA",
 "trailing slash": "C:\TraderData\data\\",
 "forward slashes": "C:/TraderData/data",
 "mixed": "C:/TraderData\data",
 "unc": r"\srv\share\d",
 "extended unc": r"\?\UNC\srv\share\d",
 "extended drive": r"\?\C:\TraderData\data",
 "device path": r"\.\C:\TraderData\data",
 "GLOBALROOT": r"\?\GLOBALROOT\Device\HarddiskVolume3\x",
 "volume guid": r"\?\Volume{12345678-1234-1234-1234-123456789abc}\x",
 "dotdot": r"C:\TraderData\..\x",
 "con": r"C:\TraderData\con",
 "con.txt": r"C:\TraderData\con.txt",
 "NUL": r"C:\TraderData\NUL",
 "conin$": r"C:\TraderData\CONIN$",
 "lpt superscript": "C:\TraderData\LPT\u00b9",
 "COM0": r"C:\TraderData\COM0",
 "short name": r"C:\PROGRA~1\x",
 "drive relative": "C:data",
 "arabic": "C:\\u0628\u064a\u0627\u0646\u0627\u062a\data",
 "onedrive": r"C:\Users\x\OneDrive - Corp\d",
 "documents": r"C:\Users\x\Documents\d",
 "desktop": r"C:\Users\x\Desktop\d",
 "icloud": r"C:\Users\x\iCloudDrive\d",
 "google drive": r"C:\Users\x\Google Drive\d",
 "gdrive new": r"C:\Users\x\My Drive\d",
 "dropbox lower": r"C:\Users\x\dropbox (personal)\d",
 "box": r"C:\Users\x\Box\d",
 "mega": r"C:\Users\x\MEGA\d",
 "nextcloud": r"C:\Users\x\Nextcloud\d",
 "pcloud": r"C:\Users\x\pCloudDrive\d",
 "tab": "C:\Trader\tData",
 "219 chars": "C:\\" + "\\".join(c*20 for c in "abcdefgh") ,
 "225 chars": "C:\\" + "\\".join(c*20 for c in "abcdefgh") + "xxxxxx",
 "Z drive": r"Z:\data",
 "lowercase drive": r"c:\traderdata\data",
 "wsl": r"\wsl$\Ubuntu\home\x",
 "env": r"%LOCALAPPDATA%\x",
 "trailing space": "C:\TraderData\data ",
 "inner space": r"C:\Trader Data\data",
 "trailing dot": r"C:\TraderData\data.",
 "program files": r"C:\Program Files\app\data",
 "windows dir": r"C:\Windows\System32\data",
}.items():
    try_(label, doc(data=p))
try_("data inside backups", doc(backups=r"C:\TraderData"))
try_("case-insens overlap", doc(logs=r"c:\traderdata\DATA"))
try_("trailing sep overlap", doc(logs="C:\TraderData\data\\"))
try_("fwd overlap", doc(logs="C:/TraderData/data/sub"))
try_("short-name overlap", doc(logs=r"C:\TRADER~1\data"))
try_("ext-prefix overlap", doc(logs=r"\?\C:\TraderData\data"))
try_("run == root", doc(run="C:\\"))
for r in ["con","nul","aux","1.","a..","0.1.0+x","../x","1 2","COM1.x"]:
    try_("release "+r, doc(release=f"'{r}'"))
try_("40 alnum in path", doc(logs=r"C:\TraderData" + "\\" + "A"*40))
try_("39 alnum in path", doc(logs=r"C:\TraderData" + "\\" + "A"*39))
