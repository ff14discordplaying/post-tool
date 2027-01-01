@echo off
chcp 65001 >nul
set PATH=%PATH%;C:\Program Files\nodejs;%APPDATA%\npm
cd /d %~dp0
if "%~1"=="" (set CH=meigen) else (set CH=%~1)
set SLOT=
if /i "%~2"=="pm" set SLOT=--slot pm
..\video-ai-tool\.venv\Scripts\python.exe -m vpost daily %CH% %SLOT% >> data\daily_%CH%.log 2>&1
..\video-ai-tool\.venv\Scripts\python.exe -m vpost sweep >> data\daily_%CH%.log 2>&1
