@echo off
REM Run Gradio app (OCR: Tesseract)

echo ========================================
echo Starting Gradio app...
echo ========================================
python launch_app.py

if %ERRORLEVEL% NEQ 0 (
    echo.
    echo ERROR: Application failed to start
    echo 1. Install dependencies: pip install -r requirements.txt
    echo 2. Install Tesseract: https://github.com/tesseract-ocr/tesseract
    echo.
)

pause
