@echo off
cd /d "%~dp0"
if not exist logs mkdir logs
echo ===== %date% %time% ===== >> logs\scrape.log
call venv\Scripts\activate.bat
python -m src.scrape_reviews >> logs\scrape.log 2>&1
echo. >> logs\scrape.log