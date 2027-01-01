@echo off
"%~dp0..\Runtime\python.exe" "%~dp0reader.py" %*
if errorlevel 1 pause
