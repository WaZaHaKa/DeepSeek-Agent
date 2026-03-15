@echo off
REM ═══════════════════════════════════════════════════════════════
REM  Build DeepSeek CLI and GUI executables for Windows
REM  Requires: pip install pyinstaller  (or pip install -e ".[build]")
REM ═══════════════════════════════════════════════════════════════

cd /d "%~dp0\.."

echo.
echo === Building DeepSeek CLI (deepseek.exe) ===
echo.
pyinstaller deepseek-cli.spec --clean --noconfirm
if errorlevel 1 (
    echo.
    echo [ERROR] CLI build FAILED
    exit /b 1
)

echo.
echo === Building DeepSeek GUI (deepseek-gui.exe) ===
echo.
pyinstaller deepseek-gui.spec --clean --noconfirm
if errorlevel 1 (
    echo.
    echo [ERROR] GUI build FAILED
    exit /b 1
)

echo.
echo ═══════════════════════════════════════════════════════════════
echo  Build Complete!
echo ═══════════════════════════════════════════════════════════════
echo.
echo  CLI:  dist\deepseek.exe
echo  GUI:  dist\deepseek-gui.exe
echo.
echo  Test with:
echo    dist\deepseek.exe --help
echo    dist\deepseek-gui.exe
echo.

dir /b dist\deepseek*.exe 2>nul
