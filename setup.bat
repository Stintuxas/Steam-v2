@echo off
cd /d "%~dp0"
python -m venv .venv || goto fail
.venv\Scripts\python.exe -m pip install -r requirements.txt || goto fail
if not exist mysql\bin\mysqld.exe (
 echo Download MySQL 8.4 Windows x64 ZIP from https://dev.mysql.com/downloads/mysql/
 echo Extract its contents into the mysql folder, so mysql\bin\mysqld.exe exists.
)
echo Setup complete.
pause
exit /b 0
:fail
echo Setup failed. Check Python 3.12 and internet connection.
pause
exit /b 1
