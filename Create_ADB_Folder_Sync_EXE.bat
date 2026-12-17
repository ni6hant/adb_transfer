@echo off
setlocal
cd /d "%~dp0"

echo ==========================================
echo       ADB Folder Sync - EXE Builder
echo ==========================================
echo.

set "ADB_DIR=%~dp0platform-tools"
if not exist "%ADB_DIR%\adb.exe" (
    echo ERROR: adb.exe was not found in:
    echo   "%ADB_DIR%"
    echo.
    echo Download Android SDK Platform-Tools for Windows from:
    echo https://developer.android.com/tools/releases/platform-tools
    echo Extract the ZIP, then copy the CONTENTS of its platform-tools
    echo folder into the platform-tools folder beside this batch file.
    echo.
    pause
    exit /b 1
)

if not exist "%~dp0ADB_Folder_Sync.py" (
    echo ERROR: ADB_Folder_Sync.py must be beside this batch file.
    pause
    exit /b 1
)

py -m pip install --upgrade pyinstaller
if errorlevel 1 goto :failed

REM Bundle the complete Platform-Tools folder so adb.exe and its DLLs are included.
py -m PyInstaller --clean --noconfirm --onefile --windowed ^
  --name ADB_Folder_Sync ^
  --add-data "%ADB_DIR%;platform-tools" ^
  "%~dp0ADB_Folder_Sync.py"
if errorlevel 1 goto :failed

echo.
echo SUCCESS! Your portable EXE is:
echo   "%~dp0dist\ADB_Folder_Sync.exe"
echo The Android Platform-Tools files are bundled inside it.
echo The target PC does not need Python or a separate ADB installation.
echo A USB driver may still be needed for some phone/PC combinations.
echo.
pause
exit /b 0

:failed
echo.
echo BUILD FAILED. Check the error messages above.
pause
exit /b 1
