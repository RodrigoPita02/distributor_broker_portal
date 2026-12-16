@echo off
setlocal EnableExtensions EnableDelayedExpansion
cd /d "%~dp0"

title Distributor ^& Broker Portal - Setup
echo =====================================================
echo  Distributor ^& Broker Portal - setup e arranque
echo =====================================================
echo.

REM --- 1) Python ---
where python >nul 2>&1
if errorlevel 1 (
  echo [ERRO] Python nao encontrado no PATH.
  echo Instala Python 3.11+ e marca "Add python.exe to PATH".
  goto :fail
)

for /f "tokens=*" %%V in ('python -c "import sys; print(sys.version)" 2^>nul') do set PYVER=%%V
echo [OK] Python: %PYVER%

REM --- 2) Virtualenv ---
if not exist ".venv\Scripts\python.exe" (
  echo [..] A criar ambiente virtual .venv ...
  python -m venv .venv
  if errorlevel 1 (
    echo [ERRO] Falha ao criar .venv
    goto :fail
  )
) else (
  echo [OK] Ambiente .venv ja existe
)

call ".venv\Scripts\activate.bat"
if errorlevel 1 (
  echo [ERRO] Nao foi possivel ativar .venv
  goto :fail
)

echo [..] A atualizar pip e instalar requirements.txt ...
python -m pip install --upgrade pip >nul
python -m pip install -r requirements.txt
if errorlevel 1 (
  echo [ERRO] Falha ao instalar dependencias
  goto :fail
)
echo [OK] Dependencias instaladas

REM --- 3) .env ---
if not exist ".env" (
  if exist ".env.example" (
    copy /Y ".env.example" ".env" >nul
    echo [OK] Criado .env a partir de .env.example
  ) else (
    echo [ERRO] Falta .env e tambem .env.example
    goto :fail
  )
) else (
  echo [OK] Ficheiro .env encontrado
)

REM Forcar modo local seguro neste PC (nao altera SharePoint se ja estiver configurado no .env)
findstr /B /I /C:"DATA_SOURCE=" ".env" >nul
if errorlevel 1 (
  echo DATA_SOURCE=local>> ".env"
  echo [OK] DATA_SOURCE=local adicionado ao .env
)

REM --- 4) Excel source (UNC by default; local fixture for offline) ---
echo [INFO] EXCEL_PATH padrao e UNC: \\pavpd086\S3C\Distributor_Broker to buy.xlsx
echo        Se a partilha nao estiver acessivel neste PC, define no .env:
echo        EXCEL_PATH=data/Distributor_Broker_to_buy.xlsx
if exist "data\Distributor_Broker_to_buy.xlsx" (
  echo [OK] Fixture local data\Distributor_Broker_to_buy.xlsx disponivel
) else (
  echo [AVISO] Fixture local ausente — necessario acesso UNC ou o ficheiro em data\
)

REM --- 5) Pastas runtime ---
if not exist "data\cache" mkdir "data\cache"
if not exist "logs" mkdir "logs"

REM --- 6) Limpar bytecode antigo que possa confundir ---
if exist "app\__pycache__" rd /s /q "app\__pycache__" 2>nul
if exist "tests\__pycache__" rd /s /q "tests\__pycache__" 2>nul
if exist "app\excel\__pycache__" rd /s /q "app\excel\__pycache__" 2>nul
if exist "app\services\__pycache__" rd /s /q "app\services\__pycache__" 2>nul

REM --- 7) Porta ---
set HOST=127.0.0.1
set PORT=8000
for /f "tokens=2 delims==" %%A in ('findstr /B /I /C:"HOST=" ".env"') do set HOST=%%A
for /f "tokens=2 delims==" %%A in ('findstr /B /I /C:"PORT=" ".env"') do set PORT=%%A
if "%HOST%"=="" set HOST=127.0.0.1
if "%PORT%"=="" set PORT=8000

echo.
echo [..] A validar import da aplicacao...
python -c "from app.main import app; print('[OK] app.main importavel')"
if errorlevel 1 (
  echo [ERRO] A aplicacao nao importa. Ve a mensagem acima.
  goto :fail
)

echo.
echo =====================================================
echo  A iniciar servidor em http://%HOST%:%PORT%
echo  Nao feches esta janela enquanto usares o portal.
echo  Para parar: Ctrl+C
echo =====================================================
echo.

start "" "http://%HOST%:%PORT%/"
python -m uvicorn app.main:app --host %HOST% --port %PORT%
set EXITCODE=%ERRORLEVEL%
if not "%EXITCODE%"=="0" (
  echo.
  echo [ERRO] Uvicorn terminou com codigo %EXITCODE%.
  echo Se a porta %PORT% estiver ocupada, fecha o processo antigo ou muda PORT no .env.
  goto :fail
)
goto :eof

:fail
echo.
echo Setup falhou. Copia esta janela / erro e envia para analise.
pause
exit /b 1
