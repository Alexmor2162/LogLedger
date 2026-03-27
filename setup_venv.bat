@echo off
REM Create virtual environment and install all dependencies

echo ========================================
echo Creating virtual environment...
echo ========================================

if exist "venv" (
    echo venv folder already exists.
    set /p RECREATE="Recreate? (y/n): "
    if /i "%RECREATE%"=="y" (
        rmdir /s /q venv
    ) else (
        echo Skipping creation. Run venv\Scripts\activate then: pip install -r requirements.txt
        goto :install
    )
)

python -m venv venv
if %ERRORLEVEL% NEQ 0 (
    echo ERROR: Failed to create venv. Ensure Python is installed and in PATH.
    pause
    exit /b 1
)

:install
echo.
echo ========================================
echo Installing dependencies...
echo ========================================

call venv\Scripts\activate.bat
pip install --upgrade pip
pip install -r requirements.txt

if %ERRORLEVEL% NEQ 0 (
    echo ERROR: pip install failed.
    pause
    exit /b 1
)

echo.
echo ========================================
echo Done.
echo ========================================
echo.
echo To use the environment:
echo   1. Activate:  venv\Scripts\activate
echo   2. Run app:   python launch_app.py
echo.
echo Or run:  run_with_venv.bat
echo.
pause
