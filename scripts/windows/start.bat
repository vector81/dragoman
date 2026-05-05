@echo off
REM Start the dragoman proxy. Leave this terminal open.
REM Configure the wrapped CLI via DRAGOMAN_CLI_BIN / DRAGOMAN_CLI_ARGS env vars.
python "%~dp0..\..\server.py"
