@echo off
REM Run the app using the project virtual environment

if not exist "venv\Scripts\activate.bat" (
    echo Virtual environment not found. Run setup_venv.bat first.
    pause
    exit /b 1
)

call venv\Scripts\activate.bat
python launch_app.py
pause
