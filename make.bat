@echo off
setlocal
pushd "%~dp0"
if not defined GBDK_HOME set "GBDK_HOME=..\toolchains\gbdk-4.6.0"
if not exist build mkdir build
set "ROM=build\lace.gb"
set "MODE=-Wm-yc"
if /I "%~1"=="color" set "ROM=build\lace-color.gbc"
if /I "%~1"=="color" set "MODE=-Wm-yC"
if /I "%~1"=="dmg" set "ROM=build\lace-dmg.gb"
if /I "%~1"=="dmg" set "MODE=-DOLACE_DMG_ONLY"
"%GBDK_HOME%\bin\lcc.exe" -msm83:gb -debug -Wm-yS -Wm-ynOMEGALACE -Wf--Werror %MODE% -o "%ROM%" lace.c
set "RESULT=%ERRORLEVEL%"
popd
exit /b %RESULT%
