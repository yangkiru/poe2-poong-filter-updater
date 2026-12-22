@echo off
setlocal
cd /d "%~dp0"
python -m pip install --upgrade pyinstaller
python -m PyInstaller --noconfirm --clean --onefile --name "PungFilterUpdater" --add-data "pungfilter\static;pungfilter\static" --windowed run_pungfilter.py
echo.
echo 만들어졌습니다: dist\PungFilterUpdater.exe
endlocal
