"""Run a module as the project venv would, on the venv's own base interpreter (scratch helper).

The venv (C:/Users/NSDAA/CRYPTO/.venv, home C:/Python314, 3.14.6, no system site-packages) is
emulated by starting C:/Python314/python.exe with -S and adding only the venv's site-packages
(its .pth files included). Usage: C:/Python314/python.exe -S venv_run.py <module> [args...]
"""

import runpy
import site
import sys

VENV_SITE = r"C:\Users\NSDAA\CRYPTO\.venv\Lib\site-packages"

site.addsitedir(VENV_SITE)
module = sys.argv[1]
sys.argv = [module, *sys.argv[2:]]
runpy.run_module(module, run_name="__main__", alter_sys=True)
