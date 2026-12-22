@echo off
setlocal
cd /d "%~dp0"
python -m pip install --upgrade pyinstaller
python -m PyInstaller --noconfirm --clean --onefile --name "PoongFilterUpdater" --icon "poongfilter\static\icon.ico" --add-data "poongfilter\static;poongfilter\static" run_poongfilter.py
echo.
echo 만들어졌습니다: dist\PoongFilterUpdater.exe
endlocal
