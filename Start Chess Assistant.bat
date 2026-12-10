@echo off
rem Double-click to start the Chess Assistant (no console window stays open).
rem Messages and errors go to data\chess_assistant.log.
cd /d "%~dp0"
start "" "%USERPROFILE%\venvs\chess-bot\Scripts\pythonw.exe" -m chess_assistant.main
