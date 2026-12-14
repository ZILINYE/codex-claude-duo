@echo off
setlocal
pushd "%~dp0" || exit /b 1
py -3 -c "import sys;sys.exit(sys.version_info<(3,10))" >nul 2>&1
if not errorlevel 1 goto launcher
python -c "import sys;sys.exit(sys.version_info<(3,10))" >nul 2>&1
if errorlevel 1 goto missing
python -B duo.py setup --login
goto end
:launcher
py -3 -B duo.py setup --login
goto end
:missing
echo Please install Python 3.10+ first.
popd
exit /b 2
:end
set "RC=%ERRORLEVEL%"
popd
exit /b %RC%
