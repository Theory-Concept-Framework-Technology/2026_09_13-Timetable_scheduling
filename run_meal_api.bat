@echo off
setlocal
cd /d "%~dp0"
if exist ".TIMEenvTABLE\Scripts\activate.bat" call ".TIMEenvTABLE\Scripts\activate.bat"
pip install -r requirements-meals.txt
set PYTHONPATH=%CD%
set MEAL_DB_PATH=%CD%\data\meals.db
set MEAL_CACHE_DIR=%CD%\data\meal_cache
python -m uvicorn src.meals.api.main:app --host 127.0.0.1 --port 8000 --reload
