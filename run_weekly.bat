@echo off
REM Weekly run: fetch prices and promos, then open the page
chcp 65001 >nul
cd /d "%~dp0"
python fetch_prices.py --public >> run_log.txt 2>&1
REM Update the phone page on GitHub
python publish.py page files >> run_log.txt 2>&1
if not "%1"=="auto" if exist out\prices.html start "" out\prices.html
