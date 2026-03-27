@echo off
REM Install PaddleOCR (run as Administrator)

echo ========================================
echo Installing PaddleOCR...
echo ========================================

REM Unset environment variables that block pip
set PIP_NO_INDEX=
set HTTP_PROXY=
set HTTPS_PROXY=
set http_proxy=
set https_proxy=
set ALL_PROXY=

python -m pip install paddleocr --trusted-host pypi.org --trusted-host files.pythonhosted.org

if %ERRORLEVEL% NEQ 0 (
    echo.
    echo ERROR: Failed to install PaddleOCR
    echo.
    echo Trying alternative method...
    python -m pip install paddleocr -i https://pypi.org/simple/ --trusted-host pypi.org
)

if %ERRORLEVEL% NEQ 0 (
    echo.
    echo ERROR: All installation methods failed
    echo.
    echo Please check:
    echo 1. Internet connection
    echo 2. Proxy/firewall settings
    echo 3. Try manual installation
    pause
    exit /b 1
)

echo.
echo ========================================
echo Testing PaddleOCR...
echo ========================================

python -c "from paddleocr import PaddleOCR; print('SUCCESS: PaddleOCR installed!')"

if %ERRORLEVEL% NEQ 0 (
    echo ERROR: PaddleOCR import failed
    pause
    exit /b 1
)

echo.
echo ========================================
echo PaddleOCR Installation Complete!
echo ========================================
echo.
echo You can now run: python launch_app.py
echo.

pause
