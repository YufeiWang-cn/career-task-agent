@echo off
setlocal
set "BOOT_PYTHON=python"
if defined CAREER_PYTHON if exist "%CAREER_PYTHON%" set "BOOT_PYTHON=%CAREER_PYTHON%"
"%BOOT_PYTHON%" "%~dp0..\src\deepseek_agent\launcher.py" --launch %*
exit /b %errorlevel%
