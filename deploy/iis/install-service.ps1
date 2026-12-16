<#
.SYNOPSIS
  Installs the Distributor & Broker Portal as a Windows service via NSSM.

.DESCRIPTION
  FastAPI is ASGI — IIS cannot host it directly. This script registers Uvicorn
  as an auto-start Windows service bound to 127.0.0.1 (IIS ARR proxies to it).

  Requirements:
  - Run elevated (Administrator)
  - NSSM available on PATH or passed via -NssmPath
  - Project virtualenv already created (.venv) with requirements installed
  - .env configured (EXCEL_PATH UNC, APP_ENV=production, HOST=127.0.0.1)

.PARAMETER ProjectRoot
  Absolute path to the distributor_broker_portal folder.

.PARAMETER NssmPath
  Full path to nssm.exe if it is not on PATH.

.PARAMETER ServiceName
  Windows service name.

.PARAMETER ServiceAccount
  Optional DOMAIN\user that runs the service. Must have read access to the UNC
  Excel share and write access to project logs\ and data\cache\.
  If omitted, NSSM keeps the default (Local System) — IT should change this.

.EXAMPLE
  .\install-service.ps1 -ProjectRoot "D:\apps\distributor_broker_portal"
#>
[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)]
    [string]$ProjectRoot,

    [string]$NssmPath = "nssm",

    [string]$ServiceName = "DistributorBrokerPortal",

    [string]$ServiceAccount = "",

    [string]$HostAddress = "127.0.0.1",

    [int]$Port = 8000
)

$ErrorActionPreference = "Stop"

function Assert-Admin {
    $current = [Security.Principal.WindowsIdentity]::GetCurrent()
    $principal = New-Object Security.Principal.WindowsPrincipal($current)
    if (-not $principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
        throw "Run this script from an elevated PowerShell (Administrator)."
    }
}

Assert-Admin

$ProjectRoot = (Resolve-Path -Path $ProjectRoot).Path
$python = Join-Path $ProjectRoot ".venv\Scripts\python.exe"
$logsDir = Join-Path $ProjectRoot "logs"
$cacheDir = Join-Path $ProjectRoot "data\cache"

if (-not (Test-Path $python)) {
    throw "Virtualenv not found at $python. Create .venv and pip install -r requirements.txt first."
}

New-Item -ItemType Directory -Force -Path $logsDir | Out-Null
New-Item -ItemType Directory -Force -Path $cacheDir | Out-Null

$nssmCmd = Get-Command $NssmPath -ErrorAction SilentlyContinue
if (-not $nssmCmd) {
    throw "NSSM not found ('$NssmPath'). Install NSSM or pass -NssmPath 'C:\Path\nssm.exe'."
}
$nssm = $nssmCmd.Source

$existing = Get-Service -Name $ServiceName -ErrorAction SilentlyContinue
if ($existing) {
    Write-Host "Service '$ServiceName' already exists — stopping and removing..."
    & $nssm stop $ServiceName confirm
    & $nssm remove $ServiceName confirm
    Start-Sleep -Seconds 2
}

$appParameters = "-m uvicorn app.main:app --host $HostAddress --port $Port --workers 1 --proxy-headers"

Write-Host "Installing service '$ServiceName'..."
& $nssm install $ServiceName $python
& $nssm set $ServiceName AppParameters $appParameters
& $nssm set $ServiceName AppDirectory $ProjectRoot
& $nssm set $ServiceName AppStdout (Join-Path $logsDir "service-stdout.log")
& $nssm set $ServiceName AppStderr (Join-Path $logsDir "service-stderr.log")
& $nssm set $ServiceName AppRotateFiles 1
& $nssm set $ServiceName AppRotateBytes 5000000
& $nssm set $ServiceName Start SERVICE_AUTO_START
& $nssm set $ServiceName AppExit Default Restart
& $nssm set $ServiceName AppRestartDelay 5000

if ($ServiceAccount) {
    Write-Host "Setting service account to $ServiceAccount (you will be prompted for the password)..."
    & $nssm set $ServiceName ObjectName $ServiceAccount
}

& $nssm start $ServiceName
Start-Sleep -Seconds 2

$svc = Get-Service -Name $ServiceName
Write-Host "Service status: $($svc.Status)"
Write-Host "Uvicorn should listen on http://${HostAddress}:${Port}"
Write-Host "Validate: Invoke-WebRequest http://${HostAddress}:${Port}/api/health"
Write-Host "Then configure IIS ARR using web.config in this folder (see IIS-SETUP.md)."
