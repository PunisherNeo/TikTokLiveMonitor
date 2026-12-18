@echo off
rem Cria o ambiente, instala as dependencias, testa e gera dist\TikTokLiveMonitor.exe
cd /d "%~dp0"
if not exist .venv py -3 -m venv .venv || goto erro
call .venv\Scripts\activate.bat
python -m pip install -r requirements-dev.txt || goto erro
python -m pytest -q tests || goto erro
pyinstaller --noconfirm TikTokLiveMonitor.spec || goto erro
echo.
echo Pronto: dist\TikTokLiveMonitor.exe
pause
exit /b 0
:erro
echo.
echo Algo falhou. Veja a mensagem acima.
pause
exit /b 1
