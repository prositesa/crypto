set -u
cd C:/Users/NSDAA/CRYPTO
rm -rf .cache/pyside-throwaway/venv
C:/Python314/python.exe -m venv .cache/pyside-throwaway/venv || exit 1
V=.cache/pyside-throwaway/venv/Scripts/python.exe
$V -m pip install --isolated --no-cache-dir --no-deps --disable-pip-version-check -r deps/locks/ui-shell.lock > .cache/pyside-throwaway/install.log 2>&1
echo "install exit: $?" > .cache/pyside-throwaway/result.txt
$V -m pip check >> .cache/pyside-throwaway/result.txt 2>&1
$V -c "import PySide6, shiboken6; from PySide6 import QtCore; print('PySide6', PySide6.__version__, 'Qt', QtCore.qVersion(), 'shiboken6', shiboken6.__version__)" >> .cache/pyside-throwaway/result.txt 2>&1
echo "import exit: $?" >> .cache/pyside-throwaway/result.txt
du -sh .cache/pyside-throwaway/venv >> .cache/pyside-throwaway/result.txt 2>&1
