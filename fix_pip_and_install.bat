@echo off
REM Fix pip configuration and install PaddlePaddle

echo ========================================
echo Fixing pip configuration...
echo ========================================

REM Unset environment variables that block pip
set PIP_NO_INDEX=
set HTTP_PROXY=
set HTTPS_PROXY=
set http_proxy=
set https_proxy=
set ALL_PROXY=

echo Environment variables cleared.
echo.

echo ========================================
echo Installing PaddlePaddle...
echo ========================================

python -m pip install paddlepaddle==3.3.0 -i https://www.paddlepaddle.org.cn/packages/stable/cpu/ --trusted-host www.paddlepaddle.org.cn

if %ERRORLEVEL% NEQ 0 (
    echo.
    echo ERROR: Failed to install PaddlePaddle
    echo.
    echo Please check:
    echo 1. Internet connection
    echo 2. Firewall settings
    echo 3. Try manual installation (see PADDLE_INSTALLATION_ISSUE.md)
    pause
    exit /b 1
)

echo.
echo ========================================
echo Installing PaddleOCR...
echo ========================================

REM Try installing PaddleOCR with proxy disabled
python -m pip install paddleocr --trusted-host pypi.org --trusted-host files.pythonhosted.org

if %ERRORLEVEL% NEQ 0 (
    echo.
    echo ERROR: Failed to install PaddleOCR
    pause
    exit /b 1
)

echo.
echo ========================================
echo Testing installation...
echo ========================================

python -c "import paddle; print('SUCCESS: PaddlePaddle', paddle.__version__, 'installed!')"

if %ERRORLEVEL% NEQ 0 (
    echo ERROR: PaddlePaddle import failed
    pause
    exit /b 1
)

python -c "from paddleocr import PaddleOCR; print('SUCCESS: PaddleOCR imported!')"

if %ERRORLEVEL% NEQ 0 (
    echo ERROR: PaddleOCR import failed
    pause
    exit /b 1
)

echo.
echo ========================================
echo Installation Complete!
echo ========================================
echo.
echo You can now run: python launch_app.py
echo.

pause
