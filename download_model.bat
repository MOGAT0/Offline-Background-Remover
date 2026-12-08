@echo off
setlocal
cd /d "%~dp0"

set "MODEL_DIR=models\BiRefNet"
set "MODEL_FILE=%MODEL_DIR%\model.safetensors"
set "MODEL_URL=https://huggingface.co/ZhengPeng7/BiRefNet/resolve/main/model.safetensors"

if exist "%MODEL_FILE%" (
  echo Model already present: %MODEL_FILE%
  goto :done
)

if not exist "%MODEL_DIR%" mkdir "%MODEL_DIR%"

echo Downloading BiRefNet model (~445 MB) into %MODEL_DIR% ...
curl -L --fail --progress-bar -o "%MODEL_FILE%.part" "%MODEL_URL%" || goto :fail
move /y "%MODEL_FILE%.part" "%MODEL_FILE%" >nul || goto :fail

echo.
echo Done: %MODEL_FILE%
:done
pause
exit /b 0

:fail
if exist "%MODEL_FILE%.part" del "%MODEL_FILE%.part"
echo.
echo Download failed. Download it manually from:
echo   %MODEL_URL%
echo and place it in %MODEL_DIR%\
pause
exit /b 1
