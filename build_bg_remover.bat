@echo off
cd /d "%~dp0"
if not exist "models\BiRefNet\model.safetensors" (
  echo Missing models\BiRefNet - copy the BiRefNet snapshot there first.
  goto :fail
)
python -m PyInstaller --noconfirm --clean --workpath build --distpath dist "Background Remover.spec" || goto :fail
echo.
echo Built: dist\Background Remover\Background Remover.exe
pause
exit /b 0
:fail
echo Build failed.
pause
exit /b 1
